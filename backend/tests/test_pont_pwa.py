"""Pont PWA terrain ↔ plateforme, sur le VRAI schéma de pwa/backend/app/db.py (lu dans le fichier)."""

from __future__ import annotations

import ast
import hashlib
import io
import sqlite3
import uuid
from datetime import UTC, datetime

import pytest
from PIL import Image

from app import config, db
from app.ingest import decisions as dec
from app.ingest.pont_pwa import synchroniser
from app.ingest.service import Ingesteur
from app.params.loader import charger

MAINTENANT = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)
MS = int(MAINTENANT.timestamp() * 1000)


def _schema_pwa() -> str:
    """Le schéma de la PWA, extrait de son code : le test casse si l'équipe PWA le change."""
    source = (config.ROOT / "pwa" / "backend" / "app" / "db.py").read_text(encoding="utf-8")
    for noeud in ast.parse(source).body:
        if isinstance(noeud, ast.Assign) and getattr(noeud.targets[0], "id", "") == "SCHEMA":
            return noeud.value.value
    raise AssertionError("SCHEMA introuvable dans pwa/backend/app/db.py")


def _jpeg() -> bytes:
    sortie = io.BytesIO()
    Image.new("RGB", (64, 48), (120, 90, 60)).save(sortie, format="JPEG")
    return sortie.getvalue()


@pytest.fixture
def env(tmp_path):
    base = tmp_path / "laabal.db"
    pwa = sqlite3.connect(base)
    pwa.executescript(_schema_pwa())
    pwa.execute("INSERT INTO agents (id, username, display_name, password_hash, role, created_at) VALUES "
                "('agent1', 'agent1', 'Agent Un', 'x', 'agent', 0)")
    pwa.commit()
    photos = tmp_path / "photos"
    photos.mkdir()
    cx = db.connecter(tmp_path / "plateforme.sqlite")
    ing = Ingesteur(cx, charger(), maintenant=lambda: MAINTENANT, dossier_photos=tmp_path / "recues")
    return pwa, base, photos, cx, ing


def _rapport(pwa, photos, *, lat=12.3714, lon=-1.5197, source="gps", photo=True, categorie="bac_plein"):
    rid = str(uuid.uuid4())
    sha = None
    if photo:
        donnees = _jpeg()
        sha = hashlib.sha256(donnees).hexdigest()
        (photos / f"{rid}.jpg").write_bytes(donnees)
    pwa.execute(
        """INSERT INTO reports (id, agent_id, device_id, created_at_client, received_at, category, volume_estimate,
           note, lat, lon, accuracy_m, position_timestamp, position_source, position_status, photo_path, photo_sha256,
           photo_received_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (rid, "agent1", str(uuid.uuid4()), MS - 3_600_000, MS - 3_500_000, categorie, "moyen", "Derrière le marché",
         lat if source != "none" else None, lon if source != "none" else None,
         8.0 if source == "gps" else None, MS - 3_600_000 if source == "gps" else None, source,
         "ok" if source == "gps" else ("imprecise" if source == "manual" else "a_corriger"),
         f"photos/{rid}.jpg" if photo else None, sha, MS - 3_400_000 if photo else None),
    )
    pwa.commit()
    return rid


def test_aller_conversion_photo_et_idempotence(env):
    pwa, base, photos, cx, ing = env
    rid = _rapport(pwa, photos)
    b = synchroniser(cx, ing, base, photos, maintenant_ms=MS)
    assert b["transferes"] == 1 and b["photos"] == 1 and b["erreurs"] == 0
    s = cx.execute("SELECT * FROM signalements WHERE id = ?", (rid,)).fetchone()
    assert s["type_depot"] == "menager" and s["volume"] == "brouette" and s["origine"] == "terrain"
    assert s["canal"] == "pwa" and s["photo_recue"] == 1 and s["statut"] == "a_verifier"
    assert "Agent Un" not in s["feature_json"] and "agent1" not in s["feature_json"], "jamais le nom de l'agent"
    assert "[PWA : bac plein]" in s["feature_json"]
    # Deuxième passage : rien de neuf, aucun doublon.
    b2 = synchroniser(cx, ing, base, photos, maintenant_ms=MS)
    assert b2["transferes"] == 0 and b2["deja_transferes"] == 1
    assert cx.execute("SELECT COUNT(*) FROM signalements").fetchone()[0] == 1


def test_photo_reencodee_par_la_pwa_transmise(env):
    """La PWA réencode la photo : l'empreinte en base n'est plus celle du fichier. Le pont doit suivre le fichier."""
    pwa, base, photos, cx, ing = env
    rid = _rapport(pwa, photos)
    tampon = io.BytesIO()
    Image.new("RGB", (64, 48), (10, 200, 30)).save(tampon, format="JPEG", quality=70)
    (photos / f"{rid}.jpg").write_bytes(tampon.getvalue())  # fichier différent de l'empreinte annoncée
    b = synchroniser(cx, ing, base, photos, maintenant_ms=MS)
    assert b["photos"] == 1
    assert cx.execute("SELECT photo_recue FROM signalements WHERE id = ?", (rid,)).fetchone()[0] == 1


def test_position_absente_mise_de_cote(env):
    pwa, base, photos, cx, ing = env
    _rapport(pwa, photos, source="none", photo=False)
    b = synchroniser(cx, ing, base, photos, maintenant_ms=MS)
    assert b["sans_position"] == 1 and b["transferes"] == 0


def test_position_manuelle_a_verifier(env):
    pwa, base, photos, cx, ing = env
    rid = _rapport(pwa, photos, source="manual", photo=False)
    synchroniser(cx, ing, base, photos, maintenant_ms=MS)
    motifs = cx.execute("SELECT motifs_json FROM signalements WHERE id = ?", (rid,)).fetchone()[0]
    assert "GPS_IMPRECIS" in motifs


def test_piege_hors_perimetre_passe_par_le_meme_circuit(env):
    pwa, base, photos, cx, ing = env
    rid = _rapport(pwa, photos, lat=11.1771, lon=-4.2979, photo=False)  # Bobo-Dioulasso
    synchroniser(cx, ing, base, photos, maintenant_ms=MS)
    statut = cx.execute("SELECT statut FROM signalements WHERE id = ?", (rid,)).fetchone()[0]
    assert statut == "rejete"
    # Le retour informe aussi l'agent du rejet.
    synchroniser(cx, ing, base, photos, maintenant_ms=MS)
    assert pwa.execute("SELECT status FROM reports WHERE id = ?", (rid,)).fetchone()[0] == "rejete"


def test_retour_decision_laabal_vers_la_pwa(env):
    pwa, base, photos, cx, ing = env
    rid = _rapport(pwa, photos)
    synchroniser(cx, ing, base, photos, maintenant_ms=MS)
    dec.decider(cx, rid, dec.Decision(decision="confirmer", motif="Vu sur place", equipe="Laabal 3"), MAINTENANT)
    b = synchroniser(cx, ing, base, photos, maintenant_ms=MS)
    assert b["statuts_renvoyes"] >= 1
    pwa_cx = sqlite3.connect(base)
    assert pwa_cx.execute("SELECT status FROM reports WHERE id = ?", (rid,)).fetchone()[0] == "confirme"
    decision = pwa_cx.execute("SELECT team, decision, reason FROM report_decisions WHERE report_id = ?", (rid,)).fetchall()
    assert decision == [("Laabal 3", "confirmer", "Vu sur place")]
    # Idempotent : pas de décision dupliquée au passage suivant.
    synchroniser(cx, ing, base, photos, maintenant_ms=MS)
    assert pwa_cx.execute("SELECT COUNT(*) FROM report_decisions").fetchone()[0] == 1


def test_base_absente(tmp_path):
    cx = db.connecter(tmp_path / "p.sqlite")
    b = synchroniser(cx, Ingesteur(cx, charger()), tmp_path / "absente.db", tmp_path)
    assert "introuvable" in b["message"]


# ---------------------------------------------------------------------------------------------- mode HTTP (PWA déployée)

CLE = "cle-partagee-de-test-" + "z" * 20


def _pwa_http(base, photos, cle=CLE):
    """Simule les routes /api/pont/* de pwa/backend/app/pont.py, sur la même base SQLite."""
    import json as _json

    import httpx

    def repondre(req: httpx.Request) -> httpx.Response:
        if req.headers.get("X-Pont-Cle") != cle:
            return httpx.Response(401, json={"detail": "cle_pont_invalide"})
        c = sqlite3.connect(base)
        c.row_factory = sqlite3.Row
        try:
            chemin = req.url.path
            if req.method == "GET" and chemin == "/api/pont/reports":
                lignes = []
                for r in c.execute("SELECT * FROM reports ORDER BY received_at"):
                    d = {k: r[k] for k in r.keys() if k not in ("agent_id", "photo_path")}
                    d["flags"] = _json.loads(d["flags"])
                    d["photo_disponible"] = r["photo_path"] is not None
                    lignes.append(d)
                return httpx.Response(200, json={"reports": lignes})
            if req.method == "GET" and chemin.endswith("/photo"):
                fichier = photos / f"{chemin.split('/')[-2]}.jpg"
                return httpx.Response(200, content=fichier.read_bytes(), headers={"content-type": "image/jpeg"}) \
                    if fichier.exists() else httpx.Response(404, json={"detail": "photo_absente"})
            if req.method == "POST" and chemin == "/api/pont/statuts":
                for s in _json.loads(req.content)["statuts"]:
                    c.execute("UPDATE reports SET status = ? WHERE id = ?", (s["status"], s["id"]))
                    d = s["decision"]
                    if d and not c.execute("SELECT 1 FROM report_decisions WHERE report_id=? AND decided_at=?",
                                           (s["id"], d["decided_at"])).fetchone():
                        c.execute("INSERT INTO report_decisions (report_id, team, decided_at, decision, reason) "
                                  "VALUES (?,?,?,?,?)", (s["id"], d["team"], d["decided_at"], d["decision"], d["reason"]))
                c.commit()
                return httpx.Response(200, json={"mis_a_jour": 1, "inconnus": []})
            return httpx.Response(404, json={"detail": "Not Found"})
        finally:
            c.close()

    return httpx.Client(base_url="https://pwa.example.test", transport=httpx.MockTransport(repondre))


def test_mode_http_aller_photo_retour(env):
    from app.ingest.pont_pwa import SourceHttp

    pwa, base, photos, cx, ing = env
    rid = _rapport(pwa, photos)
    source = lambda: SourceHttp("https://pwa.example.test", CLE, client=_pwa_http(base, photos))  # noqa: E731
    b = synchroniser(cx, ing, maintenant_ms=MS, source=source())
    assert b["mode"] == "http" and b["transferes"] == 1 and b["photos"] == 1 and b["erreurs"] == 0
    s = cx.execute("SELECT origine, statut FROM signalements WHERE id = ?", (rid,)).fetchone()
    assert s["origine"] == "terrain"
    dec.decider(cx, rid, dec.Decision(decision="confirmer", motif="Vu sur place", equipe="Laabal 3"), MAINTENANT)
    b = synchroniser(cx, ing, maintenant_ms=MS, source=source())
    assert b["deja_transferes"] == 1 and b["statuts_renvoyes"] == 1
    pwa_cx = sqlite3.connect(base)
    assert pwa_cx.execute("SELECT status FROM reports WHERE id = ?", (rid,)).fetchone()[0] == "confirme"
    assert pwa_cx.execute("SELECT team FROM report_decisions WHERE report_id = ?", (rid,)).fetchall() == [("Laabal 3",)]
    assert synchroniser(cx, ing, maintenant_ms=MS, source=source())["statuts_renvoyes"] == 0


def test_mode_http_cle_refusee(env):
    from app.ingest.pont_pwa import ErreurPont, SourceHttp

    pwa, base, photos, cx, ing = env
    _rapport(pwa, photos)
    with pytest.raises(ErreurPont, match="clé refusée"):
        synchroniser(cx, ing, maintenant_ms=MS,
                     source=SourceHttp("https://pwa.example.test", "mauvaise", client=_pwa_http(base, photos)))


def test_mode_http_choisi_par_la_configuration(env, monkeypatch):
    from app.ingest import pont_pwa

    *_, cx, ing = env
    monkeypatch.setenv("OUAGA_PWA_URL", "https://pwa.example.test/")
    monkeypatch.delenv("OUAGA_PWA_CLE", raising=False)
    assert pont_pwa.config_http() == ("https://pwa.example.test", "")
    b = synchroniser(cx, ing)
    assert b["mode"] == "http" and "OUAGA_PWA_CLE" in b["message"]
    assert pont_pwa.etat(cx)["mode"] == "http"
