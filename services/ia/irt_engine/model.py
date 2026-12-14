"""Fonctions de base du modèle IRT logistique (Rasch, 2PL, 3PL).

Toutes les fonctions acceptent des scalaires ou des tableaux NumPy et suivent
les règles de diffusion habituelles. Le facteur d'échelle D vaut 1.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

FloatArray = NDArray[np.float64]

_EPS = 1e-9


def probability(theta: ArrayLike, a: ArrayLike, b: ArrayLike, c: ArrayLike) -> FloatArray:
    """Retourne P(réponse correcte | theta) selon le modèle 3PL.

    Args:
        theta: niveau latent du candidat.
        a: discrimination de la question.
        b: difficulté de la question.
        c: probabilité de réussite au hasard.

    Returns:
        La probabilité, bornée loin de 0 et 1 pour la stabilité numérique.
    """
    theta, a, b, c = map(np.asarray, (theta, a, b, c))
    logistic = 1.0 / (1.0 + np.exp(-a * (theta - b)))
    return np.clip(c + (1.0 - c) * logistic, _EPS, 1.0 - _EPS)


def fisher_information(theta: ArrayLike, a: ArrayLike, b: ArrayLike, c: ArrayLike) -> FloatArray:
    """Retourne l'information de Fisher d'une question au niveau theta."""
    a, c = np.asarray(a), np.asarray(c)
    p = probability(theta, a, b, c)
    return a**2 * ((p - c) ** 2 / (1.0 - c) ** 2) * ((1.0 - p) / p)


@dataclass(frozen=True)
class ItemBank:
    """Banque de questions immuable, décrite par des tableaux parallèles.

    Attributes:
        a: discriminations.
        b: difficultés.
        c: paramètres de hasard.
        chapter: indice entier du chapitre de chaque question.
    """

    a: FloatArray
    b: FloatArray
    c: FloatArray
    chapter: NDArray[np.int64]

    def __post_init__(self) -> None:
        sizes = {len(self.a), len(self.b), len(self.c), len(self.chapter)}
        if len(sizes) != 1:
            raise ValueError("a, b, c et chapter doivent avoir la même longueur")
        if np.any(np.asarray(self.a) <= 0):
            raise ValueError("les discriminations doivent être strictement positives")
        if np.any((np.asarray(self.c) < 0) | (np.asarray(self.c) >= 1)):
            raise ValueError("c doit appartenir à [0, 1[")

    def __len__(self) -> int:
        return len(self.b)

    def with_params(self, a: ArrayLike | None = None, b: ArrayLike | None = None) -> "ItemBank":
        """Retourne une copie de la banque avec a et/ou b remplacés."""
        return ItemBank(
            a=self.a if a is None else np.broadcast_to(np.asarray(a, float), self.b.shape).copy(),
            b=self.b if b is None else np.asarray(b, float),
            c=self.c,
            chapter=self.chapter,
        )
