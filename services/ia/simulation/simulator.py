"""Simulation de candidats virtuels de niveau connu.

Les réponses sont générées par un modèle 3PL « vrai », avec des discriminations
variables. Les politiques n'y ont pas accès : elles travaillent sur une banque
« de travail » qui peut être mal spécifiée (Rasch) ou bruitée (annotation
experte imparfaite). C'est volontairement la situation réelle du projet.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np

from irt_engine import (
    ItemBank,
    estimate_eap,
    probability,
    select_max_information,
    select_random,
    select_staircase,
)

Policy = Callable[[ItemBank, list[int], list[float], float, np.random.Generator], int]


def make_true_bank(n_items: int, n_options: int, n_chapters: int, rng: np.random.Generator) -> ItemBank:
    """Crée une banque réaliste : b normal, a log-normal, c égal au hasard pur."""
    return ItemBank(
        a=rng.lognormal(mean=0.0, sigma=0.3, size=n_items),
        b=rng.normal(0.0, 1.0, size=n_items),
        c=np.full(n_items, 1.0 / n_options),
        chapter=rng.integers(0, n_chapters, size=n_items),
    )


def working_bank(true_bank: ItemBank, b_noise_sd: float, rasch: bool, rng: np.random.Generator) -> ItemBank:
    """Retourne la banque vue par le moteur, avec erreur sur b et a éventuellement fixé."""
    noisy_b = true_bank.b + rng.normal(0.0, b_noise_sd, size=len(true_bank))
    return true_bank.with_params(a=1.0 if rasch else None, b=noisy_b)


POLICIES: dict[str, Policy] = {
    "aleatoire": lambda bank, asked, _resp, _theta, rng: select_random(bank, asked, rng),
    "staircase": lambda bank, asked, resp, _theta, rng: select_staircase(bank, asked, resp, rng),
    "cat": lambda bank, asked, _resp, theta, rng: select_max_information(bank, asked, theta, rng, top_k=3),
}


@dataclass(frozen=True)
class SessionTrace:
    """Trajectoire d'une session simulée.

    Attributes:
        items: questions posées, dans l'ordre.
        thetas: niveau estimé après chaque question.
        sds: écart-type a posteriori après chaque question.
    """

    items: list[int]
    thetas: list[float]
    sds: list[float]


def simulate_session(
    theta_true: float,
    true_bank: ItemBank,
    bank: ItemBank,
    policy: Policy,
    n_questions: int,
    rng: np.random.Generator,
) -> SessionTrace:
    """Fait passer un candidat virtuel, sans critère d'arrêt, sur n_questions."""
    items: list[int] = []
    responses: list[float] = []
    thetas: list[float] = []
    sds: list[float] = []
    theta = 0.0
    for _ in range(min(n_questions, len(bank))):
        item = policy(bank, items, responses, theta, rng)
        p = probability(theta_true, true_bank.a[item], true_bank.b[item], true_bank.c[item])
        items.append(item)
        responses.append(float(rng.random() < p))
        estimate = estimate_eap(bank, items, responses)
        theta = estimate.theta
        thetas.append(theta)
        sds.append(estimate.sd)
    return SessionTrace(items=items, thetas=thetas, sds=sds)
