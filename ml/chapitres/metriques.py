"""Métriques du classifieur de chapitre, sur des matrices de probabilités (n, 37).

« 37 classes » : argmax sur tous les chapitres. « Dans la matière » : la matière de la question est
connue dans l'application (mathématiques, physique ou chimie), on ne garde que ses chapitres et on
renormalise. Toutes les autres métriques (macro-F1, top-3, ECE, confusions) sont « dans la matière ».
"""

from __future__ import annotations

from collections import Counter

import numpy as np


def masquer(P: np.ndarray, masque: np.ndarray) -> np.ndarray:
    """Probabilités restreintes aux colonnes autorisées, renormalisées. Une ligne sans masse dans
    la matière (cas dégénéré) devient uniforme sur la matière."""
    Q = np.where(masque, P, 0.0)
    s = Q.sum(1, keepdims=True)
    uniforme = masque / np.maximum(masque.sum(1, keepdims=True), 1)
    return np.where(s > 0, Q / np.where(s > 0, s, 1), uniforme)


def exactitude(y: np.ndarray, P: np.ndarray) -> float:
    return float(np.mean(P.argmax(1) == y)) if len(y) else float("nan")


def top_k(y: np.ndarray, P: np.ndarray, k: int = 3) -> float:
    if not len(y):
        return float("nan")
    top = np.argsort(-P, axis=1, kind="stable")[:, :k]
    return float(np.mean((top == y[:, None]).any(1)))


def macro_f1(y: np.ndarray, pred: np.ndarray) -> float:
    """Moyenne des F1 sur les chapitres PRÉSENTS dans y (un chapitre sans question n'a pas de F1)."""
    f = []
    for c in np.unique(y):
        vp = np.sum((pred == c) & (y == c))
        d = np.sum(pred == c) + np.sum(y == c)
        f.append(2 * vp / d if d else 0.0)
    return float(np.mean(f)) if f else float("nan")


def f1_par_classe(y: np.ndarray, pred: np.ndarray, codes: list[str]) -> dict[str, float]:
    sortie = {}
    for c in np.unique(y):
        vp = np.sum((pred == c) & (y == c))
        d = np.sum(pred == c) + np.sum(y == c)
        sortie[codes[c]] = float(2 * vp / d) if d else 0.0
    return sortie


def ece(y: np.ndarray, P: np.ndarray, n_bacs: int = 10) -> tuple[float, list[dict]]:
    """Erreur de calibration attendue de la confiance (probabilité du chapitre prédit) : moyenne,
    pondérée par l'effectif, de |exactitude - confiance moyenne| sur 10 bacs de largeur égale."""
    conf = P.max(1)
    juste = P.argmax(1) == y
    bords = np.linspace(0, 1, n_bacs + 1)
    total, bacs = 0.0, []
    for i in range(n_bacs):
        dans = (conf > bords[i]) & (conf <= bords[i + 1]) if i else (conf >= 0) & (conf <= bords[1])
        if dans.any():
            e = abs(juste[dans].mean() - conf[dans].mean())
            total += dans.mean() * e
            bacs.append({"bac": f"{bords[i]:.1f}-{bords[i + 1]:.1f}", "n": int(dans.sum()),
                         "confiance": round(float(conf[dans].mean()), 3), "exactitude": round(float(juste[dans].mean()), 3)})
    return float(total), bacs


def temperer(P: np.ndarray, T: float) -> np.ndarray:
    """Mise à l'échelle par température : p^(1/T), renormalisée (T > 1 adoucit la confiance)."""
    L = np.log(np.maximum(P, 1e-12)) / T
    L -= L.max(1, keepdims=True)
    Q = np.exp(L) * (P > 0)
    return Q / np.maximum(Q.sum(1, keepdims=True), 1e-12)


def ajuster_temperature(y: np.ndarray, P: np.ndarray) -> float:
    """Température qui minimise la log-perte (grille log-uniforme de 0,25 à 8)."""
    grille = np.exp(np.linspace(np.log(0.25), np.log(8), 61))
    pertes = [-np.mean(np.log(np.maximum(temperer(P, T)[np.arange(len(y)), y], 1e-12))) for T in grille]
    return float(grille[int(np.argmin(pertes))])


def temperature_croisee(y: np.ndarray, P: np.ndarray, plis: np.ndarray) -> tuple[np.ndarray, list[float]]:
    """Calibration sans fuite : la température d'un pli est ajustée sur les probabilités hors pli
    des AUTRES plis, puis appliquée à ce pli."""
    Q = np.zeros_like(P)
    Ts = []
    for p in np.unique(plis):
        T = ajuster_temperature(y[plis != p], P[plis != p])
        Q[plis == p] = temperer(P[plis == p], T)
        Ts.append(T)
    return Q, Ts


def confusions(y: np.ndarray, pred: np.ndarray, codes: list[str], n: int = 10) -> list[dict]:
    """Les n paires de chapitres les plus confondues (dans les deux sens réunis)."""
    paires = Counter()
    sens = Counter()
    for a, b in zip(y, pred):
        if a != b:
            paires[tuple(sorted((codes[a], codes[b])))] += 1
            sens[(codes[a], codes[b])] += 1
    return [{"a": a, "b": b, "erreurs": k, "a_predit_b": sens[(a, b)], "b_predit_a": sens[(b, a)]}
            for (a, b), k in paires.most_common(n)]


def mcnemar(juste_a: np.ndarray, juste_b: np.ndarray) -> dict:
    """Test de McNemar exact (binomial bilatéral) sur des prédictions appariées."""
    from scipy.stats import binomtest

    a_seul = int(np.sum(juste_a & ~juste_b))
    b_seul = int(np.sum(~juste_a & juste_b))
    p = binomtest(a_seul, a_seul + b_seul, 0.5).pvalue if a_seul + b_seul else 1.0
    return {"a_seul_juste": a_seul, "b_seul_juste": b_seul, "p_valeur": float(p)}


def resume(y: np.ndarray, P: np.ndarray, masque: np.ndarray, matieres: np.ndarray, plis: np.ndarray,
           sans_37: bool = False) -> dict:
    """Toutes les métriques d'un modèle à partir de ses probabilités hors pli (une ligne du tableau)."""
    Pm = masquer(P, masque)
    pred = Pm.argmax(1)
    par_pli_acc, par_pli_f1, par_pli_37 = [], [], []
    for p in np.unique(plis):
        i = plis == p
        par_pli_acc.append(exactitude(y[i], Pm[i]))
        par_pli_f1.append(macro_f1(y[i], pred[i]))
        par_pli_37.append(exactitude(y[i], P[i]))
    e, _ = ece(y, Pm)
    e_t = ece(y, temperature_croisee(y, Pm, plis)[0])[0]
    ligne = {
        "exactitude_37": float("nan") if sans_37 else exactitude(y, P),
        "exactitude_37_ecart": float("nan") if sans_37 else float(np.std(par_pli_37)),
        "exactitude": exactitude(y, Pm), "exactitude_moy": float(np.mean(par_pli_acc)),
        "exactitude_ecart": float(np.std(par_pli_acc)),
        "macro_f1": macro_f1(y, pred), "macro_f1_moy": float(np.mean(par_pli_f1)),
        "macro_f1_ecart": float(np.std(par_pli_f1)),
        "top3": top_k(y, Pm, 3), "ece": e, "ece_temperature": e_t,
    }
    for m in ("mathematiques", "physique", "chimie"):
        i = matieres == m
        ligne[f"exactitude_{m}"] = exactitude(y[i], Pm[i])
    return ligne
