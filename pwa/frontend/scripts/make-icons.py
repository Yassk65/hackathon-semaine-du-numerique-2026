"""Génère les icônes PWA (192, 512, maskable 512) avec Pillow.

Usage : ..\\backend\\.venv\\Scripts\\python scripts\\make-icons.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "public" / "icons"
GREEN = (11, 110, 79)
YELLOW = (255, 196, 0)
WHITE = (255, 255, 255)


def draw_icon(size: int, maskable: bool) -> Image.Image:
    img = Image.new("RGB", (size, size), GREEN)
    d = ImageDraw.Draw(img)
    # Zone de sécurité maskable : 80 % centraux.
    pad = size * (0.22 if maskable else 0.12)
    # Repère de signalement : épingle stylisée (cercle + pointe)
    cx, top = size / 2, pad
    r = (size - 2 * pad) * 0.32
    cy = top + r
    d.polygon([(cx - r * 0.75, cy + r * 0.55), (cx + r * 0.75, cy + r * 0.55), (cx, size - pad)], fill=YELLOW)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=YELLOW)
    d.ellipse([cx - r * 0.45, cy - r * 0.45, cx + r * 0.45, cy + r * 0.45], fill=WHITE)
    return img


OUT.mkdir(parents=True, exist_ok=True)
draw_icon(192, False).save(OUT / "icon-192.png", optimize=True)
draw_icon(512, False).save(OUT / "icon-512.png", optimize=True)
draw_icon(512, True).save(OUT / "maskable-512.png", optimize=True)
draw_icon(180, False).save(OUT / "apple-touch-icon.png", optimize=True)
print("Icônes générées dans", OUT)
