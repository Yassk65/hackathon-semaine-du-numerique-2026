"""Construit e2e/fixtures/scene.jpg : rue de Ouagadougou (motos, personnes) + un visage en médaillon,
avec des métadonnées EXIF (appareil, date, GPS) pour vérifier qu'elles disparaissent.

Exécuté une fois en développement (téléchargement à la construction du jeu de test, jamais au runtime) :
  ..\\backend\\.venv\\Scripts\\python e2e\\fixtures\\make_fixture.py
Sources : voir e2e/fixtures/README.md.
"""

import io
import urllib.request
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
STREET = "https://thumb.wikimedia.org/wikipedia/commons/thumb/8/8a/Ouagadougou-bf_%281%29.JPG/1280px-Ouagadougou-bf_%281%29.JPG"
FACE = "https://storage.googleapis.com/mediapipe-assets/portrait.jpg"


def fetch(url: str) -> Image.Image:
    req = urllib.request.Request(url, headers={"User-Agent": "laabal-hackathon-fixture/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return Image.open(io.BytesIO(r.read())).convert("RGB")


street = fetch(STREET).resize((1600, 1200), Image.Resampling.LANCZOS)
face = fetch(FACE)
face = face.resize((520, int(520 * face.height / face.width)), Image.Resampling.LANCZOS).crop((0, 0, 520, 560))
street.paste(face, (40, 40))

exif = Image.Exif()
exif[0x010F] = "AppareilTest"  # Make
exif[0x0110] = "ModeleTest-GPS"  # Model
exif[0x0132] = "2026:11:17 09:30:00"  # DateTime
exif[0x0112] = 1  # Orientation
exif[0x8825] = {1: "N", 2: (12.0, 22.0, 17.0), 3: "W", 4: (1.0, 31.0, 11.0)}  # GPSInfo
out = HERE / "scene.jpg"
street.save(out, "JPEG", quality=88, exif=exif)
print(f"{out} ({out.stat().st_size // 1024} Ko)")
