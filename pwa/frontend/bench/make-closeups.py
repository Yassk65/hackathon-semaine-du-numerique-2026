"""Dev : crée des cas « gros plan » à partir des photos du banc (comme un agent qui photographie de près).
Usage : python bench/make-closeups.py"""

from pathlib import Path

from PIL import Image

D = Path(__file__).resolve().parent / "images"
CASES = {
    # nom : (source, x0, y0, x1, y1) en fractions
    "gp-plaque-moto.jpg": ("motos.jpg", 0.30, 0.55, 0.75, 1.00),
    "gp-plaque-moto2.jpg": ("circulation.jpg", 0.55, 0.45, 0.85, 0.85),
    "gp-voiture.jpg": ("cortege.jpg", 0.45, 0.12, 0.98, 0.65),
    "gp-visages.jpg": ("circulation.jpg", 0.30, 0.0, 0.95, 0.45),
    "gp-passants.jpg": ("boutiquier.jpg", 0.0, 0.45, 0.45, 1.00),
    "gp-mere-enfant.jpg": ("motos.jpg", 0.40, 0.15, 0.80, 0.65),
    # Véhicule seul, sans personne visible : la plaque n'est protégée que par la détection du véhicule
    "seul-moto-arriere.jpg": ("motos.jpg", 0.36, 0.72, 0.66, 1.00),
    "seul-moto-arriere2.jpg": ("circulation.jpg", 0.58, 0.55, 0.80, 0.86),
    "seul-voiture-avant.jpg": ("cortege.jpg", 0.62, 0.28, 0.97, 0.62),
    "seul-motos-garees.jpg": ("femme.jpg", 0.0, 0.55, 0.45, 0.95),
    "seul-voitures-file.jpg": ("cortege.jpg", 0.0, 0.25, 0.45, 0.55),
}
for name, (src, x0, y0, x1, y1) in CASES.items():
    im = Image.open(D / src).convert("RGB")
    w, h = im.size
    c = im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h)))
    # Agrandi comme une vraie photo de téléphone prise de près
    s = 1600 / max(c.size)
    c = c.resize((int(c.width * s), int(c.height * s)), Image.Resampling.LANCZOS)
    c.save(D / name, quality=90)
    print(name, c.size)
