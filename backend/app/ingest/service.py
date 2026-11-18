"""Circuit commun d'ingestion (PWA, lots, imports GeoJSON).

REÇU → contrôles déterministes → `rejete` (motif) ou `a_verifier` (motifs éventuels).
Rien n'est jamais confirmé ni fusionné automatiquement : seule une décision Laabal le fait.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry
from shapely.prepared import prep

from app import config
from app.domain import StatutSignalement
from app.geo.util import dans_bbox, delta_deg, haversine_m
from app.geo.zone import perimetre as charger_perimetre
from app.ingest.schema import (
    ErreurChamp,
    Motif,
    MotifDetail,
    ReponseErreur,
    ReponseSignalement,
    SignalementFeature,
)
from app.params.models import Parametres

PHOTO_OCTETS_MAX = 3_000_000
PHOTO_COTE_MAX_PX = 1600
EXTRAIT_MAX = 2000


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)  # Python ≥ 3.11 accepte le suffixe Z


class Ingesteur:
    def __init__(
        self,
        cx: sqlite3.Connection,
        params: Parametres,
        maintenant: Callable[[], datetime] = lambda: datetime.now(UTC),
        dossier_photos: Path | None = None,
        perimetre: BaseGeometry | None = None,
    ) -> None:
        self.cx = cx
        self.params = params
        self.contour = prep(perimetre if perimetre is not None else charger_perimetre(params)[0])
        self.maintenant = maintenant
        self.dossier_photos = dossier_photos or (config.DATA_DIR / "photos")
        self._verrou = threading.Lock()

    # ------------------------------------------------------------------ signalements

    def recevoir(
        self, brut: Any, canal: str = "pwa", source: str | None = None, index: int | None = None
    ) -> tuple[int, ReponseSignalement | ReponseErreur]:
        with self._verrou:
            return self._recevoir(brut, canal, source, index)

    def _recevoir(self, brut: Any, canal: str, source: str | None, index: int | None):
        maintenant = self.maintenant()
        try:
            f = SignalementFeature.model_validate(brut)
        except ValidationError as e:
            return 422, self._rejet_technique(e, brut, canal, source, index, maintenant)

        p = f.properties
        lon, lat = f.geometry.coordinates
        canonique = f.model_dump(mode="json")
        empreinte = hashlib.sha256(json.dumps(canonique, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

        existant = self.cx.execute("SELECT * FROM signalements WHERE id = ?", (str(p.id),)).fetchone()
        if existant:
            if existant["empreinte"] == empreinte:
                return 200, self._reponse(existant, deja_recu=True)
            err = ReponseErreur(code=Motif.CONFLIT_ID, message="Cet identifiant existe déjà avec un contenu différent. "
                                "Un signalement envoyé ne se modifie pas : en créer un nouveau.")
            self._journal(maintenant, canal, source, index, err.code, err.message, brut)
            return 409, err

        cfg = self.params.signalements
        motifs: list[MotifDetail] = []
        rejet = False

        def m(code: Motif, msg: str, est_rejet: bool = False) -> None:
            nonlocal rejet
            motifs.append(MotifDetail(code=code, message=msg))
            rejet = rejet or est_rejet

        cree = p.cree_le.astimezone(UTC)
        if not dans_bbox(lon, lat, self.params.zone.bbox):
            m(Motif.HORS_PERIMETRE, f"Position [{lon:.5f}, {lat:.5f}] hors du périmètre de {self.params.zone.ville}", True)
        elif not self.contour.covers(Point(lon, lat)):
            m(Motif.HORS_PERIMETRE, "Position hors du contour de la commune", True)
        if cree > maintenant + timedelta(minutes=cfg.tolerance_horloge_min):
            m(Motif.DATE_FUTURE, f"Date de capture {_iso(cree)} postérieure à la réception {_iso(maintenant)}", True)
        if cree < maintenant - timedelta(days=cfg.anciennete_max_jours):
            m(Motif.TROP_ANCIEN, f"Capture de plus de {cfg.anciennete_max_jours:g} jours", True)
        if p.type_depot not in cfg.types_autorises:
            m(Motif.TYPE_NON_AUTORISE, f"Type « {p.type_depot.value} » non accepté", True)

        if not rejet:
            if p.precision_m > cfg.precision_gps_max_m:
                m(Motif.GPS_IMPRECIS, f"Précision GPS {p.precision_m:g} m > {cfg.precision_gps_max_m:g} m")
            for code, msg in self._controles_contextuels(lon, lat, cree, str(p.appareil)):
                m(code, msg)

        statut = StatutSignalement.REJETE if rejet else StatutSignalement.A_VERIFIER
        volume_m3 = cfg.volume_m3[p.volume]
        score = None if rejet else round(volume_m3 * (0.5 ** len(motifs)), 4)  # trie la file, ne valide jamais
        self.cx.execute(
            """INSERT INTO signalements (id, empreinte, feature_json, lon, lat, cree_le, recu_le, appareil, equipe,
               type_depot, volume, volume_m3, precision_m, origine, canal, statut, motifs_json, score_priorite,
               photo_sha256) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (str(p.id), empreinte, json.dumps(canonique, ensure_ascii=False), lon, lat, _iso(cree), _iso(maintenant),
             str(p.appareil), p.equipe, p.type_depot.value, p.volume.value, volume_m3, p.precision_m,
             p.origine.value, canal, statut.value, json.dumps([x.model_dump(mode="json") for x in motifs]), score,
             p.photo.sha256 if p.photo else None),
        )
        ligne = self.cx.execute("SELECT * FROM signalements WHERE id = ?", (str(p.id),)).fetchone()
        return 201, self._reponse(ligne)

    def _controles_contextuels(self, lon: float, lat: float, cree: datetime, appareil: str):
        cfg = self.params.signalements
        # Doublon probable : autre signalement non rejeté, proche dans l'espace et le temps.
        dlon, dlat = delta_deg(cfg.doublon_distance_m, lat)
        fen = timedelta(days=cfg.doublon_fenetre_jours)
        proches = self.cx.execute(
            """SELECT id, lon, lat FROM signalements WHERE statut != 'rejete'
               AND lon BETWEEN ? AND ? AND lat BETWEEN ? AND ? AND cree_le BETWEEN ? AND ?""",
            (lon - dlon, lon + dlon, lat - dlat, lat + dlat, _iso(cree - fen), _iso(cree + fen)),
        ).fetchall()
        meilleurs = sorted((haversine_m(lon, lat, r["lon"], r["lat"]), r["id"]) for r in proches)
        if meilleurs and meilleurs[0][0] <= cfg.doublon_distance_m:
            d, autre = meilleurs[0]
            yield Motif.DOUBLON_PROBABLE, f"À {d:.0f} m du signalement {autre} (fusion seulement sur décision Laabal)"

        # Vitesse impossible : signalements voisins dans le temps du même appareil.
        voisins = self.cx.execute(
            """SELECT lon, lat, cree_le FROM signalements WHERE appareil = ? AND statut != 'rejete'
               AND cree_le BETWEEN ? AND ?""",
            (appareil, _iso(cree - timedelta(hours=6)), _iso(cree + timedelta(hours=6))),
        ).fetchall()
        for r in voisins:
            dist = haversine_m(lon, lat, r["lon"], r["lat"])
            dt_h = max(abs((cree - _dt(r["cree_le"])).total_seconds()), 1.0) / 3600
            if dist > 50 and dist / 1000 / dt_h > cfg.vitesse_max_kmh:
                yield Motif.VITESSE_IMPOSSIBLE, f"Déplacement de {dist / 1000:.1f} km à {dist / 1000 / dt_h:.0f} km/h"
                break

        # Inondation : trop de signalements du même appareil dans l'heure précédente.
        n = self.cx.execute(
            "SELECT COUNT(*) FROM signalements WHERE appareil = ? AND cree_le BETWEEN ? AND ?",
            (appareil, _iso(cree - timedelta(hours=1)), _iso(cree)),
        ).fetchone()[0]
        if n >= cfg.max_par_appareil_heure:
            yield Motif.INONDATION_APPAREIL, f"{n} signalements du même appareil dans l'heure précédente"

    def _rejet_technique(self, e: ValidationError, brut, canal, source, index, maintenant) -> ReponseErreur:
        erreurs = [ErreurChamp(champ=".".join(str(x) for x in err["loc"]) or "(racine)", message=err["msg"])
                   for err in e.errors()]
        champs = [x.champ for x in erreurs]
        props = brut.get("properties") if isinstance(brut, dict) else None
        version = props.get("schema_version") if isinstance(props, dict) else None
        if version is not None and version != 1:
            code, msg = Motif.VERSION_SCHEMA, "Version de contrat non prise en charge (attendu schema_version = 1)"
        elif champs and all(c.startswith("geometry") for c in champs):
            code, msg = Motif.GEOMETRIE_INVALIDE, "Géométrie invalide (attendu un Point [lon, lat])"
        else:
            code, msg = Motif.CHAMP_INVALIDE, "Signalement mal formé"
        self._journal(maintenant, canal, source, index, code, msg + " : " + "; ".join(champs), brut)
        return ReponseErreur(code=code, message=msg, erreurs=erreurs)

    def _journal(self, maintenant, canal, source, index, code, message, brut) -> None:
        try:
            extrait = json.dumps(brut, ensure_ascii=False, default=str)[:EXTRAIT_MAX]
        except Exception:  # noqa: BLE001
            extrait = repr(brut)[:EXTRAIT_MAX]
        self.cx.execute(
            "INSERT INTO rejets_techniques (recu_le, canal, source, index_element, code, message, extrait) "
            "VALUES (?,?,?,?,?,?,?)",
            (_iso(maintenant), canal, source, index, str(code), message, extrait),
        )

    def _reponse(self, ligne: sqlite3.Row, deja_recu: bool = False) -> ReponseSignalement:
        return ReponseSignalement(
            id=ligne["id"],
            statut=ligne["statut"],
            recu_le=_dt(ligne["recu_le"]),
            motifs=json.loads(ligne["motifs_json"]),
            photo_attendue=bool(ligne["photo_sha256"]) and not ligne["photo_recue"],
            deja_recu=deja_recu,
        )

    def statut(self, id_: str) -> ReponseSignalement | None:
        ligne = self.cx.execute("SELECT * FROM signalements WHERE id = ?", (id_,)).fetchone()
        return self._reponse(ligne) if ligne else None

    def statuts_appareil(self, appareil: str) -> list[ReponseSignalement]:
        lignes = self.cx.execute("SELECT * FROM signalements WHERE appareil = ? ORDER BY cree_le", (appareil,))
        return [self._reponse(x) for x in lignes]

    # ------------------------------------------------------------------ photos

    def recevoir_photo(self, id_: str, octets: bytes, content_type: str | None) -> tuple[int, str]:
        """Renvoie (code HTTP, message). Contrôles décrits dans le contrat §4.4."""
        with self._verrou:
            ligne = self.cx.execute("SELECT * FROM signalements WHERE id = ?", (id_,)).fetchone()
            if not ligne:
                return 404, "Signalement inconnu : envoyer d'abord le signalement"
            if not ligne["photo_sha256"]:
                return 409, "Aucune photo déclarée pour ce signalement"
            if len(octets) > PHOTO_OCTETS_MAX:
                return 413, f"Photo trop lourde ({len(octets)} octets > {PHOTO_OCTETS_MAX})"
            if (content_type or "").split(";")[0].strip() != "image/jpeg" or not octets.startswith(b"\xff\xd8\xff"):
                return 415, "Seul le JPEG est accepté"
            if b"Exif\x00\x00" in octets[:65536]:
                return 422, "La photo contient des métadonnées EXIF : la réencoder (canvas.toBlob) avant envoi"
            sha = hashlib.sha256(octets).hexdigest()
            if sha != ligne["photo_sha256"]:
                return 409, "Empreinte SHA-256 différente de celle déclarée"
            if ligne["photo_recue"]:
                return 204, "Déjà reçue"

            self.dossier_photos.mkdir(parents=True, exist_ok=True)
            chemin = self.dossier_photos / f"{id_}.jpg"
            chemin.write_bytes(octets)
            maintenant = _iso(self.maintenant())
            self.cx.execute("BEGIN")
            self.cx.execute("INSERT INTO photos (signalement_id, sha256, octets, chemin, recu_le) VALUES (?,?,?,?,?)",
                            (id_, sha, len(octets), str(chemin), maintenant))
            self.cx.execute("UPDATE signalements SET photo_recue = 1 WHERE id = ?", (id_,))
            autre = self.cx.execute("SELECT signalement_id FROM photos WHERE sha256 = ? AND signalement_id != ?",
                                    (sha, id_)).fetchone()
            if autre and ligne["statut"] != StatutSignalement.REJETE.value:
                motifs = json.loads(ligne["motifs_json"])
                motifs.append({"code": Motif.PHOTO_REPETEE.value,
                               "message": f"Photo identique à celle du signalement {autre[0]}"})
                self.cx.execute("UPDATE signalements SET motifs_json = ? WHERE id = ?", (json.dumps(motifs), id_))
            self.cx.execute("COMMIT")
            return 204, "Reçue"
