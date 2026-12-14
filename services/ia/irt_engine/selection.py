"""Politiques de choix de la question suivante.

Chaque politique reçoit l'état courant et retourne l'indice d'une question non
encore posée. Les baselines imposées par le cahier des charges (aléatoire et
staircase) partagent cette interface avec le moteur adaptatif.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from .estimation import estimate_eap
from .model import ItemBank, fisher_information, probability


def _remaining(bank: ItemBank, administered: Sequence[int]) -> np.ndarray:
    """Retourne les indices des questions pas encore posées."""
    mask = np.ones(len(bank), dtype=bool)
    mask[np.asarray(administered, dtype=int)] = False
    candidates = np.flatnonzero(mask)
    if candidates.size == 0:
        raise ValueError("toutes les questions de la banque ont été posées")
    return candidates


def select_random(bank: ItemBank, administered: Sequence[int], rng: np.random.Generator) -> int:
    """Baseline 1 : tire uniformément une question non posée."""
    return int(rng.choice(_remaining(bank, administered)))


def difficulty_levels(bank: ItemBank, n_levels: int = 5) -> np.ndarray:
    """Répartit les questions en niveaux de difficulté de tailles voisines."""
    ranks = np.argsort(np.argsort(bank.b))
    return (ranks * n_levels // len(bank)).astype(int)


def select_staircase(
    bank: ItemBank,
    administered: Sequence[int],
    responses: Sequence[float],
    rng: np.random.Generator,
    n_levels: int = 5,
) -> int:
    """Baseline 2 : monte d'un cran après une bonne réponse, descend sinon.

    Le niveau courant se déduit de l'historique en partant du niveau central.
    Une non-réponse laisse le niveau inchangé. Si le niveau visé est épuisé, la
    question est prise dans le niveau disponible le plus proche.
    """
    level = n_levels // 2
    for response in responses:
        if np.isnan(response):
            continue
        level += 1 if response == 1 else -1
        level = int(np.clip(level, 0, n_levels - 1))

    candidates = _remaining(bank, administered)
    levels = difficulty_levels(bank, n_levels)[candidates]
    distance = np.abs(levels - level)
    return int(rng.choice(candidates[distance == distance.min()]))


def select_max_information(
    bank: ItemBank,
    administered: Sequence[int],
    theta: float,
    rng: np.random.Generator,
    top_k: int = 1,
    chapter_targets: dict[int, float] | None = None,
) -> int:
    """Choisit une question très informative au niveau theta (diagnostic).

    Args:
        bank: banque de questions.
        administered: questions déjà posées.
        theta: niveau courant estimé.
        rng: générateur aléatoire.
        top_k: tirage parmi les k meilleures, pour limiter la surexposition.
        chapter_targets: proportion cible par chapitre. Si fournie, la question
            vient du chapitre le plus en retard sur sa cible.

    Returns:
        L'indice de la question choisie.
    """
    candidates = _remaining(bank, administered)
    if chapter_targets:
        candidates = _restrict_to_lagging_chapter(bank, administered, candidates, chapter_targets)

    info = fisher_information(theta, bank.a[candidates], bank.b[candidates], bank.c[candidates])
    k = min(top_k, candidates.size)
    best = candidates[np.argsort(-info, kind="stable")[:k]]
    return int(rng.choice(best))


def _restrict_to_lagging_chapter(
    bank: ItemBank,
    administered: Sequence[int],
    candidates: np.ndarray,
    targets: dict[int, float],
) -> np.ndarray:
    """Garde les candidates du chapitre le plus en retard sur sa proportion cible."""
    asked = bank.chapter[np.asarray(administered, dtype=int)]
    total = max(len(asked), 1)
    available = set(bank.chapter[candidates].tolist())
    gaps = {
        chapter: target - np.count_nonzero(asked == chapter) / total
        for chapter, target in targets.items()
        if chapter in available
    }
    if not gaps:
        return candidates
    lagging = max(sorted(gaps), key=lambda chapter: gaps[chapter])
    return candidates[bank.chapter[candidates] == lagging]


def chapter_mastery(
    bank: ItemBank,
    administered: Sequence[int],
    responses: Sequence[float],
    theta: float,
    prior_sd: float = 0.5,
) -> dict[int, float]:
    """Estime le niveau par chapitre, resserré vers le niveau global.

    Un chapitre sans réponse reçoit le niveau global. Chaque réponse l'en écarte
    progressivement, ce qui évite de conclure à partir de une ou deux réponses.
    """
    items = np.asarray(administered, dtype=int)
    values = np.asarray(responses, dtype=float)
    mastery: dict[int, float] = {}
    for chapter in np.unique(bank.chapter).tolist():
        in_chapter = bank.chapter[items] == chapter if items.size else np.zeros(0, dtype=bool)
        mastery[chapter] = estimate_eap(
            bank, items[in_chapter], values[in_chapter], prior_mean=theta, prior_sd=prior_sd
        ).theta
    return mastery


def select_training(
    bank: ItemBank,
    administered: Sequence[int],
    responses: Sequence[float],
    theta: float,
    rng: np.random.Generator,
    target_probability: float = 0.7,
    top_k: int = 3,
) -> int:
    """Choisit une question d'entraînement dans le chapitre le plus faible.

    Cette politique vise l'apprentissage et non la précision de mesure : dans le
    chapitre le moins maîtrisé encore disponible, elle prend une question dont
    la probabilité de réussite est proche de target_probability.
    """
    candidates = _remaining(bank, administered)
    mastery = chapter_mastery(bank, administered, responses, theta)
    available = np.unique(bank.chapter[candidates]).tolist()
    weakest = min(available, key=lambda chapter: (mastery[chapter], chapter))
    in_chapter = candidates[bank.chapter[candidates] == weakest]

    p = probability(mastery[weakest], bank.a[in_chapter], bank.b[in_chapter], bank.c[in_chapter])
    k = min(top_k, in_chapter.size)
    best = in_chapter[np.argsort(np.abs(p - target_probability), kind="stable")[:k]]
    return int(rng.choice(best))
