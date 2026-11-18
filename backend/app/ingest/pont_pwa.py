"""Pont PWA terrain (pwa/backend, base `laabal.db`) ↔ plateforme (circuit d'ingestion + Laabal).

ALLER  : chaque rapport de la PWA (même UUID) est converti au contrat de la plateforme
         (docs/CONTRAT_PWA_API.md) et passe par le MÊME circuit que tout signalement :
         contrôles, pièges, file Laabal. Sa photo floutée est transmise ensuite (empreinte vérifiée).
RETOUR : les statuts et décisions Laabal de la plateforme sont réécrits dans la base de la PWA
         (`reports.status`, `report_decisions`) : l'agent voit « Confirmé » / « Rejeté » dans son
         application, via la route /api/reports/status qui existe déjà côté PWA.

Deux modes d'accès à la PWA :
- LOCAL (par défaut) : même machine, on lit et on écrit sa base SQLite (mode WAL, accès concurrent sûr) ;
- HTTP : PWA déployée ailleurs (OUAGA_PWA_URL + OUAGA_PWA_CLE, ou fichier data/pont_pwa.env non versionné) :
  routes /api/pont/* du backend PWA (pwa/backend/app/pont.py), protégées par une clé partagée (PONT_CLE côté PWA).

Conversions (provisoires, à valider avec l'équipe PWA et Laabal) :
- catégorie  → type_depot : depotoir_sauvage → mixte, bac_plein → menager, caniveau_bouche → autre, autre → autre
               (la catégorie d'origine est gardée en tête du commentaire) ;
- volume     → faible → sac, moyen → brouette, important → charrette ;
- position   : GPS → précision réelle ; position manuelle → précision 100 m (donc « à vérifier ») ;
               aucune position → rapport mis de côté (motif « position absente »), retenté plus tard ;
- identité   : seul l'identifiant anonyme de l'appareil est transmis (jamais le nom de l'agent).
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app import config
from app.ingest.service import Ingesteur

CATEGORIES = {"depotoir_sauvage": "mixte", "bac_plein": "menager", "caniveau_bouche": "autre", "autre": "autre"}
LIBELLES = {"depotoir_sauvage": "dépotoir sauvage", "bac_plein": "bac plein", "caniveau_bouche": "caniveau bouché",
            "autre": "autre"}
VOLUMES = {"faible": "sac", "moyen": "brouette", "important": "charrette"}
PRECISION_MANUELLE_M = 100.0
ATTENTE_PHOTO_MS = 30 * 60 * 1000
DERNIERE_ERREUR: str | None = None  # dernier échec de la synchronisation automatique  # au-delà, on transmet le rapport sans la photo annoncée

SCHEMA_PONT = """
CREATE TABLE IF NOT EXISTS pont_pwa (
  report_id     TEXT PRIMARY KEY,
  etat          TEXT NOT NULL CHECK (etat IN ('transfere', 'sans_position', 'attente_photo', 'erreur')),
  http          INTEGER,
  photo_transmise INTEGER NOT NULL DEFAULT 0,
  statut_renvoye  TEXT,
  maj_le        TEXT NOT NULL,
  detail        TEXT
);
"""


class ErreurPont(RuntimeError):
    pass


def config_http() -> tuple[str, str] | None:
    """(url, clé) si la PWA est distante. Variables d'environnement, sinon data/pont_pwa.env (non versionné)."""
    url, cle = os.environ.get("OUAGA_PWA_URL", "").strip(), os.environ.get("OUAGA_PWA_CLE", "").strip()
    fichier = config.ROOT / "data" / "pont_pwa.env"
    if not url and fichier.exists():
        valeurs = dict(ligne.split("=", 1) for ligne in fichier.read_text(encoding="utf-8").splitlines()
                       if "=" in ligne and not ligne.lstrip().startswith("#"))
        url, cle = valeurs.get("OUAGA_PWA_URL", "").strip(), valeurs.get("OUAGA_PWA_CLE", "").strip()
    return (url.rstrip("/"), cle) if url else None


class SourceLocale:
    """Base SQLite de la PWA sur la même machine."""

    def __init__(self, base: Path, photos: Path) -> None:
        self.nom, self.photos = str(base), photos
        self.cx = sqlite3.connect(base, timeout=5)
        self.cx.row_factory = sqlite3.Row

    def rapports(self) -> list[Any]:
        return self.cx.execute("SELECT * FROM reports ORDER BY received_at").fetchall()

    def photo(self, r: Any) -> bytes | None:
        return _photo(r, self.photos)

    def ecrire_statuts(self, statuts: list[dict[str, Any]]) -> None:
        for s in statuts:
            self.cx.execute("UPDATE reports SET status = ? WHERE id = ?", (s["status"], s["id"]))
            d = s.get("decision")
            if d and not self.cx.execute("SELECT 1 FROM report_decisions WHERE report_id = ? AND decided_at = ?",
                                         (s["id"], d["decided_at"])).fetchone():
                self.cx.execute("INSERT INTO report_decisions (report_id, team, decided_at, decision, reason) "
                                "VALUES (?,?,?,?,?)", (s["id"], d["team"], d["decided_at"], d["decision"], d["reason"]))
        self.cx.commit()

    def fermer(self) -> None:
        self.cx.close()


class SourceHttp:
    """PWA déployée ailleurs (tunnel, serveur) : routes /api/pont/* de son backend."""

    def __init__(self, url: str, cle: str, client: Any = None) -> None:
        import httpx

        self.nom = url
        # En-tête ngrok : évite sa page d'avertissement si la PWA passe par un tunnel ngrok.
        self.http = client or httpx.Client(base_url=url, timeout=30, headers={"ngrok-skip-browser-warning": "1"})
        self.http.headers["X-Pont-Cle"] = cle

    @staticmethod
    def _verifier(r: Any) -> Any:
        if r.status_code == 401:
            raise ErreurPont("clé refusée par la PWA : OUAGA_PWA_CLE différente de PONT_CLE")
        if r.status_code == 404:
            raise ErreurPont("pont désactivé côté PWA : PONT_CLE absente ou backend PWA pas à jour")
        r.raise_for_status()
        if "json" not in r.headers.get("content-type", ""):
            raise ErreurPont("la PWA ne renvoie pas de JSON : backend PWA pas à jour ou adresse incorrecte")
        return r

    def rapports(self) -> list[dict[str, Any]]:
        lignes = self._verifier(self.http.get("/api/pont/reports", params={"limite": 5000})).json()["reports"]
        for r in lignes:  # mêmes clés que la base locale
            r["photo_path"] = r["id"] if r.get("photo_disponible") else None
        return lignes

    def photo(self, r: dict[str, Any]) -> bytes | None:
        if not r.get("photo_disponible"):
            return None
        rep = self.http.get(f"/api/pont/reports/{r['id']}/photo")
        return rep.content if rep.status_code == 200 and rep.content[:3] == b"\xff\xd8\xff" else None

    def ecrire_statuts(self, statuts: list[dict[str, Any]]) -> None:
        if statuts:
            self._verifier(self.http.post("/api/pont/statuts", json={"statuts": statuts}))

    def fermer(self) -> None:
        self.http.close()


def chemins() -> tuple[Path, Path]:
    racine = config.ROOT / "pwa" / "backend" / "data"
    return (Path(os.environ.get("OUAGA_PWA_DB", racine / "laabal.db")),
            Path(os.environ.get("OUAGA_PWA_PHOTOS", racine / "photos")))


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat().replace("+00:00", "Z")


def _dimensions(jpeg: bytes) -> tuple[int, int]:
    from PIL import Image

    with Image.open(io.BytesIO(jpeg)) as im:
        return im.size


def convertir(r: sqlite3.Row, photo: bytes | None) -> dict[str, Any] | None:
    """Rapport PWA → Feature du contrat. None si la position manque."""
    if r["lat"] is None or r["lon"] is None:
        return None
    precision = r["accuracy_m"] if r["position_source"] == "gps" and r["accuracy_m"] else PRECISION_MANUELLE_M
    note = (r["note"] or "").strip()
    commentaire = f"[PWA : {LIBELLES.get(r['category'], r['category'])}]" + (f" {note}" if note else "")
    props: dict[str, Any] = {
        "schema_version": 1,
        "id": r["id"],
        "cree_le": _iso(r["created_at_client"]),
        "appareil": r["device_id"],
        "type_depot": CATEGORIES.get(r["category"], "autre"),
        "volume": VOLUMES.get(r["volume_estimate"], "brouette"),
        "precision_m": max(float(precision), 0.1),
        "commentaire": commentaire[:500],
        "origine": "terrain",
    }
    if photo is not None:
        largeur, hauteur = _dimensions(photo)
        props["photo"] = {
            # Empreinte du fichier TRANSMIS : la PWA réencode la photo à la réception (sans EXIF), donc son
            # fichier n'a plus l'empreinte annoncée par le téléphone.
            "sha256": hashlib.sha256(photo).hexdigest(), "largeur": largeur, "hauteur": hauteur, "octets": len(photo),
            # La PWA masque visages, personnes et véhicules sur le téléphone avant tout stockage ; le détail
            # des zones n'est pas transmis par son API : on n'invente pas de comptes.
            "floutage": {"detection_ok": True, "visages": 0, "plaques": 0, "zones_manuelles": 0},
        }
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]}, "properties": props}


def _photo(r: sqlite3.Row, dossier: Path) -> bytes | None:
    if not r["photo_path"]:
        return None
    fichier = dossier / Path(r["photo_path"]).name
    return fichier.read_bytes() if fichier.exists() else None


def synchroniser(cx: sqlite3.Connection, ingesteur: Ingesteur, base_pwa: Path | None = None,
                 photos_pwa: Path | None = None, maintenant_ms: int | None = None,
                 source: Any = None) -> dict[str, Any]:
    """Un passage complet aller + retour. Idempotent : peut tourner en boucle."""
    defaut_db, defaut_photos = chemins()
    distante = config_http() if source is None and base_pwa is None else None
    base_pwa, photos_pwa = base_pwa or defaut_db, photos_pwa or defaut_photos
    bilan = {"base_pwa": str(base_pwa), "mode": "local", "lus": 0, "transferes": 0, "deja_transferes": 0,
             "photos": 0, "sans_position": 0, "attente_photo": 0, "erreurs": 0, "statuts_renvoyes": 0}
    if source is None and distante:
        if not distante[1]:
            return {**bilan, "mode": "http", "base_pwa": distante[0], "message": "OUAGA_PWA_CLE manquante"}
        source = SourceHttp(*distante)
    elif source is None:
        if not base_pwa.exists():
            return {**bilan, "message": "Base de la PWA introuvable (lancer le backend PWA ou régler OUAGA_PWA_DB)"}
        source = SourceLocale(base_pwa, photos_pwa)
    if isinstance(source, SourceHttp):
        bilan.update(mode="http", base_pwa=source.nom)
    cx.executescript(SCHEMA_PONT)
    maintenant_ms = maintenant_ms or int(time.time() * 1000)
    horodatage = _iso(maintenant_ms)
    try:
        etats = {r["report_id"]: r for r in cx.execute("SELECT * FROM pont_pwa")}
        for r in source.rapports():
            bilan["lus"] += 1
            etat = etats.get(r["id"])
            if etat and etat["etat"] == "transfere" and (etat["photo_transmise"] or not r["photo_sha256"]):
                bilan["deja_transferes"] += 1
                continue
            photo = source.photo(r)
            if r["photo_sha256"] and photo is None and maintenant_ms - r["received_at"] < ATTENTE_PHOTO_MS \
                    and not (etat and etat["etat"] == "transfere"):
                _noter(cx, r["id"], "attente_photo", None, 0, horodatage, "photo annoncée, pas encore reçue")
                bilan["attente_photo"] += 1
                continue
            if not (etat and etat["etat"] == "transfere"):
                feature = convertir(r, photo)
                if feature is None:
                    _noter(cx, r["id"], "sans_position", None, 0, horodatage, "position absente : à corriger")
                    bilan["sans_position"] += 1
                    continue
                code, rep = ingesteur.recevoir(feature, canal="pwa", source="pont_pwa")
                if code not in (200, 201):
                    _noter(cx, r["id"], "erreur", code, 0, horodatage, getattr(rep, "message", "")[:300])
                    bilan["erreurs"] += 1
                    continue
                bilan["transferes"] += 1 if code == 201 else 0
                bilan["deja_transferes"] += 1 if code == 200 else 0
            # photo_transmise : 0 = à faire, 1 = transmise, 2 = abandonnée (signalement déjà transmis sans photo :
            # un signalement envoyé ne se modifie plus, la photo arrivée trop tard n'est pas rattachée).
            transmise, detail = 0, None
            declaree = cx.execute("SELECT photo_sha256 FROM signalements WHERE id = ?", (r["id"],)).fetchone()
            if photo is not None and declaree and declaree[0]:
                code_photo, detail = ingesteur.recevoir_photo(r["id"], photo, "image/jpeg")
                # 204 : transmise ; refus définitif (empreinte, format, EXIF) : abandonnée pour ne pas boucler.
                transmise = 1 if code_photo == 204 else (2 if code_photo in (409, 413, 415, 422) else 0)
                bilan["photos"] += transmise
            elif r["photo_sha256"]:
                transmise, detail = 2, "photo arrivée trop tard : signalement transmis sans photo"
            _noter(cx, r["id"], "transfere", 201, transmise, horodatage, detail)
        cx.commit()
        bilan["statuts_renvoyes"] = _renvoyer_statuts(cx, source)
    finally:
        source.fermer()
    return bilan


def _noter(cx, rid, etat, http, photo, quand, detail) -> None:
    cx.execute(
        """INSERT INTO pont_pwa (report_id, etat, http, photo_transmise, maj_le, detail) VALUES (?,?,?,?,?,?)
           ON CONFLICT(report_id) DO UPDATE SET etat = excluded.etat, http = COALESCE(excluded.http, http),
           photo_transmise = MAX(photo_transmise, excluded.photo_transmise), maj_le = excluded.maj_le,
           detail = excluded.detail""",
        (rid, etat, http, photo, quand, detail),
    )


def _renvoyer_statuts(cx: sqlite3.Connection, source: Any) -> int:
    """Statut plateforme → PWA, avec la dernière décision Laabal (équipe, motif) quand il y en a une."""
    lignes = cx.execute(
        """SELECT p.report_id, p.statut_renvoye, s.statut FROM pont_pwa p
           JOIN signalements s ON s.id = p.report_id WHERE p.etat = 'transfere'""").fetchall()
    lot: list[dict[str, Any]] = []
    for ligne in lignes:
        if ligne["statut"] == ligne["statut_renvoye"]:
            continue
        envoi: dict[str, Any] = {"id": ligne["report_id"], "status": ligne["statut"], "decision": None}
        decision = cx.execute(
            "SELECT decision, motif, equipe, decide_le FROM decisions WHERE signalement_id = ? ORDER BY id DESC LIMIT 1",
            (ligne["report_id"],)).fetchone()
        if decision:
            envoi["decision"] = {"team": decision["equipe"], "decision": decision["decision"],
                                 "reason": decision["motif"],
                                 "decided_at": int(datetime.fromisoformat(decision["decide_le"]).timestamp() * 1000)}
        lot.append(envoi)
    source.ecrire_statuts(lot)  # en cas d'échec, statut_renvoye ne bouge pas : renvoi au passage suivant
    for envoi in lot:
        cx.execute("UPDATE pont_pwa SET statut_renvoye = ? WHERE report_id = ?", (envoi["status"], envoi["id"]))
    cx.commit()
    return len(lot)


def etat(cx: sqlite3.Connection) -> dict[str, Any]:
    cx.executescript(SCHEMA_PONT)
    compte = {r["etat"]: r["n"] for r in cx.execute("SELECT etat, COUNT(*) AS n FROM pont_pwa GROUP BY etat")}
    base, photos = chemins()
    distante = config_http()
    if distante:
        return {"mode": "http", "pwa_url": distante[0], "cle_presente": bool(distante[1]),
                "derniere_erreur": DERNIERE_ERREUR, "etats": compte,
                "derniers": [dict(r) for r in cx.execute("SELECT * FROM pont_pwa ORDER BY maj_le DESC LIMIT 10")]}
    return {"mode": "local", "base_pwa": str(base), "base_presente": base.exists(), "photos_pwa": str(photos), "etats": compte,
            "derniers": [dict(r) for r in cx.execute("SELECT * FROM pont_pwa ORDER BY maj_le DESC LIMIT 10")]}


def main() -> None:
    import argparse

    from app import db
    from app.params.loader import charger

    ap = argparse.ArgumentParser(description="Pont PWA terrain ↔ plateforme")
    ap.add_argument("--boucle", type=float, default=0, help="relancer toutes les N secondes (0 = une fois)")
    args = ap.parse_args()
    cx = db.connecter()
    ing = Ingesteur(cx, charger())
    while True:
        print(json.dumps(synchroniser(cx, ing), ensure_ascii=False))
        if not args.boucle:
            break
        time.sleep(args.boucle)


if __name__ == "__main__":
    main()
