"""Politiques d'entraînement du service qui ne figurent pas dans le moteur IRT.

Le moteur (irt_engine) n'est pas modifié ici : ces politiques s'appuient sur ses
fonctions publiques (chapter_mastery, estimate_eap, probability). Le module ne dépend que de
NumPy et du moteur, pour être importé aussi bien par l'API que par les
simulations (services/ia/simulation).
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from irt_engine import ItemBank, chapter_mastery, estimate_eap, probability

SD_PRIOR_MIN = 0.15  # plancher de l'écart-type d'un a priori de chapitre (pas de la grille EAP : 0,1)


def mastery_with_prior(
    bank: ItemBank,
    administered: Sequence[int],
    responses: Sequence[float],
    theta: float,
    chapter_prior: dict[int, tuple[float, float]] | None = None,
) -> dict[int, float]:
    """Niveau par chapitre ; chapter_mastery du moteur si aucun a priori de chapitre.

    Avec chapter_prior (chapitre -> (moyenne, écart-type), issu de l'historique
    des sessions précédentes, app/modele_apprenant.py), chaque chapitre présent
    part de son propre a priori au lieu de N(theta, 0,5²) ; les réponses de la
    session s'y ajoutent par EAP. Les chapitres absents gardent N(theta, 0,5²).
    """
    if not chapter_prior:
        return chapter_mastery(bank, administered, responses, theta)
    mastery = chapter_mastery(bank, administered, responses, theta)
    items = np.asarray(administered, dtype=int)
    values = np.asarray(responses, dtype=float)
    for chapter, (mean, sd) in chapter_prior.items():
        if chapter not in mastery:
            continue
        in_chapter = bank.chapter[items] == chapter if items.size else np.zeros(0, dtype=bool)
        mastery[chapter] = estimate_eap(bank, items[in_chapter], values[in_chapter], prior_mean=mean,
                                        prior_sd=max(sd, SD_PRIOR_MIN)).theta
    return mastery


def select_training_multi(
    bank: ItemBank,
    administered: Sequence[int],
    responses: Sequence[float],
    theta: float,
    rng: np.random.Generator,
    target_probability: float = 0.7,
    top_k: int = 3,
    n_chapters: int = 3,
    chapter_prior: dict[int, tuple[float, float]] | None = None,
) -> int:
    """Entraînement sur les n_chapters chapitres les plus faibles, au plus près de la cible.

    Variante de select_training, qui ne regarde que le chapitre le plus faible.
    Les chapitres qui ont encore des questions non posées sont classés selon
    chapter_mastery (du plus faible au plus fort, à égalité par code) ; on garde
    les n_chapters premiers. Chaque question de ces chapitres reçoit la
    probabilité de réussite prédite au niveau de SON chapitre, et l'on tire
    uniformément parmi les top_k questions les plus proches de la cible. Un
    chapitre épuisé n'est plus disponible : le chapitre faible suivant prend sa
    place. Une question déjà posée n'est jamais reproposée.

    Réglages (n_chapters = 3, pool commun aux trois chapitres) choisis sur une
    simulation pilote à graine distincte (docs/simulation_apprentissage.md, 7).

    Args:
        bank: banque des questions autorisées.
        administered: indices des questions déjà posées.
        responses: réponses correspondantes (1, 0 ou NaN).
        theta: niveau global estimé, a priori de chapter_mastery.
        rng: générateur aléatoire.
        target_probability: probabilité de réussite visée.
        top_k: tirage uniforme parmi les top_k meilleures candidates.
        n_chapters: nombre de chapitres faibles mis en commun ; avec 1, le choix
            est exactement celui de select_training du moteur.
        chapter_prior: a priori par chapitre (moyenne, écart-type) tiré de
            l'historique ; None (défaut) : comportement d'origine.

    Returns:
        L'indice de la question choisie.
    """
    mask = np.ones(len(bank), dtype=bool)
    mask[np.asarray(administered, dtype=int)] = False
    candidates = np.flatnonzero(mask)
    if candidates.size == 0:
        raise ValueError("toutes les questions de la banque ont été posées")

    mastery = mastery_with_prior(bank, administered, responses, theta, chapter_prior)
    available = np.unique(bank.chapter[candidates]).tolist()
    weakest = sorted(available, key=lambda chapter: (mastery[chapter], chapter))[:n_chapters]

    pool = candidates[np.isin(bank.chapter[candidates], weakest)]
    level = np.array([mastery[int(k)] for k in bank.chapter[pool]])
    p = probability(level, bank.a[pool], bank.b[pool], bank.c[pool])
    best = pool[np.argsort(np.abs(p - target_probability), kind="stable")[: min(top_k, pool.size)]]
    return int(rng.choice(best))


# ---------------------------------------------------------------------------
# Politique robuste au démarrage à froid (docs/demarrage_froid.md)
# ---------------------------------------------------------------------------

FORCE_PRIOR_TAUX = 4.0  # pseudo-réponses de l'a priori Beta ; réglée sur une graine distincte (demarrage_froid.py)
N_BASCULE = 10.0        # réponses par question à mi-chemin du passage taux -> IRT ; réglée de même


def _zscores(valeurs: np.ndarray) -> np.ndarray:
    ecart = float(valeurs.std())
    return np.zeros_like(valeurs) if ecart < 1e-12 else (valeurs - valeurs.mean()) / ecart


def classement_chapitres_robuste(
    bank: ItemBank,
    administered: Sequence[int],
    responses: Sequence[float],
    chapitres: Sequence[int],
    force_prior: float = FORCE_PRIOR_TAUX,
    poids_irt: float = 0.0,
    maitrise_irt: dict[int, float] | None = None,
) -> list[int]:
    """Chapitres du plus faible au plus fort, d'après le taux de réussite resserré.

    Taux de chapitre k : (justes_k + m·p̄) / (réponses_k + m), a priori Beta de force m
    centré sur le taux global p̄ de l'élève dans la session (0,5 sans réponse). Seules les
    réponses comptent, jamais b : des difficultés annotées fausses ne peuvent pas
    corrompre ce classement. « Je ne sais pas » (NaN) compte comme un échec : c'est un
    signal de lacune, même si l'EAP l'ignore. Pas de correction du hasard : (r - c)/(1 - c)
    est monotone pour c commun à la banque, elle ne changerait pas l'ordre.

    poids_irt (0 à 1) mélange les scores centrés réduits du taux et de la maîtrise IRT
    (maitrise_irt, obligatoire si poids_irt > 0) ; à égalité, ordre des codes.
    """
    items = np.asarray(administered, dtype=int)
    notes = np.nan_to_num(np.asarray(responses, dtype=float), nan=0.0)
    p_global = float(notes.mean()) if notes.size else 0.5
    chap_items = bank.chapter[items] if items.size else np.zeros(0, dtype=int)
    ordre = np.asarray(sorted(chapitres), dtype=int)
    justes = np.array([notes[chap_items == k].sum() for k in ordre])
    n = np.array([np.sum(chap_items == k) for k in ordre], dtype=float)
    taux = (justes + force_prior * p_global) / (n + force_prior)
    score = _zscores(taux)
    if poids_irt > 0.0:
        if maitrise_irt is None:
            raise ValueError("maitrise_irt est requis quand poids_irt > 0")
        score = (1.0 - poids_irt) * score + poids_irt * _zscores(np.array([maitrise_irt[int(k)] for k in ordre]))
    return [int(k) for k in ordre[np.argsort(score, kind="stable")]]


def select_training_robuste(
    bank: ItemBank,
    administered: Sequence[int],
    responses: Sequence[float],
    theta: float,
    rng: np.random.Generator,
    target_probability: float = 0.7,
    top_k: int = 3,
    n_chapters: int = 3,
    chapter_prior: dict[int, tuple[float, float]] | None = None,
    force_prior: float = FORCE_PRIOR_TAUX,
    n_reponses: Sequence[float] | None = None,
    n_bascule: float = N_BASCULE,
) -> int:
    """Entraînement sur les chapitres faibles repérés sans les difficultés, puis règle de la cible.

    1. Classement des chapitres encore disponibles par taux de réussite resserré
       (classement_chapitres_robuste), indépendant de b.
    2. Mélange progressif vers le classement IRT de select_training_multi : avec
       n_reponses (réponses déjà collectées par question, par exemple par
       DifficulteEnLigne), poids IRT = n̄ / (n̄ + n_bascule), n̄ moyenne sur les
       candidates ; sans n_reponses, poids nul (classement par taux seul).
    3. Dans les n_chapters chapitres retenus : règle de la cible (niveau du chapitre
       par mastery_with_prior, b annotées), égalités tranchées au hasard. Si les b ne
       distinguent pas les questions (toutes égales), le tirage est uniforme dans les
       chapitres retenus. La politique ne détecte PAS des b bruitées : elle n'en
       dépend simplement plus pour choisir les chapitres.

    chapter_prior (historique inter-sessions) sert au niveau de chapitre de l'étape 3
    et à la partie IRT du mélange ; le taux de l'étape 1 l'ignore, car cet a priori est
    exprimé en theta (calculé avec les b) et non en réponses justes.
    """
    mask = np.ones(len(bank), dtype=bool)
    mask[np.asarray(administered, dtype=int)] = False
    candidates = np.flatnonzero(mask)
    if candidates.size == 0:
        raise ValueError("toutes les questions de la banque ont été posées")

    available = np.unique(bank.chapter[candidates]).tolist()
    poids = 0.0
    if n_reponses is not None:
        n_moy = float(np.mean(np.asarray(n_reponses, dtype=float)[candidates]))
        poids = n_moy / (n_moy + n_bascule)
    mastery = mastery_with_prior(bank, administered, responses, theta, chapter_prior) if (
        poids > 0.0 or chapter_prior) else None
    weakest = classement_chapitres_robuste(bank, administered, responses, available, force_prior,
                                           poids, mastery)[:n_chapters]
    if mastery is None:  # niveau des seuls chapitres retenus (moins de calcul)
        mastery = chapter_mastery_subset(bank, administered, responses, theta, weakest)

    pool = rng.permutation(candidates[np.isin(bank.chapter[candidates], weakest)])
    level = np.array([mastery[int(k)] for k in bank.chapter[pool]])
    p = probability(level, bank.a[pool], bank.b[pool], bank.c[pool])
    best = pool[np.argsort(np.abs(p - target_probability), kind="stable")[: min(top_k, pool.size)]]
    return int(rng.choice(best))


def chapter_mastery_subset(
    bank: ItemBank,
    administered: Sequence[int],
    responses: Sequence[float],
    theta: float,
    chapitres: Sequence[int],
    prior_sd: float = 0.5,
) -> dict[int, float]:
    """chapter_mastery du moteur restreint à quelques chapitres (même a priori N(theta, 0,5²))."""
    items = np.asarray(administered, dtype=int)
    values = np.asarray(responses, dtype=float)
    chap_items = bank.chapter[items] if items.size else np.zeros(0, dtype=int)
    return {int(k): estimate_eap(bank, items[chap_items == k], values[chap_items == k], prior_mean=theta,
                                 prior_sd=prior_sd).theta for k in chapitres}


# ---------------------------------------------------------------------------
# Apprentissage en ligne des difficultés
# ---------------------------------------------------------------------------

GRILLE_B = np.linspace(-5.0, 5.0, 101)
SD_PRIOR_B = 2.0   # écart-type de l'a priori autour de l'annotation ; réglé sur une graine distincte
BORNE_B = 4.0      # l'annotation est ramenée dans [-4, 4] avant d'être prise pour a priori


class DifficulteEnLigne:
    """Postérieur de la difficulté de chaque question, mis à jour après chaque réponse.

    A priori N(clip(b annotée, ±4), sd_prior²) sur une grille de b ; chaque réponse
    multiplie par la vraisemblance 3PL P(y | theta estimé de l'élève, b). La
    difficulté servie est la moyenne a posteriori : le pas se réduit de lui-même à
    mesure que la variance a posteriori baisse (≈ Elo à pas décroissant, sans
    constante de pas). Le theta de l'élève est pris pour connu (limite : son
    incertitude n'est pas propagée). Une non-réponse (NaN) n'apporte rien.
    """

    def __init__(self, b_annotees: np.ndarray, a: np.ndarray, c: np.ndarray, sd_prior: float = SD_PRIOR_B,
                 borne: float = BORNE_B) -> None:
        depart = np.clip(np.asarray(b_annotees, dtype=float), -borne, borne)
        self.a = np.asarray(a, dtype=float)
        self.c = np.asarray(c, dtype=float)
        self.log_post = -0.5 * ((GRILLE_B[None, :] - depart[:, None]) / sd_prior) ** 2
        self.n = np.zeros(len(depart))
        self.b = self._moyennes(np.arange(len(depart)))

    def _moyennes(self, items: np.ndarray) -> np.ndarray:
        lp = self.log_post[items]
        w = np.exp(lp - lp.max(axis=1, keepdims=True))
        return (w * GRILLE_B).sum(axis=1) / w.sum(axis=1)

    def observer(self, item: int, theta: float, reponse: float) -> None:
        if np.isnan(reponse):
            return
        p = probability(theta, self.a[item], GRILLE_B, self.c[item])
        self.log_post[item] += np.log(p) if reponse >= 0.5 else np.log1p(-p)
        self.n[item] += 1
        self.b[item] = self._moyennes(np.array([item]))[0]

    def ecart_type(self, item: int) -> float:
        lp = self.log_post[item]
        w = np.exp(lp - lp.max())
        w /= w.sum()
        m = float((w * GRILLE_B).sum())
        return float(np.sqrt((w * (GRILLE_B - m) ** 2).sum()))
