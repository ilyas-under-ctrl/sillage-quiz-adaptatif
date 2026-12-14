"""Inférence : texte d'une question -> les 3 chapitres les plus probables, avec leur probabilité.

Lit le point de contrôle écrit par ml.chapitres.reentrainer (ml/sorties/modeles/chapitres/
<modèle>.joblib : le modèle scikit-learn et, si besoin, son vectoriseur). Les modèles sur
plongements e5 encodent le texte sur CPU, avec la recette exacte de pipeline/plongements.py.
La matière, toujours connue dans l'application, restreint la réponse à ses chapitres.

    python -m ml.chapitres.predire --cle ensa-2015-maths-q06
    python -m ml.chapitres.predire --matiere physique --texte "Un condensateur de capacité C = 2 µF se charge à travers R…"

Branchement prévu dans pipeline/plongements.py (non modifié ici) : voir docs/classifieur_chapitres.md.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

from ml.chapitres import donnees as D
from ml.chapitres import metriques as M
from ml.chapitres import modeles as K

POINT_DE_CONTROLE = D.MODELES / "lr_e5.joblib"


@lru_cache(maxsize=2)
def charger(chemin: str = str(POINT_DE_CONTROLE)) -> dict:
    chemin = Path(chemin)
    if not chemin.exists():
        raise SystemExit(f"{chemin} absent : lancer « python -m ml.chapitres.reentrainer » (avec ou sans "
                         f"corrections) pour l'écrire.")
    import joblib
    return joblib.load(chemin)


def probabilites(textes: list[str], matieres: list[str], point: dict) -> np.ndarray:
    """(n, 37), restreintes à la matière de chaque question et renormalisées."""
    requis = K.CATALOGUE[point["nom"]][4]
    # même texte que pipeline/plongements.py (dollars retirés) pour retomber sur ses vecteurs
    e5 = D.encoder_cpu([re.sub(r"\s+", " ", t.replace("$", " ")).strip() for t in textes],
                       cache=False) if "e5" in requis else None
    P = point["modele"].predict_proba(K.entrees(textes, matieres, e5=e5))
    col = np.array([D.matiere_du_chapitre(c) for c in point["codes"]])
    return M.masquer(P, np.asarray(matieres)[:, None] == col[None, :])


def predire(texte: str, matiere: str, k: int = 3, point: dict | None = None) -> list[dict]:
    """Les k chapitres les plus probables d'une question de la matière donnée."""
    point = point or charger()
    P = probabilites([texte], [matiere], point)[0]
    noms = D.noms_chapitres()
    return [{"chapitre": point["codes"][j], "nom": noms[point["codes"][j]], "probabilite": round(float(P[j]), 3)}
            for j in np.argsort(-P)[:k]]


def predire_question(q: dict, k: int = 3, point: dict | None = None) -> list[dict]:
    point = point or charger()
    return predire(D.texte(q, point["variante"]), q["matiere"], k, point)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--cle")
    ap.add_argument("--texte")
    ap.add_argument("--matiere", choices=list(D.PREFIXE_MATIERE))
    ap.add_argument("--point", default=str(POINT_DE_CONTROLE))
    args = ap.parse_args()
    point = charger(args.point)
    if args.cle:
        q = next((q for q in D.charger_questions() if q["id"] == args.cle), None)
        if q is None:
            raise SystemExit(f"question {args.cle} inconnue")
        sortie = {"cle": q["id"], "annote": q["chapitre"], "top3": predire_question(q, 3, point)}
    elif args.texte and args.matiere:
        sortie = {"top3": predire(args.texte, args.matiere, 3, point)}
    else:
        raise SystemExit("donner --cle, ou --texte et --matiere")
    print(json.dumps(sortie, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
