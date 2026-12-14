"""Pire cas : que vaut l'adaptation si la difficulté annotée ne porte presque aucune information ?

Le moteur ne voit que des difficultés annotées b + sigma·z. À sigma = 0,5 (réglage de l'étude
principale) l'annotation est bonne ; à sigma = 3 elle est très mauvaise ; à sigma = 10 elle est
pratiquement sans rapport avec la vraie difficulté. On compare la politique d'entraînement et le
CAT de mesure au tirage aléatoire (la baseline du cahier des charges), sous les quatre modèles
d'apprentissage, avec les mêmes élèves, banques et graines que run_apprentissage.

    python -m simulation.difficulte_inutile            (depuis services/ia, ≈ quelques minutes)

Sortie : results/difficulte_inutile.csv. Simulation uniquement.
"""

from __future__ import annotations

import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from simulation.apprentissage import make_policies
from simulation.run_apprentissage import LEARNING_MODELS, _protocol_chunk, banks, hake_point

SIGMAS = (0.5, 3.0, 10.0)
N_QUESTIONS = 40
ELEVES = 300
GRAINE = 2026
N_BANQUES = 20


def cellule(tache: tuple) -> tuple:
    modele, politique, sigma = tache
    liste = banks(GRAINE, N_BANQUES)
    points, out = _protocol_chunk(modele, politique, sigma, 0.7, N_QUESTIONS, 0, ELEVES, GRAINE, liste)
    k = points.index(N_QUESTIONS)
    return tache, out["pre_exp"], out["post_exp"][:, k]


def main() -> None:
    noms = list(make_policies(0.7))
    aleatoire = next(n for n in noms if n.startswith("alea"))
    entrainement = next(n for n in noms if n.startswith("entra"))
    cat = next(n for n in noms if "cat" in n.lower() or "adapt" in n.lower())
    politiques = (aleatoire, entrainement, cat)
    taches = [(m, p, s) for m in LEARNING_MODELS for p in politiques for s in SIGMAS]
    with ProcessPoolExecutor(max_workers=3) as pool:
        resultats = dict((t, (pre, post)) for t, pre, post in pool.map(cellule, taches))
    lignes = []
    rng = np.random.default_rng(0)
    tirages = rng.integers(0, ELEVES, size=(2000, ELEVES))
    for m in LEARNING_MODELS:
        for s in SIGMAS:
            pre_a, post_a = resultats[(m, aleatoire, s)]
            base = hake_point(pre_a, post_a)
            for p in politiques:
                pre, post = resultats[(m, p, s)]
                gain = hake_point(pre, post)
                ecarts = [hake_point(pre[t], post[t]) - hake_point(pre_a[t], post_a[t]) for t in tirages]
                lignes.append({"modele": m, "sigma": s, "politique": p, "hake_attendu": round(gain, 4),
                               "ecart_vs_aleatoire": round(gain - base, 4),
                               "ic_bas": round(float(np.percentile(ecarts, 2.5)), 4),
                               "ic_haut": round(float(np.percentile(ecarts, 97.5)), 4)})
    sortie = Path(__file__).resolve().parents[1] / "results" / "difficulte_inutile.csv"
    with sortie.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]))
        w.writeheader()
        w.writerows(lignes)
    for l in lignes:
        if l["politique"] != aleatoire:
            print(f"{l['modele']:16s} sigma {l['sigma']:>4}  {l['politique']:14s} gain {l['hake_attendu']:.3f}  "
                  f"écart vs aléatoire {l['ecart_vs_aleatoire']:+.3f} [{l['ic_bas']:+.3f} ; {l['ic_haut']:+.3f}]")
    print("→", sortie)


if __name__ == "__main__":
    main()
