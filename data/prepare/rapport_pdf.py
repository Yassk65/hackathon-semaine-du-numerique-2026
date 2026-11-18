"""Rapport final Markdown → HTML imprimable → PDF (Edge ou Chrome en mode headless).

    cd backend
    .venv\\Scripts\\python ..\\data\\prepare\\rapport_pdf.py [docs/rapport/RAPPORT_FINAL.md]

Les images (SVG, PNG) sont référencées en chemins relatifs au fichier Markdown.
Sorties : <nom>.html et <nom>.pdf à côté du Markdown.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import markdown

RACINE = Path(__file__).resolve().parents[1].parent
NAVIGATEURS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; line-height: 1.45; color: #1f2937; }
h1 { font-size: 22pt; color: #0f3d2e; margin: 0 0 4mm; }
h2 { font-size: 14.5pt; color: #0f3d2e; border-bottom: 1.5px solid #0f3d2e; padding-bottom: 1mm; margin-top: 8mm;
     break-after: avoid; }
h3 { font-size: 11.5pt; color: #14532d; margin-top: 5mm; break-after: avoid; }
p, li { orphans: 3; widows: 3; }
table { border-collapse: collapse; width: 100%; margin: 3mm 0; font-size: 9pt; break-inside: avoid; }
th, td { border: 1px solid #d1d5db; padding: 1.2mm 2mm; vertical-align: top; }
th { background: #ecfdf5; text-align: left; }
code { font-family: Consolas, monospace; font-size: 8.8pt; background: #f3f4f6; padding: 0 1mm; }
pre { background: #f3f4f6; padding: 2mm; font-size: 8.5pt; white-space: pre-wrap; }
img { max-width: 100%; display: block; margin: 3mm auto; break-inside: avoid; }
figure { margin: 3mm 0; break-inside: avoid; } figcaption { font-size: 8.5pt; color: #6b7280; text-align: center; }
blockquote { border-left: 3px solid #10b981; margin: 3mm 0; padding: 1mm 4mm; background: #f0fdf4; }
.page-break { break-before: page; }
"""


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else RACINE / "docs/rapport/RAPPORT_FINAL.md"
    source = source.resolve()
    texte = source.read_text(encoding="utf-8")
    corps = markdown.markdown(texte, extensions=["tables", "fenced_code", "toc", "sane_lists", "attr_list"])
    html = (f"<!doctype html><html lang='fr'><head><meta charset='utf-8'><title>{source.stem}</title>"
            f"<style>{CSS}</style></head><body>{corps}</body></html>")
    page = source.with_suffix(".html")
    page.write_text(html, encoding="utf-8")
    pdf = source.with_suffix(".pdf")
    nav = next((n for n in NAVIGATEURS if Path(n).exists()), shutil.which("msedge") or shutil.which("chrome"))
    if not nav:
        raise SystemExit("Edge ou Chrome introuvable : ouvrir le .html et l'imprimer en PDF.")
    subprocess.run([nav, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf}",
                    page.as_uri()], check=True, timeout=180, capture_output=True)
    print(f"{page}\n{pdf} ({pdf.stat().st_size // 1024} Ko)")


if __name__ == "__main__":
    main()
