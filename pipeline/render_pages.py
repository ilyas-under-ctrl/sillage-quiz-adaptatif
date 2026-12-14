"""Étape 1 du pipeline : rend chaque page des annales en image PNG.

Usage, depuis la racine du dépôt :
    python pipeline/render_pages.py            # toutes les annales de data/raw
    python pipeline/render_pages.py --force    # régénère les images existantes

Chaque fichier source (PDF ou JPG) de data/raw/<concours>/ donne un dossier
data/pages/<nom du fichier>/ contenant p01.png, p02.png, ... Les images servent
à la transcription (humaine, par un modèle de vision ou par un agent) et au
recadrage des figures. Elles ne sont pas versionnées (droits non vérifiés).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PAGES = ROOT / "data" / "pages"
LARGEUR_MAX = 1600  # pixels : assez pour lire les indices et exposants


def rendre_pdf(source: Path, dossier: Path) -> int:
    """Rend chaque page du PDF à environ 1600 px de large."""
    doc = fitz.open(source)
    for numero, page in enumerate(doc, start=1):
        zoom = LARGEUR_MAX / max(page.rect.width, 1)
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        pix.save(dossier / f"p{numero:02d}.png")
    return doc.page_count


def rendre_image(source: Path, dossier: Path) -> int:
    """Normalise une photo de sujet (JPG) en PNG de largeur bornée."""
    with Image.open(source) as img:
        img = img.convert("RGB")
        if img.width > LARGEUR_MAX:
            img = img.resize((LARGEUR_MAX, round(img.height * LARGEUR_MAX / img.width)))
        img.save(dossier / "p01.png")
    return 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="régénère les images existantes")
    args = parser.parse_args()

    total_pages = 0
    sources = sorted(p for p in RAW.rglob("*") if p.suffix.lower() in {".pdf", ".jpg", ".jpeg", ".png"})
    for source in sources:
        dossier = PAGES / source.stem
        if dossier.exists() and any(dossier.iterdir()) and not args.force:
            total_pages += len(list(dossier.glob("p*.png")))
            continue
        dossier.mkdir(parents=True, exist_ok=True)
        rendu = rendre_pdf if source.suffix.lower() == ".pdf" else rendre_image
        total_pages += rendu(source, dossier)
    print(f"{len(sources)} fichiers, {total_pages} pages dans {PAGES.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
