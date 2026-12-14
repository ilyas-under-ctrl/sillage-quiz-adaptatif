"""Précision, rappel, F1, kappa de Cohen ; intervalles bootstrap par QUESTION ; compromis
précision/rappel. Sans dépendance lourde (numpy seulement)."""

from __future__ import annotations

import numpy as np


def metriques(y, p) -> dict:
    """y : étalon (bool), p : prédiction (bool). Mêmes définitions que le pipeline (evaluer_juge)."""
    y = np.asarray(y, bool)
    p = np.asarray(p, bool)
    vp = int(np.sum(y & p))
    fp = int(np.sum(~y & p))
    fn = int(np.sum(y & ~p))
    vn = int(np.sum(~y & ~p))
    n = len(y)
    precision = vp / (vp + fp) if vp + fp else 0.0
    rappel = vp / (vp + fn) if vp + fn else 0.0
    f1 = 2 * precision * rappel / (precision + rappel) if precision + rappel else 0.0
    return {"n": n, "vp": vp, "fp": fp, "fn": fn, "vn": vn, "precision": precision, "rappel": rappel,
            "f1": f1, "kappa": kappa(y, p), "taux_predit": (vp + fp) / n if n else 0.0}


def kappa(a, b) -> float:
    a = np.asarray(a, bool)
    b = np.asarray(b, bool)
    n = len(a)
    if not n:
        return 0.0
    accord = float(np.mean(a == b))
    pa, pb = float(np.mean(a)), float(np.mean(b))
    hasard = pa * pb + (1 - pa) * (1 - pb)
    return (accord - hasard) / (1 - hasard) if hasard < 1 else 0.0


def tirages_questions(questions: list[str], n: int = 2000, graine: int = 0) -> list[np.ndarray]:
    """Indices d'exemples de n rééchantillonnages des QUESTIONS (avec remise) : les retours d'une
    même question sont corrélés, on les tire donc ensemble."""
    rng = np.random.default_rng(graine)
    cles = sorted(set(questions))
    par_cle = {c: np.flatnonzero(np.asarray(questions) == c) for c in cles}
    tirages = []
    for _ in range(n):
        choix = rng.integers(0, len(cles), len(cles))
        tirages.append(np.concatenate([par_cle[cles[i]] for i in choix]))
    return tirages


def intervalles(y, p, tirages: list[np.ndarray], noms=("precision", "rappel", "f1", "kappa")) -> dict:
    """Valeur ponctuelle et IC 95 % (percentiles) de chaque métrique."""
    y = np.asarray(y, bool)
    p = np.asarray(p, bool)
    point = metriques(y, p)
    valeurs = {k: [] for k in noms}
    for idx in tirages:
        m = metriques(y[idx], p[idx])
        for k in noms:
            valeurs[k].append(m[k])
    return {k: {"valeur": point[k], "bas": float(np.percentile(v, 2.5)), "haut": float(np.percentile(v, 97.5))}
            for k, v in valeurs.items()} | {"confusion": {c: point[c] for c in ("vp", "fp", "fn", "vn")}, "n": point["n"]}


def ecart_apparie(y, p_a, p_b, tirages: list[np.ndarray], cle: str = "f1") -> dict:
    """Différence appariée métrique(a) − métrique(b) sur les mêmes tirages, IC 95 %, et part des
    tirages où a fait mieux."""
    y, p_a, p_b = (np.asarray(v, bool) for v in (y, p_a, p_b))
    d = np.array([metriques(y[i], p_a[i])[cle] - metriques(y[i], p_b[i])[cle] for i in tirages])
    return {"ecart": metriques(y, p_a)[cle] - metriques(y, p_b)[cle], "bas": float(np.percentile(d, 2.5)),
            "haut": float(np.percentile(d, 97.5)), "part_a_mieux": float(np.mean(d > 0))}


def seuil_f1(y, scores) -> float:
    """Seuil qui maximise F1 (à égalité, le plus haut) ; balaye les scores observés."""
    y = np.asarray(y, bool)
    s = np.asarray(scores, float)
    meilleur, seuil = -1.0, 0.5
    for t in np.unique(s):
        f = metriques(y, s >= t)["f1"]
        if f > meilleur + 1e-12 or (abs(f - meilleur) <= 1e-12 and t > seuil):
            meilleur, seuil = f, float(t)
    return seuil


def compromis(y, scores, cible: float = 0.8) -> dict:
    """Meilleur rappel atteignable à précision ≥ cible, et meilleure précision à rappel ≥ cible
    (descriptif : les seuils sont lus sur les données évaluées)."""
    y = np.asarray(y, bool)
    s = np.asarray(scores, float)
    points = []
    for t in np.unique(s):
        m = metriques(y, s >= t)
        points.append((float(t), m["precision"], m["rappel"]))
    a_precision = [pt for pt in points if pt[1] >= cible and pt[2] > 0]
    a_rappel = [pt for pt in points if pt[2] >= cible]
    r = max(a_precision, key=lambda pt: (pt[2], pt[1])) if a_precision else None
    q = max(a_rappel, key=lambda pt: (pt[1], pt[2])) if a_rappel else None
    return {"cible": cible,
            "rappel_max_a_precision_cible": None if r is None else {"seuil": r[0], "precision": r[1], "rappel": r[2]},
            "precision_max_a_rappel_cible": None if q is None else {"seuil": q[0], "precision": q[1], "rappel": q[2]}}


def auc_pr(y, scores) -> float:
    """Précision moyenne (aire sous la courbe précision-rappel, définition « average precision »)."""
    y = np.asarray(y, bool)
    s = np.asarray(scores, float)
    ordre = np.argsort(-s, kind="stable")
    y = y[ordre]
    if not y.any():
        return 0.0
    vp = np.cumsum(y)
    precision = vp / np.arange(1, len(y) + 1)
    return float(np.sum(precision[y]) / y.sum())
