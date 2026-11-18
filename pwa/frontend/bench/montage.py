"""Dev : planche contact d'un dossier d'images (pour inspection visuelle).
Usage : python bench/montage.py <dossier> <sortie.jpg> [largeur_vignette]"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

src, out = Path(sys.argv[1]), Path(sys.argv[2])
tw = int(sys.argv[3]) if len(sys.argv) > 3 else 640
files = sorted(p for p in src.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
thumbs = []
for p in files:
    im = Image.open(p).convert("RGB")
    im = im.resize((tw, int(tw * im.height / im.width)))
    ImageDraw.Draw(im).text((8, 8), p.name, fill=(255, 255, 0))
    thumbs.append(im)
cols = 2
rows = (len(thumbs) + cols - 1) // cols
h = max(t.height for t in thumbs)
sheet = Image.new("RGB", (cols * tw, rows * h), (30, 30, 30))
for i, t in enumerate(thumbs):
    sheet.paste(t, ((i % cols) * tw, (i // cols) * h))
sheet.save(out, quality=85)
print(out, sheet.size)
