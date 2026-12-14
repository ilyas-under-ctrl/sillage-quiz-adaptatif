"""Sonde (CPU) : le texte d'une question prédit-il sa difficulté au-delà de ses compétences ?

Cible : logit du taux de réussite empirique de chaque question (interactions des
fichiers d'entraînement), moins la moyenne des questions vues qui partagent ses KC
(le repli « KC seulement » connaît déjà cette moyenne). Régression ridge (alpha choisi
par validation croisée sur les questions vues) depuis le plongement de texte ; score
(R², Spearman) sur les questions mises de côté du tirage `graine`.

Usage : python -m ml.tracage.sonde_texte [--graines 0,1,2]
Sortie : ml/sorties/resultats/sonde_texte.csv
"""

from __future__ import annotations

import argparse
from collections import defaultdict

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.decomposition import PCA
from sklearn.linear_model import RidgeCV
from sklearn.metrics import r2_score
from sklearn.preprocessing import StandardScaler

from . import donnees as D
from .textes import plongements


def cibles(jeu: D.JeuKT, min_n: int = 20) -> tuple[np.ndarray, np.ndarray, list[list[int]]]:
    """(logit du taux de réussite, effectif, KC) par question."""
    n = np.zeros(jeu.n_questions)
    s = np.zeros(jeu.n_questions)
    kc: list[list[int]] = [[] for _ in range(jeu.n_questions)]
    for seq in jeu.entrainement:
        np.add.at(n, seq.q, 1)
        np.add.at(s, seq.q, seq.r)
        for q, c in zip(seq.q, seq.c):
            if not kc[q]:
                kc[q] = [int(x) for x in c if x >= 0]
    taux = (s + 1) / (n + 2)
    y = np.log(taux / (1 - taux))
    y[n < min_n] = np.nan
    return y, n, kc


def residu(y: np.ndarray, kc: list[list[int]], vues: np.ndarray) -> np.ndarray:
    somme, compte = defaultdict(float), defaultdict(int)
    for q in vues:
        if np.isfinite(y[q]):
            for k in kc[q]:
                somme[k] += y[q]
                compte[k] += 1
    moy_globale = np.nanmean(y[vues])
    r = np.full_like(y, np.nan)
    for q in range(len(y)):
        if np.isfinite(y[q]):
            ms = [somme[k] / compte[k] for k in kc[q] if compte[k] > 0]
            r[q] = y[q] - (np.mean(ms) if ms else moy_globale)
    return r


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--graines", default="0,1,2")
    a = ap.parse_args()
    jeu = D.charger_xes3g5m()
    y, n, kc = cibles(jeu)
    toutes = np.unique(np.concatenate([s.q for s in jeu.entrainement + jeu.test]))
    sources = {"e5": plongements("e5", jeu.n_questions), "xes": plongements("xes", jeu.n_questions)}
    lignes = []
    for g in (int(x) for x in a.graines.split(",")):
        val_froid, test_froid = D.separer_questions(toutes, g)
        vues = np.setdiff1d(toutes, np.concatenate([val_froid, test_froid]))
        r = residu(y, kc, vues)
        app = vues[np.isfinite(r[vues])]
        for partie, qs in (("val_froid", val_froid), ("test_froid", test_froid)):
            qs = qs[np.isfinite(r[qs])]
            for nom, X in sources.items():
                for prep in ("brut", "standardise", "pca64"):
                    if prep == "brut":
                        Xa, Xq = X[app], X[qs]
                    elif prep == "standardise":
                        sc = StandardScaler().fit(X[app])
                        Xa, Xq = sc.transform(X[app]), sc.transform(X[qs])
                    else:
                        sc = StandardScaler().fit(X[app])
                        pca = PCA(64, random_state=0).fit(sc.transform(X[app]))
                        Xa, Xq = pca.transform(sc.transform(X[app])), pca.transform(sc.transform(X[qs]))
                    m = RidgeCV(alphas=np.logspace(-3, 4, 15)).fit(Xa, r[app])
                    pred = m.predict(Xq)
                    lignes.append({"graine": g, "partie": partie, "texte": nom, "pretraitement": prep,
                                   "alpha": float(m.alpha_), "n_questions": len(qs),
                                   "r2_residu": round(r2_score(r[qs], pred), 4),
                                   "spearman_residu": round(spearmanr(r[qs], pred).statistic, 4),
                                   "spearman_difficulte": round(spearmanr(y[qs], pred).statistic, 4)})
                    print(lignes[-1], flush=True)
    sortie = D.SORTIES / "resultats" / "sonde_texte.csv"
    pd.DataFrame(lignes).to_csv(sortie, index=False)
    print("écrit", sortie)


if __name__ == "__main__":
    main()
