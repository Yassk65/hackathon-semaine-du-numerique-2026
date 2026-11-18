from __future__ import annotations

import hashlib
import io

import pytest
from PIL import Image

from conftest import DEVICE_B, post_report, report_payload


def jpeg_with_exif(size=(320, 240), color=(200, 30, 30)) -> bytes:
    img = Image.new("RGB", size, color)
    exif = Image.Exif()
    exif[0x010F] = "FabricantTest"  # Make
    exif[0x0110] = "ModeleTest"  # Model
    exif[0x8825] = {2: (12.0, 22.0, 17.0), 4: (1.0, 31.0, 11.0)}  # GPSInfo
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif, quality=90)
    return buf.getvalue()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def put_photo(client, headers, rid, data, digest=None, ctype="image/jpeg"):
    return client.put(
        f"/api/reports/{rid}/photo",
        content=data,
        headers={**headers, "Content-Type": ctype, "X-Photo-Sha256": digest or sha(data)},
    )


@pytest.fixture
def report_with_photo(client, agents, auth):
    data = jpeg_with_exif()
    p = report_payload(photoSha256=sha(data))
    assert post_report(client, auth(agents["alice"]), p).status_code == 201
    return p["id"], data


def test_photo_acceptee_et_reencodee_sans_exif(client, conn, settings, agents, auth, report_with_photo):
    rid, data = report_with_photo
    assert Image.open(io.BytesIO(data)).getexif()  # l'original de test contient bien de l'EXIF
    r = put_photo(client, auth(agents["alice"]), rid, data)
    assert r.status_code == 201, r.text
    stored = settings.photos_dir / f"{rid}.jpg"
    assert stored.exists()
    with Image.open(stored) as im:
        assert im.format == "JPEG"
        assert len(im.getexif()) == 0
        assert "exif" not in im.info and "icc_profile" not in im.info
    assert b"Exif\x00\x00" not in stored.read_bytes()
    row = conn.execute("SELECT photo_path, photo_sha256, photo_received_at FROM reports WHERE id = ?", (rid,)).fetchone()
    assert row["photo_path"] == f"photos/{rid}.jpg"
    assert row["photo_sha256"] == sha(data)
    assert row["photo_received_at"] is not None
    st = client.get(f"/api/reports/status?ids={rid}", headers=auth(agents["alice"])).json()
    assert st["reports"][0]["photoReceived"] is True


def test_photo_rejouee_idempotente(client, settings, agents, auth, report_with_photo):
    rid, data = report_with_photo
    h = auth(agents["alice"])
    assert put_photo(client, h, rid, data).status_code == 201
    stored = settings.photos_dir / f"{rid}.jpg"
    mtime = stored.stat().st_mtime_ns
    for _ in range(3):
        r = put_photo(client, h, rid, data)
        assert r.status_code == 200
        assert r.json()["duplicate"] is True
    assert stored.stat().st_mtime_ns == mtime  # pas de réécriture
    assert len(list(settings.photos_dir.glob("*.jpg"))) == 1


def test_mauvais_sha256_refuse(client, settings, agents, auth, report_with_photo):
    rid, data = report_with_photo
    r = put_photo(client, auth(agents["alice"]), rid, data[:-10] + b"\x00" * 10, digest=sha(data))
    assert r.status_code == 422
    assert not (settings.photos_dir / f"{rid}.jpg").exists()


def test_sha256_different_de_celui_annonce_409(client, agents, auth, report_with_photo):
    rid, _ = report_with_photo
    other = jpeg_with_exif(color=(0, 0, 255))
    assert put_photo(client, auth(agents["alice"]), rid, other).status_code == 409


def test_non_jpeg_refuse(client, agents, auth):
    buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buf, "PNG")
    png = buf.getvalue()
    p = report_payload()
    post_report(client, auth(agents["alice"]), p)
    assert put_photo(client, auth(agents["alice"]), p["id"], png).status_code == 415
    # Mauvais Content-Type
    jpg = jpeg_with_exif()
    assert put_photo(client, auth(agents["alice"]), p["id"], jpg, ctype="image/png").status_code == 415


def test_faux_jpeg_illisible_refuse(client, agents, auth):
    p = report_payload()
    post_report(client, auth(agents["alice"]), p)
    fake = b"\xff\xd8\xff\xe0" + b"pas une image" * 10
    assert put_photo(client, auth(agents["alice"]), p["id"], fake).status_code == 422


def test_mauvais_proprietaire_refuse(client, settings, agents, auth, report_with_photo):
    rid, data = report_with_photo
    r = put_photo(client, auth(agents["bob"], DEVICE_B), rid, data)
    assert r.status_code == 403
    assert not (settings.photos_dir / f"{rid}.jpg").exists()


def test_rapport_inexistant_404(client, agents, auth):
    data = jpeg_with_exif()
    r = put_photo(client, auth(agents["alice"]), "6f1c2a1e-0000-4000-8000-000000000000", data)
    assert r.status_code == 404


def test_photo_trop_lourde_413(client, agents, auth, app):
    app.state.settings.max_photo_bytes = 1000
    p = report_payload()
    post_report(client, auth(agents["alice"]), p)
    data = jpeg_with_exif(size=(400, 400))
    assert len(data) > 1000
    assert put_photo(client, auth(agents["alice"]), p["id"], data).status_code == 413


def test_photo_sans_jeton_401(client, report_with_photo):
    rid, data = report_with_photo
    assert put_photo(client, {}, rid, data).status_code == 401
