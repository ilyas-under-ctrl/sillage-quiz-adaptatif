"""Métriques de prédiction binaire : AUC, exactitude, perte logistique, ECE."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import roc_auc_score


def auc(y: np.ndarray, p: np.ndarray) -> float:
    y = np.asarray(y)
    if y.min() == y.max():
        return float("nan")
    return float(roc_auc_score(y, p))


def exactitude(y: np.ndarray, p: np.ndarray, seuil: float = 0.5) -> float:
    return float(np.mean((np.asarray(p) >= seuil) == (np.asarray(y) == 1)))


def perte_log(y: np.ndarray, p: np.ndarray, eps: float = 1e-7) -> float:
    p = np.clip(np.asarray(p, dtype=np.float64), eps, 1 - eps)
    y = np.asarray(y, dtype=np.float64)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def ece(y: np.ndarray, p: np.ndarray, n_classes: int = 15) -> float:
    """Erreur de calibration attendue : bacs de largeur égale sur [0, 1], pondérés par effectif."""
    y = np.asarray(y, dtype=np.float64)
    p = np.asarray(p, dtype=np.float64)
    bacs = np.minimum((p * n_classes).astype(int), n_classes - 1)
    total = 0.0
    for b in range(n_classes):
        m = bacs == b
        if m.any():
            total += m.sum() * abs(y[m].mean() - p[m].mean())
    return float(total / len(y))


def toutes(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    return {"auc": auc(y, p), "exactitude": exactitude(y, p), "perte_log": perte_log(y, p), "ece": ece(y, p),
            "n": int(len(y))}
