"""Règles de jeu, sans accès à la base (docs/produit_etudiant.md, sections 2 et 3).

Tout ce qui est ici est une fonction pure, testée directement.
"""

from __future__ import annotations

import math
import re
from datetime import date, timedelta

OBJECTIFS = (20, 50, 100, 150)
LECONS_PAR_UNITE = 5
GELS_MAX = 2
INTERVALLES = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}  # boîte de Leitner -> jours avant la prochaine révision
BONUS_FIN = 20
BONUS_SANS_FAUTE = 10
BONUS_CONCOURS_BLANC = 50
MATIERE_LIBELLES = {"mathematiques": "Mathématiques", "physique-chimie": "Physique-chimie"}
# Élève de démonstration (creer_parcours_demo) : réponses simulées, exclues de la calibration.
COMPTE_DEMO = "demo-eleve"

BADGES = [
    # code, nom, description, icône lucide, cible
    ("premier_pas", "Premier pas", "Répondre à une première question", "footprints", 1),
    ("premiere_lecon", "Première leçon", "Terminer une première leçon", "book-open-check", 1),
    ("serie_3", "3 jours de suite", "3 jours d'entraînement de suite", "flame", 3),
    ("serie_7", "Une semaine", "7 jours d'entraînement de suite", "flame", 7),
    ("serie_30", "Un mois", "30 jours d'entraînement de suite", "flame-kindling", 30),
    ("cent_questions", "Cent questions", "Répondre à 100 questions", "list-checks", 100),
    ("sans_faute", "Sans faute", "Terminer une leçon d'au moins 5 questions sans erreur", "sparkles", 1),
    ("objectif_7", "Régulier", "Atteindre l'objectif quotidien 7 jours", "target", 7),
    ("chapitre_maitrise", "Chapitre maîtrisé", "Obtenir 5 couronnes dans une unité", "crown", 5),
    ("concours_blanc", "Conditions réelles", "Terminer un concours blanc", "trophy", 1),
    ("revision_10", "Mémoire", "Faire passer 10 cartes de révision en boîte 5", "brain", 10),
]
BADGES_PAR_CODE = {b[0]: b for b in BADGES}


# ------------------------------------------------------------------ XP et niveaux
def xp_reponse(correcte: bool | None, difficulte: int) -> int:
    """10 XP pour une bonne réponse, +5 si la difficulté estimée est d'au moins 4 ; 0 sinon."""
    if correcte is not True:
        return 0
    return 15 if (difficulte or 0) >= 4 else 10


def bonus_fin(mode: str, nb_reponses: int, nb_justes: int) -> int:
    """Bonus de fin de session (leçon, test de chapitre, révision : 20, +10 si 100 % ; concours blanc : 50)."""
    if nb_reponses == 0:
        return 0
    if mode == "concours_blanc":
        return BONUS_CONCOURS_BLANC
    if mode in ("lecon", "chapitre", "revision"):
        return BONUS_FIN + (BONUS_SANS_FAUTE if nb_justes == nb_reponses else 0)
    return 0


def niveau(xp_total: int) -> int:
    """niveau = floor(sqrt(xp / 50)) + 1, calculé en entiers (pas d'erreur d'arrondi aux bornes)."""
    return math.isqrt(max(int(xp_total), 0) // 50) + 1


def xp_du_niveau(n: int) -> int:
    return 50 * (n - 1) ** 2


# ------------------------------------------------------------------ unités
def couronnes(theta: float | None, nb_reponses: int) -> int:
    if nb_reponses < 3 or theta is None:
        return 0
    for seuil, valeur in ((-1.5, 1), (-0.5, 2), (0.5, 3), (1.5, 4)):
        if theta < seuil:
            return valeur
    return 5


def maitrise(theta: float | None) -> int | None:
    return None if theta is None else round(100 / (1 + math.exp(-theta)))


def statut_unite(nb_reponses: int, nb_couronnes: int) -> str:
    if nb_reponses == 0:
        return "a_commencer"
    return "maitrisee" if nb_couronnes >= 4 else "en_cours"


_GRILLE = [-4.0 + 0.1 * i for i in range(81)]


def theta_eap(items: list[tuple[float, float, float, float]]) -> float | None:
    """Niveau EAP (a priori N(0, 1), modèle 3PL comme le moteur IA) à partir de (a, b, c, note 0/1).

    Sert au θ d'un chapitre : toutes les réponses de l'élève dans ce chapitre,
    toutes sessions confondues ; « je ne sais pas » compte comme une erreur.
    """
    if not items:
        return None
    log_post = []
    for t in _GRILLE:
        lp = -0.5 * t * t
        for a, b, c, x in items:
            p = c + (1 - c) / (1 + math.exp(-a * (t - b)))
            p = min(max(p, 1e-6), 1 - 1e-6)
            lp += math.log(p) if x else math.log1p(-p)
        log_post.append(lp)
    m = max(log_post)
    poids = [math.exp(v - m) for v in log_post]
    total = sum(poids)
    return sum(w * t for w, t in zip(poids, _GRILLE)) / total


def score_estime(theta: float | None, nb_questions: int = 20, c: float = 0.25) -> dict | None:
    """Score attendu au barème officiel (+2 / −1) sur une épreuve de difficulté moyenne (b = 0, Rasch, c = 0,25)."""
    if theta is None:
        return None
    p = c + (1 - c) / (1 + math.exp(-theta))
    sur = 2 * nb_questions
    bareme = max(0, round(nb_questions * (3 * p - 1)))
    return {"bareme": bareme, "sur": sur, "pourcentage": round(100 * bareme / sur)}


# ------------------------------------------------------------------ série et gels
def lundi(d: date) -> date:
    return d - timedelta(days=d.weekday())


def recharger_gels(gels: int, semaine_gel: date | None, aujourdhui: date) -> tuple[int, date]:
    """Un gel par semaine (à partir du lundi), jamais plus de 2 en réserve."""
    debut = lundi(aujourdhui)
    if semaine_gel is None:
        return min(gels, GELS_MAX), debut
    if debut > semaine_gel:
        return min(GELS_MAX, gels + (debut - semaine_gel).days // 7), debut
    return gels, semaine_gel


def serie(actifs: set[date], geles: set[date], gels: int, aujourdhui: date) -> tuple[int, list[date]]:
    """Série actuelle et jours manqués qu'il faut geler pour la maintenir.

    La série compte les jours actifs consécutifs se terminant aujourd'hui, ou hier
    si aujourd'hui n'est pas encore actif. Un jour déjà gelé relie deux jours
    actifs sans compter ; un trou de k jours est comblé si k gels restent.
    """
    if not actifs:
        return 0, []
    premier = min(actifs | geles)
    jour = aujourdhui if aujourdhui in actifs else aujourdhui - timedelta(days=1)
    nombre, a_geler = 0, []
    while jour >= premier:
        if jour in actifs:
            nombre += 1
            jour -= timedelta(days=1)
            continue
        if jour in geles:
            jour -= timedelta(days=1)
            continue
        trou = []
        while jour >= premier and jour not in actifs and jour not in geles:
            trou.append(jour)
            jour -= timedelta(days=1)
        if jour < premier or len(trou) > gels:
            break
        gels -= len(trou)
        a_geler += trou
    return nombre, a_geler


def plus_longue_serie(actifs: set[date], geles: set[date]) -> int:
    """Record : plus longue suite de jours actifs, les jours gelés reliant sans compter."""
    record = courant = 0
    couverts = sorted(actifs | geles)
    precedent = None
    for jour in couverts:
        if precedent is not None and (jour - precedent).days > 1:
            courant = 0
        if jour in actifs:
            courant += 1
            record = max(record, courant)
        precedent = jour
    return record


# ------------------------------------------------------------------ révisions
def prochaine_revision(boite: int, aujourdhui: date) -> date:
    return aujourdhui + timedelta(days=INTERVALLES[boite])


# ------------------------------------------------------------------ annales
_SUJET = re.compile(r"^(?P<sujet>.+)-q(?P<numero>\d+)(?P<suite>[a-z0-9]*)$")


def sujet_de(cle: str) -> str | None:
    """« ensa-2025-maths-q07 » -> « ensa-2025-maths »."""
    m = _SUJET.match(cle)
    return m["sujet"] if m else None


def ordre_dans_sujet(cle: str) -> tuple[int, str]:
    m = _SUJET.match(cle)
    return (int(m["numero"]), m["suite"]) if m else (10**6, cle)


def duree_officielle(concours: str, annee: int | None, portee: str) -> int:
    """ENSA : 90 min par épreuve. ENSAM depuis 2017 : maths 120, physique 90 ; avant : 120."""
    if concours == "ENSAM":
        if annee is None or annee < 2017:
            return 120
        return 120 if portee == "mathematiques" else 90
    return 90


def portee_de(matiere: str) -> str:
    return "mathematiques" if matiere == "mathematiques" else "physique-chimie"


# ------------------------------------------------------------------ classement
def nom_affiche(prenom: str, nom: str, username: str) -> str:
    """Prénom (ou nom d'utilisateur, coupé avant un éventuel @) et initiale du nom ; jamais l'e-mail."""
    base = (prenom or "").strip() or (username or "").split("@")[0]
    nom = (nom or "").strip()
    return f"{base} {nom[0].upper()}." if nom else base


def rangs(valeurs: list[int]) -> list[int]:
    """Rang « olympique » d'une liste triée par ordre décroissant (ex aequo = même rang)."""
    resultat, precedent, rang = [], None, 0
    for i, v in enumerate(valeurs, start=1):
        if v != precedent:
            rang, precedent = i, v
        resultat.append(rang)
    return resultat
