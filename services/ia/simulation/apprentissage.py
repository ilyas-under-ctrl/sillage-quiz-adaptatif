"""Élèves virtuels qui apprennent pendant l'entraînement.

Le simulateur historique (simulator.py) fait passer des candidats de niveau
fixe : il mesure la précision de l'estimation, pas l'apprentissage. Ce module
ajoute des élèves dont le niveau par chapitre évolue après chaque question
d'entraînement, selon plusieurs modèles d'apprentissage concurrents, et le
protocole de l'indicateur officiel du projet : test diagnostique A (ou B),
N questions d'entraînement choisies par une politique, test B (ou A), gain de
Hake sur les scores en pourcentage.

Conformément à Doroudi, Aleven et Brunskill (2019), aucun modèle n'est tenu
pour vrai : les politiques sont comparées sous chacun d'eux (matrice
d'évaluation robuste) et le résultat sert de filtre, pas de prédiction d'effet.

Les fonctions du moteur (irt_engine) sont utilisées sans modification. La
politique « curriculum » n'existe pas dans le moteur et est définie ici.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

from irt_engine import (
    ItemBank,
    estimate_eap,
    probability,
    select_max_information,
    select_random,
    select_staircase,
    select_training,
)
from app.politiques import select_training_multi

GUESS = 0.25  # QCM à quatre choix
N_CHAPTERS = 13
N_ITEMS = 140
FORM_SIZE = 20

# Flux aléatoires indépendants d'un élève (nombres aléatoires communs : le même
# élève, avec la même « chance » sur chaque question, sous toutes les politiques).
STREAM_PARAMS, STREAM_PRE, STREAM_RESP, STREAM_LEARN, STREAM_POST, STREAM_POLICY = range(6)


def _logistic(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _logistic_array(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


# ---------------------------------------------------------------------------
# Banque synthétique et formes A/B
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SyntheticBank:
    """Banque synthétique d'une matière, avec ses deux formes diagnostiques.

    Attributes:
        b: difficultés vraies (Rasch, a = 1, c = 0,25).
        chapter: chapitre de chaque question (0 à 12, ordre du programme).
        z: bruit d'annotation standardisé ; la difficulté annotée vaut
            b + sigma * z, ce qui emboîte les niveaux de bruit.
        form_a, form_b: indices des 20 questions de chaque forme.
        practice: indices des questions d'entraînement (hors formes).
    """

    b: np.ndarray
    chapter: np.ndarray
    z: np.ndarray
    form_a: np.ndarray
    form_b: np.ndarray
    practice: np.ndarray

    @property
    def n_chapters(self) -> int:
        return int(self.chapter.max()) + 1

    def annotated(self, sigma: float) -> ItemBank:
        """Banque complète vue par le moteur : Rasch, difficultés annotées."""
        n = len(self.b)
        return ItemBank(
            a=np.ones(n),
            b=self.b + sigma * self.z,
            c=np.full(n, GUESS),
            chapter=self.chapter,
        )

    def practice_bank(self, sigma: float) -> ItemBank:
        """Sous-banque d'entraînement vue par le moteur (formes exclues)."""
        full = self.annotated(sigma)
        idx = self.practice
        return ItemBank(a=full.a[idx], b=full.b[idx], c=full.c[idx], chapter=full.chapter[idx])


def make_bank(
    rng: np.random.Generator,
    n_items: int = N_ITEMS,
    n_chapters: int = N_CHAPTERS,
    form_size: int = FORM_SIZE,
    mean_b: float = 0.5,
    chapter_sd: float = 0.4,
    item_sd: float = 0.9,
    sizes: Sequence[int] | None = None,
) -> SyntheticBank:
    """Crée une banque proche de la vraie et deux formes équilibrées.

    Par défaut, les chapitres ont des tailles voisines (10 ou 11 questions) ;
    sizes impose la taille de chaque chapitre (par exemple celles de la vraie
    banque, voir chapter_sizes_from_questions) et remplace alors n_items et
    n_chapters. Chaque chapitre a un décalage de difficulté propre. Les formes
    A et B sont stratifiées par chapitre (chaque chapitre y figure une ou deux
    fois ; deux fois seulement s'il a au moins 8 questions) et par difficulté
    (quantiles de la difficulté vraie, affectés en ABBA ou en alternance), puis
    retirées de l'entraînement.
    """
    if sizes is None:
        sizes = np.full(n_chapters, n_items // n_chapters)
        sizes[: n_items % n_chapters] += 1
    else:
        sizes = np.asarray(sizes, dtype=int)
        if sizes.min() < 2:
            raise ValueError("chaque chapitre doit avoir au moins deux questions (une par forme)")
        n_chapters, n_items = len(sizes), int(sizes.sum())
    chapter = np.repeat(np.arange(n_chapters), sizes)
    offsets = rng.normal(0.0, chapter_sd, size=n_chapters)
    b = mean_b + offsets[chapter] + rng.normal(0.0, item_sd, size=n_items)
    z = rng.normal(0.0, 1.0, size=n_items)

    per_form = np.ones(n_chapters, dtype=int)
    extra = form_size - n_chapters
    if extra < 0:
        raise ValueError("une forme doit couvrir chaque chapitre au moins une fois")
    eligible = np.flatnonzero(sizes >= 8)  # deux questions par forme sans doublon d'arrondi
    if extra > eligible.size:
        raise ValueError("pas assez de grands chapitres pour compléter les formes")
    if eligible.size == n_chapters:
        per_form[rng.permutation(n_chapters)[:extra]] += 1
    else:
        per_form[rng.permutation(eligible)[:extra]] += 1

    form_a: list[int] = []
    form_b: list[int] = []
    flip = False
    for k in range(n_chapters):
        items = np.flatnonzero(chapter == k)
        items = items[np.argsort(b[items], kind="stable")]
        q = int(per_form[k])
        positions = np.round(np.linspace(0, len(items) - 1, 2 * q + 2)[1:-1]).astype(int)
        if len(np.unique(positions)) < 2 * q:  # petit chapitre : extrémités, sans doublon
            positions = np.round(np.linspace(0, len(items) - 1, 2 * q)).astype(int)
        picks = items[positions]
        if q == 2:  # ABBA : A prend la plus facile et la plus difficile
            a_part, b_part = picks[[0, 3]], picks[[1, 2]]
        else:
            a_part, b_part = picks[[0]], picks[[1]]
        if flip:
            a_part, b_part = b_part, a_part
        flip = not flip
        form_a.extend(a_part.tolist())
        form_b.extend(b_part.tolist())

    if len(set(form_a) | set(form_b)) != len(form_a) + len(form_b):
        raise ValueError("formes A et B non disjointes (chapitre trop petit)")
    in_form = np.zeros(n_items, dtype=bool)
    in_form[form_a + form_b] = True
    return SyntheticBank(
        b=b,
        chapter=chapter,
        z=z,
        form_a=np.array(sorted(form_a)),
        form_b=np.array(sorted(form_b)),
        practice=np.flatnonzero(~in_form),
    )


QUESTIONS_DIR = Path(__file__).resolve().parents[3] / "data" / "questions"


def chapter_sizes_from_questions(matiere: str = "mathematiques", directory: Path = QUESTIONS_DIR) -> dict[str, int]:
    """Nombre de questions par chapitre dans la vraie banque (data/questions/**.json).

    On ne compte que les questions autonomes (sans depend_de), comme
    Question.utilisable côté API principale ; les statuts ne sont pas filtrés
    (toute la banque est encore « à valider »).
    """
    counts: Counter[str] = Counter()
    for path in sorted(directory.glob("**/*.json")):
        for q in json.loads(path.read_text(encoding="utf-8")).get("questions", []):
            if q.get("matiere") == matiere and not q.get("depend_de") and q.get("chapitre"):
                counts[q["chapitre"]] += 1
    return dict(sorted(counts.items()))


# ---------------------------------------------------------------------------
# Modèles d'apprentissage
# ---------------------------------------------------------------------------
#
# Chaque élève expose :
#   p_correct(b, chapter)  probabilité de réussite (vectorisée), sans effet ;
#   answer(b, chapter, u, u_learn) répond avec l'aléa u, apprend, retourne 0/1 ;
#   copy()                 copie indépendante (instantanés de l'état).
#
# Population commune : niveau global theta ~ N(0, 1), profil par chapitre
# delta_k ~ N(0, 0,5), multiplicateur de vitesse d'apprentissage m ~ lognormal
# de moyenne 1 et d'écart-type log 0,5.


def _draw_population(rng: np.random.Generator, n_chapters: int) -> tuple[float, np.ndarray, float]:
    theta = rng.normal(0.0, 1.0)
    delta = rng.normal(0.0, 0.5, size=n_chapters)
    multiplier = rng.lognormal(-0.5 * 0.5**2, 0.5)
    return float(theta), delta, float(multiplier)


@dataclass
class DriftStudent:
    """Dérive du niveau IRT par chapitre.

    P(juste) = c + (1 - c) * s, avec s = logistique(theta_k - b).
    Après une question du chapitre k :
        theta_k += eta * 4 s (1 - s) * (y + lam * (1 - y)).
    4 s (1 - s) vaut 1 pour une question à sa portée (s = 0,5) et tend vers 0
    pour une question trop facile ou trop difficile. lam = 0 : on n'apprend que
    d'une réussite ; lam > 0 : la correction affichée après un échec apprend
    aussi.
    """

    theta: np.ndarray
    eta: float
    lam: float

    def p_correct(self, b: np.ndarray, chapter: np.ndarray) -> np.ndarray:
        return GUESS + (1.0 - GUESS) * _logistic_array(self.theta[chapter] - b)

    def answer(self, b: float, chapter: int, u: float, u_learn: float) -> float:
        s = _logistic(self.theta[chapter] - b)
        y = 1.0 if u < GUESS + (1.0 - GUESS) * s else 0.0
        self.theta[chapter] += self.eta * 4.0 * s * (1.0 - s) * (y + self.lam * (1.0 - y))
        return y

    def copy(self) -> "DriftStudent":
        return DriftStudent(self.theta.copy(), self.eta, self.lam)


@dataclass
class BKTStudent:
    """Traçage bayésien des connaissances (BKT) par chapitre.

    Chaque chapitre est maîtrisé (L = 1) ou non (L = 0). La réussite dépend de
    l'état et de la difficulté de la question (variante à difficulté d'item) :
        P(juste) = c + (1 - c) * logistique(tau + gap * (L - 1/2) - b).
    Avec gap = 3 et b = 0 : « slip » = 1 - P(juste | L=1) ≈ 0,14 et
    « guess » = P(juste | L=0) ≈ 0,39 (dont 0,25 de hasard QCM).
    Après chaque question du chapitre, un chapitre non maîtrisé devient
    maîtrisé avec la probabilité learn, quelle que soit la difficulté ou la
    réponse (BKT standard, sans oubli).
    """

    known: np.ndarray
    tau: float
    gap: float
    learn: float

    def p_correct(self, b: np.ndarray, chapter: np.ndarray) -> np.ndarray:
        logit = self.tau + self.gap * (self.known[chapter] - 0.5) - b
        return GUESS + (1.0 - GUESS) * _logistic_array(logit)

    def answer(self, b: float, chapter: int, u: float, u_learn: float) -> float:
        logit = self.tau + self.gap * (float(self.known[chapter]) - 0.5) - b
        y = 1.0 if u < GUESS + (1.0 - GUESS) * _logistic(logit) else 0.0
        if not self.known[chapter] and u_learn < self.learn:
            self.known[chapter] = True
        return y

    def copy(self) -> "BKTStudent":
        return BKTStudent(self.known.copy(), self.tau, self.gap, self.learn)


@dataclass
class PFAStudent:
    """Analyse des performances par facteurs (PFA) par chapitre.

    P(juste) = c + (1 - c) * logistique(beta_k + gamma * S_k + rho * F_k - b),
    où S_k et F_k comptent les réussites et les échecs d'entraînement dans le
    chapitre k. gamma > rho : une réussite fait plus progresser qu'un échec.
    """

    beta: np.ndarray
    gamma: float
    rho: float
    successes: np.ndarray = field(default=None)  # type: ignore[assignment]
    failures: np.ndarray = field(default=None)  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.successes is None:
            self.successes = np.zeros_like(self.beta)
        if self.failures is None:
            self.failures = np.zeros_like(self.beta)

    def _ability(self) -> np.ndarray:
        return self.beta + self.gamma * self.successes + self.rho * self.failures

    def p_correct(self, b: np.ndarray, chapter: np.ndarray) -> np.ndarray:
        return GUESS + (1.0 - GUESS) * _logistic_array(self._ability()[chapter] - b)

    def answer(self, b: float, chapter: int, u: float, u_learn: float) -> float:
        logit = self.beta[chapter] + self.gamma * self.successes[chapter] + self.rho * self.failures[chapter] - b
        y = 1.0 if u < GUESS + (1.0 - GUESS) * _logistic(logit) else 0.0
        if y:
            self.successes[chapter] += 1.0
        else:
            self.failures[chapter] += 1.0
        return y

    def copy(self) -> "PFAStudent":
        return PFAStudent(self.beta.copy(), self.gamma, self.rho, self.successes.copy(), self.failures.copy())


Student = DriftStudent | BKTStudent | PFAStudent


@dataclass(frozen=True)
class LearningModel:
    """Un modèle d'apprentissage : nom, paramètres explicites, tirage d'élèves.

    draw(rng, learning=True, n_chapters=N_CHAPTERS) tire un élève ; n_chapters
    suit la banque (13 pour la banque synthétique, 16 pour la forme réelle des
    mathématiques). Avec 13 chapitres, les tirages sont ceux des résultats
    historiques.
    """

    name: str
    params: dict[str, float]
    draw: Callable[..., Student]


# Vitesses calibrées une seule fois, avant toute comparaison de politiques, sur
# la politique aléatoire : gain de Hake attendu ≈ 0,10 à N = 40 pour chaque
# modèle (voir docs/simulation_apprentissage.md). Elles ne sont plus retouchées.
CALIBRATED = {
    "derive_succes": {"eta": 0.240},
    "derive_feedback": {"eta": 0.180},
    "bkt": {"learn": 0.074},
    "pfa": {"gamma": 0.145},
}


def _drift(name: str, lam: float, eta: float) -> LearningModel:
    def draw(rng: np.random.Generator, learning: bool = True, n_chapters: int = N_CHAPTERS) -> Student:
        theta, delta, m = _draw_population(rng, n_chapters)
        return DriftStudent(theta + delta, eta * m if learning else 0.0, lam)

    return LearningModel(name, {"eta": eta, "lam": lam, "sd_log_vitesse": 0.5}, draw)


def _bkt(learn: float, gap: float = 3.0) -> LearningModel:
    def draw(rng: np.random.Generator, learning: bool = True, n_chapters: int = N_CHAPTERS) -> Student:
        theta, delta, m = _draw_population(rng, n_chapters)
        tau = 0.3 * theta + rng.normal(0.0, 0.3)
        p_init = _logistic_array(1.7 * (theta + delta) - 0.3)
        known = rng.random(n_chapters) < p_init
        rate = min(learn * m, 0.5) if learning else 0.0
        return BKTStudent(known, float(tau), gap, rate)

    return LearningModel("bkt", {"learn": learn, "gap": gap, "p_init": "logistique(1,7 (theta+delta_k) - 0,3)"}, draw)  # type: ignore[dict-item]


def _pfa(gamma: float, rho_ratio: float = 1.0 / 3.0) -> LearningModel:
    def draw(rng: np.random.Generator, learning: bool = True, n_chapters: int = N_CHAPTERS) -> Student:
        theta, delta, m = _draw_population(rng, n_chapters)
        scale = m if learning else 0.0
        return PFAStudent(theta + delta, gamma * scale, gamma * rho_ratio * scale)

    return LearningModel("pfa", {"gamma": gamma, "rho": gamma * rho_ratio}, draw)


def build_models(scales: dict[str, float] | None = None) -> dict[str, LearningModel]:
    """Retourne les modèles d'apprentissage, éventuellement avec d'autres vitesses."""
    s = dict.fromkeys(CALIBRATED, 1.0) | (scales or {})
    return {
        "derive_succes": _drift("derive_succes", 0.0, CALIBRATED["derive_succes"]["eta"] * s["derive_succes"]),
        "derive_feedback": _drift("derive_feedback", 0.5, CALIBRATED["derive_feedback"]["eta"] * s["derive_feedback"]),
        "bkt": _bkt(CALIBRATED["bkt"]["learn"] * s["bkt"]),
        "pfa": _pfa(CALIBRATED["pfa"]["gamma"] * s["pfa"]),
        "statique": _drift("statique", 0.0, 0.0),
    }


MODELS = build_models()


# ---------------------------------------------------------------------------
# Politiques d'entraînement
# ---------------------------------------------------------------------------


def curriculum_sequence(bank: ItemBank, n: int) -> list[int]:
    """Parcours fixe : chapitre par chapitre (ordre du programme), facile puis difficile.

    Les n questions sont réparties à parts égales entre les chapitres (le
    reste aux premiers chapitres) ; dans un chapitre, on prend des questions
    étalées sur l'échelle des difficultés annotées, de la plus facile à la plus
    difficile. Si un chapitre manque de questions, le reste est complété dans
    l'ordre (chapitre, difficulté).
    """
    chapters = np.unique(bank.chapter)
    n_ch = len(chapters)
    sequence: list[int] = []
    for rank, k in enumerate(chapters.tolist()):
        quota = n // n_ch + (1 if rank < n % n_ch else 0)
        items = np.flatnonzero(bank.chapter == k)
        items = items[np.argsort(bank.b[items], kind="stable")]
        if quota >= len(items):
            sequence.extend(items.tolist())
        elif quota > 0:
            positions = np.unique(np.round(np.linspace(0, len(items) - 1, quota)).astype(int))
            sequence.extend(items[positions].tolist())
    if len(sequence) < n:
        chosen = set(sequence)
        order = np.lexsort((bank.b, bank.chapter))
        sequence.extend([int(i) for i in order if int(i) not in chosen][: n - len(sequence)])
    return sequence[:n]


@dataclass(frozen=True)
class Policy:
    """Politique d'entraînement : fonction de choix et besoin d'un theta estimé."""

    name: str
    needs_theta: bool
    choose: Callable[..., int]


def make_policies(target: float = 0.7) -> dict[str, Policy]:
    """Les politiques comparées ; target règle les deux politiques d'entraînement.

    « entrainement_multi » est la variante de app/politiques.py (trois chapitres
    les plus faibles, tolérance 0,1 autour de la cible) ; elle ne fait pas
    partie de POLICY_NAMES, pour que la matrice historique reste inchangée.
    """
    return {
        "aleatoire": Policy("aleatoire", False, lambda bank, asked, resp, theta, rng: select_random(bank, asked, rng)),
        "staircase": Policy("staircase", False, lambda bank, asked, resp, theta, rng: select_staircase(bank, asked, resp, rng)),
        "curriculum": Policy("curriculum", False, lambda *_: -1),  # séquence précalculée
        "cat_mesure": Policy(
            "cat_mesure", True, lambda bank, asked, resp, theta, rng: select_max_information(bank, asked, theta, rng, top_k=3)
        ),
        "entrainement": Policy(
            "entrainement",
            True,
            lambda bank, asked, resp, theta, rng: select_training(
                bank, asked, resp, theta, rng, target_probability=target, top_k=3
            ),
        ),
        "entrainement_multi": Policy(
            "entrainement_multi",
            True,
            lambda bank, asked, resp, theta, rng: select_training_multi(
                bank, asked, resp, theta, rng, target_probability=target, top_k=3
            ),
        ),
    }


POLICY_NAMES = ("aleatoire", "staircase", "curriculum", "cat_mesure", "entrainement")
VARIANT_POLICY_NAMES = POLICY_NAMES + ("entrainement_multi",)


# ---------------------------------------------------------------------------
# Protocole : pré-test, entraînement, post-test
# ---------------------------------------------------------------------------


def student_rng(seed: int, model: str, index: int, stream: int) -> np.random.Generator:
    """Générateur d'un flux d'un élève, indépendant du découpage en lots."""
    model_code = sum(ord(ch) * 31**i for i, ch in enumerate(model)) % 2**31
    return np.random.default_rng([seed, model_code, index, stream])


@dataclass
class StudentResult:
    """Résultats d'un élève simulé.

    Les scores sont en pourcentage ; *_obs est le score observé (réponses
    tirées), *_exp le score attendu sachant l'état latent (sans bruit de test).
    post_* et success_rate sont indexés par point de contrôle (N questions).
    """

    pre_obs: float
    pre_exp: float
    post_obs: dict[int, float]
    post_exp: dict[int, float]
    success_rate: dict[int, float]
    practice_items: list[int]
    pre_form: str


def _test_scores(student: Student, bank: SyntheticBank, form: np.ndarray, u: np.ndarray) -> tuple[float, float]:
    p = student.p_correct(bank.b[form], bank.chapter[form])
    return float(100.0 * np.mean(u[form] < p)), float(100.0 * np.mean(p))


def simulate_student(
    model: LearningModel,
    policy: Policy,
    bank: SyntheticBank,
    sigma: float,
    index: int,
    seed: int,
    checkpoints: tuple[int, ...] = (0, 20, 40, 60),
    pre_form_a: bool | None = None,
) -> StudentResult:
    """Fait passer le protocole complet à un élève.

    Le test ne fait pas apprendre (aucune correction, aucun compteur PFA) : le
    post-test se calcule sur un instantané de l'état à chaque point de contrôle.
    Les politiques ne voient que la sous-banque d'entraînement annotée ; theta
    estimé (pour CAT et entraînement) combine pré-test et entraînement.
    pre_form_a choisit l'ordre des formes (A puis B, ou B puis A) ; il doit être
    équilibré à l'intérieur de chaque banque, sinon l'écart de difficulté entre
    formes ne s'annule pas. Par défaut : index pair -> A en pré-test.
    """
    if pre_form_a is None:
        pre_form_a = index % 2 == 0
    student = model.draw(student_rng(seed, model.name, index, STREAM_PARAMS), True, bank.n_chapters)
    n_items = len(bank.b)
    u_pre = student_rng(seed, model.name, index, STREAM_PRE).random(n_items)
    u_resp = student_rng(seed, model.name, index, STREAM_RESP).random(n_items)
    u_learn = student_rng(seed, model.name, index, STREAM_LEARN).random(n_items)
    u_post = student_rng(seed, model.name, index, STREAM_POST).random(n_items)
    rng_policy = student_rng(seed, model.name, index, STREAM_POLICY)

    pre_form, post_form = (bank.form_a, bank.form_b) if pre_form_a else (bank.form_b, bank.form_a)
    pre_obs, pre_exp = _test_scores(student, bank, pre_form, u_pre)

    full = bank.annotated(sigma)
    practice = bank.practice_bank(sigma)
    pre_items = pre_form.tolist()
    pre_resp = (u_pre[pre_form] < student.p_correct(bank.b[pre_form], bank.chapter[pre_form])).astype(float).tolist()
    theta_hat = estimate_eap(full, pre_items, pre_resp).theta if policy.needs_theta else 0.0

    n_max = max(checkpoints)
    sequence = curriculum_sequence(practice, n_max) if policy.name == "curriculum" else None
    asked: list[int] = []
    responses: list[float] = []
    post_obs: dict[int, float] = {}
    post_exp: dict[int, float] = {}
    success: dict[int, float] = {}

    for t in range(n_max + 1):
        if t in checkpoints:
            post_obs[t], post_exp[t] = _test_scores(student, bank, post_form, u_post)
            success[t] = float(np.mean(responses)) if responses else float("nan")
        if t == n_max:
            break
        if sequence is not None:
            local = sequence[t]
        else:
            local = policy.choose(practice, asked, responses, theta_hat, rng_policy)
        item = int(bank.practice[local])
        y = student.answer(float(bank.b[item]), int(bank.chapter[item]), float(u_resp[item]), float(u_learn[item]))
        asked.append(local)
        responses.append(y)
        if policy.needs_theta:
            globals_ = pre_items + bank.practice[asked].tolist()
            theta_hat = estimate_eap(full, globals_, pre_resp + responses).theta

    return StudentResult(
        pre_obs=pre_obs,
        pre_exp=pre_exp,
        post_obs=post_obs,
        post_exp=post_exp,
        success_rate=success,
        practice_items=bank.practice[asked].tolist(),
        pre_form="A" if pre_form_a else "B",
    )


def hake(pre: np.ndarray, post: np.ndarray) -> float:
    """Gain normalisé de Hake sur moyennes de groupe : (post - pré) / (100 - pré)."""
    mean_pre = float(np.mean(pre))
    return (float(np.mean(post)) - mean_pre) / (100.0 - mean_pre)


# ---------------------------------------------------------------------------
# CAT de mesure quand le niveau bouge pendant la session
# ---------------------------------------------------------------------------


def reference_theta(student: Student, bank: SyntheticBank) -> float:
    """Niveau global de référence : le theta Rasch qui donne le même score attendu sur la banque.

    On inverse la courbe de score attendu de la banque vraie, ce qui a un sens
    pour tous les modèles (y compris le mélange à deux états du BKT).
    """
    target = float(np.mean(student.p_correct(bank.b, bank.chapter)))
    lo, hi = -8.0, 8.0
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        score = float(np.mean(probability(mid, 1.0, bank.b, GUESS)))
        lo, hi = (mid, hi) if score < target else (lo, mid)
    return 0.5 * (lo + hi)


@dataclass
class CATResult:
    """Résultat d'une session CAT de mesure avec règle d'arrêt sur l'erreur standard."""

    n_items: int
    reached: bool
    theta_hat: float
    sd: float
    theta_start: float
    theta_end: float


def simulate_cat(
    model: LearningModel,
    bank: SyntheticBank,
    sigma: float,
    index: int,
    seed: int,
    learning: bool,
    se_stop: float = 0.5,
    max_items: int = 40,
) -> CATResult:
    """CAT de mesure (information maximale) sur toute la banque, élève qui apprend ou non.

    learning=False donne le « jumeau » sans apprentissage du même élève : mêmes
    paramètres, mêmes aléas, vitesse nulle. La différence isole l'effet de la
    dérive de celui de la multidimensionnalité (profils par chapitre).
    """
    student = model.draw(student_rng(seed, model.name, index, STREAM_PARAMS), learning, bank.n_chapters)
    n_items = len(bank.b)
    u_resp = student_rng(seed, model.name, index, STREAM_RESP).random(n_items)
    u_learn = student_rng(seed, model.name, index, STREAM_LEARN).random(n_items)
    rng = student_rng(seed, model.name, index, STREAM_POLICY)
    full = bank.annotated(sigma)
    theta_start = reference_theta(student, bank)

    items: list[int] = []
    responses: list[float] = []
    theta_hat, sd = 0.0, 1.0
    reached = False
    while len(items) < max_items:
        item = select_max_information(full, items, theta_hat, rng, top_k=3)
        y = student.answer(float(bank.b[item]), int(bank.chapter[item]), float(u_resp[item]), float(u_learn[item]))
        items.append(item)
        responses.append(y)
        estimate = estimate_eap(full, items, responses)
        theta_hat, sd = estimate.theta, estimate.sd
        if sd <= se_stop:
            reached = True
            break
    return CATResult(
        n_items=len(items),
        reached=reached,
        theta_hat=theta_hat,
        sd=sd,
        theta_start=theta_start,
        theta_end=reference_theta(student, bank),
    )
