"""Réception idempotente de la photo floutée d'un rapport."""

from __future__ import annotations

import hashlib
import io
import os
import re
import sqlite3
import tempfile
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from PIL import Image, ImageOps, UnidentifiedImageError

from .db import now_ms, transaction
from .deps import CurrentAgent, current_agent, get_conn

router = APIRouter(prefix="/api/reports", tags=["photos"])

SHA_RE = re.compile(r"^[0-9a-f]{64}$")
JPEG_MAGIC = b"\xff\xd8\xff"
MAX_SIDE_PX = 4096
REENCODE_QUALITY = 85


async def _read_capped(request: Request, limit: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=f"photo trop lourde (max {limit // (1024 * 1024)} Mo)")
    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > limit:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=f"photo trop lourde (max {limit // (1024 * 1024)} Mo)")
    return bytes(buf)


def reencode_jpeg(data: bytes) -> bytes:
    """Ré-encode avec Pillow : supprime EXIF/XMP/ICC et tout contenu caché après l'image."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format != "JPEG":
                raise ValueError("format inattendu")
            if im.width > MAX_SIDE_PX or im.height > MAX_SIDE_PX:
                raise ValueError(f"image trop grande ({im.width}×{im.height}, max {MAX_SIDE_PX} px)")
            im.load()
            im = ImageOps.exif_transpose(im)  # au cas où un EXIF d'orientation subsisterait
            rgb = im.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise ValueError(f"image illisible ({e.__class__.__name__})") from e
    out = io.BytesIO()
    rgb.save(out, format="JPEG", quality=REENCODE_QUALITY, optimize=True)  # sans exif= ni icc_profile=
    return out.getvalue()


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".jpg")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


@router.put("/{report_id}/photo")
async def put_photo(
    report_id: UUID,
    request: Request,
    response: Response,
    agent: CurrentAgent = Depends(current_agent),
    conn: sqlite3.Connection = Depends(get_conn),
    x_photo_sha256: str = Header(..., alias="X-Photo-Sha256"),
    content_type: str = Header("", alias="Content-Type"),
) -> dict:
    settings = request.app.state.settings
    rid = str(report_id)
    sha = x_photo_sha256.strip().lower()
    if not SHA_RE.match(sha):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="X-Photo-Sha256 invalide (64 caractères hexadécimaux)")

    row = conn.execute("SELECT agent_id, photo_path, photo_sha256 FROM reports WHERE id = ?", (rid,)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="rapport inconnu : envoyez d'abord le rapport")
    if row["agent_id"] != agent.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="ce rapport appartient à un autre agent")

    # Idempotence : même empreinte déjà reçue = succès sans réécriture.
    if row["photo_path"] and row["photo_sha256"] == sha:
        response.status_code = status.HTTP_200_OK
        return {"id": rid, "photoReceived": True, "sha256": sha, "duplicate": True}
    if row["photo_sha256"] and row["photo_sha256"] != sha:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="empreinte différente de celle annoncée dans le rapport")

    if content_type.split(";")[0].strip().lower() != "image/jpeg":
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Content-Type image/jpeg attendu")
    data = await _read_capped(request, settings.max_photo_bytes)
    if not data.startswith(JPEG_MAGIC):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="le fichier n'est pas un JPEG")
    if hashlib.sha256(data).hexdigest() != sha:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="SHA-256 différent de X-Photo-Sha256 (photo corrompue ?)")

    try:
        clean = await run_in_threadpool(reencode_jpeg, data)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e))

    filename = f"{rid}.jpg"
    await run_in_threadpool(_atomic_write, settings.photos_dir / filename, clean)
    with transaction(conn):
        conn.execute(
            "UPDATE reports SET photo_path = ?, photo_sha256 = ?, photo_received_at = ? WHERE id = ?",
            (f"photos/{filename}", sha, now_ms(), rid),
        )
    response.status_code = status.HTTP_201_CREATED
    return {"id": rid, "photoReceived": True, "sha256": sha, "duplicate": False}
