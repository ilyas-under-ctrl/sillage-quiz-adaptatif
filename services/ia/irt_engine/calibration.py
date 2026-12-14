"""Calibration hors ligne des difficultés (Rasch à c fixé) par EM marginal.

Le paramètre b reçoit un a priori normal centré sur la difficulté annotée par
les experts. Sans réponse, la calibration rend donc la valeur experte avec une
confiance nulle. Avec des réponses, les données prennent le dessus.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from .model import FloatArray, probability

_NODES = np.linspace(-4.0, 4.0, 41)
_NODE_WEIGHTS = np.exp(-0.5 * _NODES**2)
_NODE_WEIGHTS /= _NODE_WEIGHTS.sum()


@dataclass(frozen=True)
class CalibrationResult:
    """Résultat de la calibration, par question.

    Attributes:
        b: difficultés calibrées.
        se: erreur standard a posteriori de chaque difficulté.
        confidence: part de l'incertitude a priori levée par les données, dans [0, 1].
        n_iter: nombre d'itérations EM effectuées.
    """

    b: FloatArray
    se: FloatArray
    confidence: FloatArray
    n_iter: int


def calibrate_rasch(
    responses: ArrayLike,
    c: ArrayLike,
    b_prior_mean: ArrayLike = 0.0,
    b_prior_sd: float = 1.0,
    a: float = 1.0,
    max_iter: int = 200,
    tol: float = 1e-3,
) -> CalibrationResult:
    """Calibre les difficultés à partir d'une matrice de réponses creuse.

    Args:
        responses: matrice candidats x questions, valant 1, 0 ou NaN si la
            question n'a pas été posée ou n'a pas reçu de réponse.
        c: paramètre de hasard de chaque question, fixé.
        b_prior_mean: difficulté a priori, typiquement l'annotation experte.
        b_prior_sd: écart-type de l'a priori, soit le doute sur l'annotation.
        a: discrimination commune.
        max_iter: nombre maximal d'itérations EM.
        tol: arrêt lorsque la plus grande variation de b passe sous ce seuil.

    Returns:
        Les difficultés, leurs erreurs standards et le score de confiance.
    """
    x = np.asarray(responses, dtype=float)
    n_items = x.shape[1]
    c_arr = np.broadcast_to(np.asarray(c, float), n_items).copy()
    mu = np.broadcast_to(np.asarray(b_prior_mean, float), n_items).copy()
    prior_precision = 1.0 / b_prior_sd**2

    observed = ~np.isnan(x)
    correct = np.nan_to_num(x, nan=0.0)
    b = mu.copy()
    information = np.full(n_items, prior_precision)

    n_iter = 0
    for n_iter in range(1, max_iter + 1):
        # Étape E : effectifs attendus à chaque point de quadrature.
        p = probability(_NODES[None, :, None], a, b[None, None, :], c_arr[None, None, :])
        log_like = (correct[:, None, :] * np.log(p) + ((observed & (x == 0))[:, None, :]) * np.log1p(-p)).sum(axis=2)
        posterior = np.exp(log_like - log_like.max(axis=1, keepdims=True)) * _NODE_WEIGHTS
        posterior /= posterior.sum(axis=1, keepdims=True)
        expected_n = posterior.T @ observed.astype(float)
        expected_r = posterior.T @ correct

        # Étape M : quelques pas de Fisher scoring, question par question.
        previous = b.copy()
        for _ in range(5):
            b, information = _fisher_step(b, a, c_arr, expected_n, expected_r, mu, prior_precision)

        if np.max(np.abs(b - previous)) < tol:
            break

    se = 1.0 / np.sqrt(information)
    confidence = np.clip(1.0 - prior_precision / information, 0.0, 1.0)
    return CalibrationResult(b=b, se=se, confidence=confidence, n_iter=n_iter)


def _fisher_step(
    b: FloatArray,
    a: float,
    c: FloatArray,
    expected_n: FloatArray,
    expected_r: FloatArray,
    mu: FloatArray,
    prior_precision: float,
) -> tuple[FloatArray, FloatArray]:
    """Effectue un pas de Fisher scoring et retourne (b, information)."""
    logistic = 1.0 / (1.0 + np.exp(-a * (_NODES[:, None] - b[None, :])))
    p = np.clip(c + (1.0 - c) * logistic, 1e-9, 1.0 - 1e-9)
    dp_db = -(1.0 - c) * a * logistic * (1.0 - logistic)
    pq = p * (1.0 - p)

    score = np.sum((expected_r - expected_n * p) * dp_db / pq, axis=0) - prior_precision * (b - mu)
    information = np.sum(expected_n * dp_db**2 / pq, axis=0) + prior_precision
    step = np.clip(score / information, -1.0, 1.0)
    return b + step, information
