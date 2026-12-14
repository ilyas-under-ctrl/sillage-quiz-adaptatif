"""Étape 3 du pipeline : découpe les figures des questions dans les pages rendues.

Chaque question qui a un champ "figure" ({"page", "bbox" en fractions}) reçoit
une image data/figures/<id>.png, et son champ figure.fichier est renseigné.
Les questions d'un même groupe qui partagent la même boîte partagent l'image.

Usage : python pipeline/recadrer_figures.py [data/questions]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "data" / "figures"
MARGE = 0.01


def resoudre_page(chemin: str, source: dict) -> Path | None:
    """Image de page d'une figure, même si le chemin donné est celui du fichier source.

    « data/pages/ensa-2024-image-07-att8339.jpg » devient « data/pages/ensa-2024-image-07-att8339/p01.png » ;
    pour un PDF, le numéro de page vient de la source de la question.
    """
    direct = ROOT / chemin
    if direct.is_file():
        return direct
    dossier = ROOT / "data" / "pages" / Path(chemin).stem
    if not dossier.is_dir():
        return None
    numero = source.get("page") if isinstance(source.get("page"), int) else 1
    for n in (numero, 1):
        candidat = dossier / f"p{n:02d}.png"
        if candidat.is_file():
            return candidat
    return None


def main(dossier: Path) -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    total = 0
    for fichier in sorted(dossier.rglob("*.json")):
        data = json.loads(fichier.read_text(encoding="utf-8"))
        modifie = False
        deja: dict[tuple, str] = {}
        for q in data.get("questions", []):
            fig = q.get("figure")
            if not fig or not fig.get("bbox") or not fig.get("page"):
                continue
            page = resoudre_page(fig["page"], q.get("source") or {})
            if page is None:
                print(f"{q['id']} : page introuvable {fig['page']}")
                continue
            chemin = page.relative_to(ROOT).as_posix()
            if fig["page"] != chemin:  # le modèle a donné le fichier source au lieu de l'image de page
                fig["page"] = chemin
                modifie = True
            cle = (fig["page"], tuple(round(v, 3) for v in fig["bbox"]))
            nom = deja.get(cle) or f"{q['id']}.png"
            if cle not in deja:
                with Image.open(page) as img:
                    x0, y0, x1, y1 = fig["bbox"]
                    boite = (max(0, x0 - MARGE) * img.width, max(0, y0 - MARGE) * img.height,
                             min(1, x1 + MARGE) * img.width, min(1, y1 + MARGE) * img.height)
                    img.crop(tuple(round(v) for v in boite)).save(FIGURES / nom)
                deja[cle] = nom
                total += 1
            if fig.get("fichier") != nom:
                fig["fichier"] = nom
                modifie = True
        if modifie:
            fichier.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{total} figure(s) découpée(s) dans {FIGURES.relative_to(ROOT)}")


if __name__ == "__main__":
    main(ROOT / (sys.argv[1] if len(sys.argv) > 1 else "data/questions"))
