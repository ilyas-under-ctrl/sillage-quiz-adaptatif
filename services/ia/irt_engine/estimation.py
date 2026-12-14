"""Estimation bayésienne (EAP) du niveau d'un candidat."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from .model import ItemBank, probability

_GRID = np.linspace(-4.0, 4.0, 81)


@dataclass(frozen=True)
class AbilityEstimate:
    """Niveau estimé.

    Attributes:
        theta: moyenne a posteriori du niveau.
        sd: écart-type a posteriori, utilisé comme erreur standard.
    """

    theta: float
    sd: float


def estimate_eap(
    bank: ItemBank,
    items: ArrayLike,
    responses: ArrayLike,
    prior_mean: float = 0.0,
    prior_sd: float = 1.0,
) -> AbilityEstimate:
    """Estime theta par espérance a posteriori.

    Contrairement au maximum de vraisemblance, l'estimation reste définie quand
    toutes les réponses sont justes ou fausses.

    Args:
        bank: banque de questions.
        items: indices des questions posées.
        responses: 1 si juste, 0 si faux, NaN si le candidat n'a pas répondu.
            Les non-réponses n'apportent aucune information et sont ignorées.
        prior_mean: moyenne de l'a priori normal.
        prior_sd: écart-type de l'a priori normal.

    Returns:
        L'estimation du niveau et son incertitude.
    """
    items = np.asarray(items, dtype=int)
    responses = np.asarray(responses, dtype=float)
    answered = ~np.isnan(responses)
    items, responses = items[answered], responses[answered]

    log_post = -0.5 * ((_GRID - prior_mean) / prior_sd) ** 2
    if items.size:
        p = probability(_GRID[:, None], bank.a[items], bank.b[items], bank.c[items])
        log_post += np.sum(responses * np.log(p) + (1.0 - responses) * np.log1p(-p), axis=1)

    weights = np.exp(log_post - log_post.max())
    weights /= weights.sum()
    theta = float(np.sum(weights * _GRID))
    sd = float(np.sqrt(np.sum(weights * (_GRID - theta) ** 2)))
    return AbilityEstimate(theta=theta, sd=sd)
