"""Règle d'apprentissage en ligne de la difficulté b d'une question (docs/demarrage_froid.md).

Portage exact, sans NumPy ni Django, de services/ia/app/politiques.py::DifficulteEnLigne,
la règle validée par la simulation de démarrage à froid :

- a priori N(clip(b de référence, ±BORNE_B), SD_PRIOR_B²) sur une grille de b ;
- chaque réponse multiplie le postérieur par la vraisemblance 3PL P(y | theta, b), avec
  le theta estimé de l'élève AVANT la réponse ; une non-réponse (None, NaN) n'apporte rien ;
- la difficulté apprise est la moyenne a posteriori. Le pas se réduit de lui-même à mesure
  que la variance baisse (≈ Elo à pas décroissant) : c'est ce qui fait s'effacer
  l'apprentissage en ligne quand les réponses s'accumulent, sans autre constante.

Le postérieur ne dépend que de l'a priori et de l'ensemble des réponses (produit
commutatif) : il est recalculé à partir des réponses comptées, ce qui rend la mise à jour
idempotente (une réponse renvoyée n'est jamais comptée deux fois).
quiz/tests/test_difficultes_en_ligne.py vérifie l'égalité avec DifficulteEnLigne.
"""

from __future__ import annotations

import math
from typing import Iterable

PAS_GRILLE = 0.1
GRILLE_B = tuple(-5.0 + PAS_GRILLE * i for i in range(101))  # np.linspace(-5, 5, 101) de l'étude
SD_PRIOR_B = 2.0   # écart-type de l'a priori autour de b de référence (réglé sur la graine 7)
BORNE_B = 4.0      # b de référence ramenée dans [-4, 4] avant d'être prise pour a priori
EPS = 1e-9         # même bornage des probabilités que irt_engine.model.probability


def probabilite(theta: float, a: float, b: float, c: float) -> float:
    """P(réponse juste) en 3PL, bornée loin de 0 et 1 comme dans irt_engine."""
    x = -a * (theta - b)
    logistique = 0.0 if x > 700 else 1.0 / (1.0 + math.exp(x))
    return min(max(c + (1.0 - c) * logistique, EPS), 1.0 - EPS)


def log_posterieur(b_prior: float, a: float, c: float, observations: Iterable[tuple[float, float | None]],
                   sd_prior: float = SD_PRIOR_B, borne: float = BORNE_B) -> tuple[list[float], int]:
    """Log-postérieur (à une constante près) sur GRILLE_B et nombre de réponses prises en compte.

    observations : couples (theta de l'élève avant la réponse, note 1/0 ou None).
    """
    depart = min(max(float(b_prior), -borne), borne)
    lp = [-0.5 * ((g - depart) / sd_prior) ** 2 for g in GRILLE_B]
    n = 0
    for theta, note in observations:
        if note is None or math.isnan(note):
            continue
        juste = note >= 0.5
        for i, g in enumerate(GRILLE_B):
            p = probabilite(theta, a, g, c)
            lp[i] += math.log(p) if juste else math.log1p(-p)
        n += 1
    return lp, n


def resume(lp: list[float]) -> tuple[float, float]:
    """Moyenne et écart-type a posteriori."""
    haut = max(lp)
    w = [math.exp(v - haut) for v in lp]
    total = sum(w)
    moyenne = sum(wi * g for wi, g in zip(w, GRILLE_B)) / total
    variance = sum(wi * (g - moyenne) ** 2 for wi, g in zip(w, GRILLE_B)) / total
    return moyenne, math.sqrt(variance)


def difficulte_apprise(b_prior: float, a: float, c: float,
                       observations: Iterable[tuple[float, float | None]]) -> tuple[float, float, int]:
    """(b apprise = moyenne a posteriori, écart-type a posteriori, réponses prises en compte)."""
    lp, n = log_posterieur(b_prior, a, c, observations)
    moyenne, ecart = resume(lp)
    return moyenne, ecart, n
