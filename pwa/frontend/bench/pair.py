"""Dev : met côte à côte, pour chaque image donnée, l'original et les sorties de plusieurs réglages.
Usage : python bench/pair.py <sortie.jpg> <config1,config2> <image1> [image2...]"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

B = Path(__file__).resolve().parent
out, configs, names = Path(sys.argv[1]), sys.argv[2].split(","), sys.argv[3:]
cols = ["images"] + [f"out/{c}" for c in configs]
tw = 420
rows = []
for n in names:
    row = []
    for col in cols:
        im = Image.open(B / col / n).convert("RGB")
        im = im.resize((tw, int(tw * im.height / im.width)))
        ImageDraw.Draw(im).text((6, 6), f"{col.replace('out/', '')} {n}", fill=(255, 255, 0))
        row.append(im)
    rows.append(row)
H = [max(i.height for i in r) for r in rows]
sheet = Image.new("RGB", (tw * len(cols), sum(H)), (20, 20, 20))
y = 0
for r, h in zip(rows, H):
    for i, im in enumerate(r):
        sheet.paste(im, (i * tw, y))
    y += h
sheet.save(out, quality=88)
print(out, sheet.size)
