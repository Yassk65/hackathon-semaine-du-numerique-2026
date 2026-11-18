"""Affiche, en JSON, ce que le serveur a stocké pour un rapport (vérification de démo).

Usage : python scripts/inspect_report.py <report_id>
        python scripts/inspect_report.py --last      (dernier rapport reçu)

Inclut le nombre de lignes portant cet id (doit être 1) et l'analyse de la photo stockée :
présence de métadonnées EXIF/XMP/ICC (doit être absente).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.config import load_settings  # noqa: E402
from app.db import connect  # noqa: E402


def jpeg_metadata_segments(data: bytes) -> list[str]:
    """Liste les segments APPn d'un JPEG (APP1 = EXIF/XMP, APP2 = ICC...)."""
    found: list[str] = []
    i = 2
    while i + 4 <= len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        if marker == 0xDA:  # début des données image
            break
        length = int.from_bytes(data[i + 2 : i + 4], "big")
        if 0xE0 <= marker <= 0xEF:
            payload = data[i + 4 : i + 4 + 12]
            tag = "EXIF" if payload.startswith(b"Exif") else "XMP" if b"http://ns.adobe" in data[i + 4 : i + 40] else ""
            found.append(f"APP{marker - 0xE0}{'(' + tag + ')' if tag else ''}")
        i += 2 + length
    return found


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    settings = load_settings()
    conn = connect(settings.db_path)
    try:
        if sys.argv[1] == "--last":
            row = conn.execute("SELECT * FROM reports ORDER BY received_at DESC LIMIT 1").fetchone()
        else:
            row = conn.execute("SELECT * FROM reports WHERE id = ?", (sys.argv[1].lower(),)).fetchone()
        if row is None:
            print(json.dumps({"found": False}))
            return
        out = dict(row)
        out["flags"] = json.loads(out["flags"])
        out["rows_with_this_id"] = conn.execute("SELECT COUNT(*) FROM reports WHERE id = ?", (row["id"],)).fetchone()[0]
        out["agent_username"] = conn.execute("SELECT username FROM agents WHERE id = ?", (row["agent_id"],)).fetchone()[0]
        if row["photo_path"]:
            p = settings.photos_dir / Path(row["photo_path"]).name
            data = p.read_bytes()
            from PIL import Image

            with Image.open(p) as im:
                out["photo"] = {
                    "file": str(p),
                    "bytes": len(data),
                    "size": im.size,
                    "format": im.format,
                    "exif_tags": len(im.getexif()),
                    "info_keys": sorted(k for k in im.info if k not in ("jfif", "jfif_version", "jfif_unit", "jfif_density", "dpi")),
                    "app_segments": jpeg_metadata_segments(data),
                }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
