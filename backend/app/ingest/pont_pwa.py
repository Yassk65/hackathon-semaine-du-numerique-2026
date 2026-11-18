"""Pont PWA terrain (pwa/backend, base `laabal.db`) ↔ plateforme (circuit d'ingestion + Laabal).

ALLER  : chaque rapport de la PWA (même UUID) est converti au contrat de la plateforme
         (docs/CONTRAT_PWA_API.md) et passe par le MÊME circuit que tout signalement :
         contrôles, pièges, file Laabal. Sa photo floutée est transmise ensuite (empreinte vérifiée).
RETOUR : les statuts et décisions Laabal de la plateforme sont réécrits dans la base de la PWA
         (`reports.status`, `report_decisions`) : l'agent voit « Confirmé » / « Rejeté » dans son
         application, via la route /api/reports/status qui existe déjà côté PWA.

Le code de la PWA n'est pas modifié : on lit et on écrit sa base SQLite (mode WAL, accès concurrent sûr).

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
ATTENTE_PHOTO_MS = 30 * 60 * 1000  # au-delà, on transmet le rapport sans la photo annoncée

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
                 photos_pwa: Path | None = None, maintenant_ms: int | None = None) -> dict[str, Any]:
    """Un passage complet aller + retour. Idempotent : peut tourner en boucle."""
    defaut_db, defaut_photos = chemins()
    base_pwa, photos_pwa = base_pwa or defaut_db, photos_pwa or defaut_photos
    bilan = {"base_pwa": str(base_pwa), "lus": 0, "transferes": 0, "deja_transferes": 0, "photos": 0,
             "sans_position": 0, "attente_photo": 0, "erreurs": 0, "statuts_renvoyes": 0}
    if not base_pwa.exists():
        return {**bilan, "message": "Base de la PWA introuvable (lancer le backend PWA ou régler OUAGA_PWA_DB)"}
    cx.executescript(SCHEMA_PONT)
    maintenant_ms = maintenant_ms or int(time.time() * 1000)
    horodatage = _iso(maintenant_ms)
    pwa = sqlite3.connect(base_pwa, timeout=5)
    pwa.row_factory = sqlite3.Row
    try:
        etats = {r["report_id"]: r for r in cx.execute("SELECT * FROM pont_pwa")}
        for r in pwa.execute("SELECT * FROM reports ORDER BY received_at"):
            bilan["lus"] += 1
            etat = etats.get(r["id"])
            if etat and etat["etat"] == "transfere" and (etat["photo_transmise"] or not r["photo_sha256"]):
                bilan["deja_transferes"] += 1
                continue
            photo = _photo(r, photos_pwa)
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
        bilan["statuts_renvoyes"] = _renvoyer_statuts(cx, pwa, maintenant_ms)
        pwa.commit()
    finally:
        pwa.close()
    return bilan


def _noter(cx, rid, etat, http, photo, quand, detail) -> None:
    cx.execute(
        """INSERT INTO pont_pwa (report_id, etat, http, photo_transmise, maj_le, detail) VALUES (?,?,?,?,?,?)
           ON CONFLICT(report_id) DO UPDATE SET etat = excluded.etat, http = COALESCE(excluded.http, http),
           photo_transmise = MAX(photo_transmise, excluded.photo_transmise), maj_le = excluded.maj_le,
           detail = excluded.detail""",
        (rid, etat, http, photo, quand, detail),
    )


def _renvoyer_statuts(cx: sqlite3.Connection, pwa: sqlite3.Connection, maintenant_ms: int) -> int:
    """Statut plateforme → PWA, avec la dernière décision Laabal (équipe, motif) quand il y en a une."""
    n = 0
    lignes = cx.execute(
        """SELECT p.report_id, p.statut_renvoye, s.statut FROM pont_pwa p
           JOIN signalements s ON s.id = p.report_id WHERE p.etat = 'transfere'""").fetchall()
    for ligne in lignes:
        if ligne["statut"] == ligne["statut_renvoye"]:
            continue
        pwa.execute("UPDATE reports SET status = ? WHERE id = ?", (ligne["statut"], ligne["report_id"]))
        decision = cx.execute(
            "SELECT decision, motif, equipe, decide_le FROM decisions WHERE signalement_id = ? ORDER BY id DESC LIMIT 1",
            (ligne["report_id"],)).fetchone()
        if decision:
            quand = int(datetime.fromisoformat(decision["decide_le"]).timestamp() * 1000)
            deja = pwa.execute("SELECT 1 FROM report_decisions WHERE report_id = ? AND decided_at = ?",
                               (ligne["report_id"], quand)).fetchone()
            if not deja:
                pwa.execute("INSERT INTO report_decisions (report_id, team, decided_at, decision, reason) "
                            "VALUES (?,?,?,?,?)",
                            (ligne["report_id"], decision["equipe"], quand, decision["decision"], decision["motif"]))
        cx.execute("UPDATE pont_pwa SET statut_renvoye = ? WHERE report_id = ?", (ligne["statut"], ligne["report_id"]))
        n += 1
    return n


def etat(cx: sqlite3.Connection) -> dict[str, Any]:
    cx.executescript(SCHEMA_PONT)
    compte = {r["etat"]: r["n"] for r in cx.execute("SELECT etat, COUNT(*) AS n FROM pont_pwa GROUP BY etat")}
    base, photos = chemins()
    return {"base_pwa": str(base), "base_presente": base.exists(), "photos_pwa": str(photos), "etats": compte,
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
