"""Convertit scene.jpg en vidéo Y4M (1 image) pour la caméra simulée de Chrome
(--use-file-for-fake-video-capture). Usage : python e2e/fixtures/make_y4m.py <sortie.y4m>"""

import sys
from pathlib import Path

from PIL import Image

src = Path(__file__).resolve().parent / "scene.jpg"
out = Path(sys.argv[1])
im = Image.open(src).convert("RGB").resize((1280, 960))
y, cb, cr = im.convert("YCbCr").split()
cb = cb.resize((640, 480))
cr = cr.resize((640, 480))
with out.open("wb") as f:
    f.write(b"YUV4MPEG2 W1280 H960 F30:1 Ip A1:1 C420jpeg\n")
    f.write(b"FRAME\n")
    f.write(y.tobytes())
    f.write(cb.tobytes())
    f.write(cr.tobytes())
print(out, out.stat().st_size)
