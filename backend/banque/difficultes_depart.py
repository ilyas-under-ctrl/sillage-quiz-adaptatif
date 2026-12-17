"""Paramètres IRT de départ d'une question (a, b), tirés de la note de difficulté 1 à 5.

La note vient du modèle d'extraction ; elle n'a jamais été mesurée sur des élèves. Deux
façons de la convertir, choisies par l'interrupteur IRT_DIFFICULTES :

- ``note`` (défaut, comportement d'origine) : b = {1: -2, 2: -1, 3: 0, 4: 1, 5: 2}, a = 1.
- ``corrigee`` : dans chaque matière, les b de la table sont recentrées sur leur moyenne,
  standardisées puis multipliées par R = 0,5 (une note peu fiable est ramenée vers la
  moyenne) ; a = 1 / sqrt(1 + pi * (1 - R²) / 8) ≈ 0,88, qui intègre l'incertitude restante
  sur b (approximation probit de la logistique). Le niveau estimé reste ainsi sur
  l'échelle des candidats et son erreur standard ne se dit plus plus précise qu'elle n'est.

Étude : docs/precision_niveau.md (élèves virtuels, moteur du projet). Sur un diagnostic de
20 questions, ``corrigee`` réduit l'erreur sur le niveau de 22 à 44 % dans les six
situations testées et ramène la couverture de l'intervalle à 95 % de 38-83 % à 86-95 % ;
en évaluation adaptative, elle gagne dans 4 situations sur 6 et pose ≈ 3,5 questions de plus.

Seules les questions dont la difficulté n'a pas été mesurée (aucune réponse, jamais
calibrées) reçoivent ces valeurs ; une question calibrée garde sa b mesurée et a = 1.
"""

from __future__ import annotations

import math
import os
from collections.abc import Iterable

NOTE_VERS_B = {1: -2.0, 2: -1.0, 3: 0.0, 4: 1.0, 5: 2.0}
MODES = ("note", "corrigee")
R = 0.5
A_INCERTAIN = 1.0 / math.sqrt(1.0 + math.pi * (1.0 - R**2) / 8.0)


def mode() -> str:
    valeur = os.environ.get("IRT_DIFFICULTES", "note").strip().lower()
    return valeur if valeur in MODES else "note"


def b_note(note: int | None) -> float:
    return NOTE_VERS_B.get(note or 3, 0.0)


class Conversion:
    """Conversion note -> (a, b) pour une matière, à partir de toutes ses notes."""

    def __init__(self, notes: Iterable[int | None], mode_: str | None = None):
        self.mode = mode_ or mode()
        bs = [b_note(n) for n in notes]
        self.moyenne = sum(bs) / len(bs) if bs else 0.0
        variance = sum((b - self.moyenne) ** 2 for b in bs) / len(bs) if bs else 0.0
        self.ecart_type = math.sqrt(variance) or 1.0

    def b(self, note: int | None) -> float:
        if self.mode == "corrigee":
            return round(R * (b_note(note) - self.moyenne) / self.ecart_type, 6)
        return b_note(note)

    def a(self) -> float:
        return round(A_INCERTAIN, 6) if self.mode == "corrigee" else 1.0


def conversions(mode_: str | None = None) -> dict[str, Conversion]:
    """Une conversion par matière, calculée sur les questions non rejetées."""
    from .models import Question

    notes: dict[str, list[int]] = {}
    for matiere, note in (Question.objects.exclude(statut=Question.Statut.REJETE)
                          .values_list("matiere_id", "difficulte_estimee")):
        notes.setdefault(matiere, []).append(note)
    return {m: Conversion(n, mode_) for m, n in notes.items()}


def appliquer(mode_: str | None = None) -> int:
    """Donne leurs paramètres de départ aux questions dont la difficulté n'est pas mesurée.

    Idempotent ; rejoué à chaque import, donc changer IRT_DIFFICULTES puis redémarrer l'API
    suffit. Renvoie le nombre de questions modifiées.
    """
    from .models import Question

    conv = conversions(mode_)
    a_changer = []
    for q in (Question.objects.exclude(statut=Question.Statut.REJETE)
              .filter(nb_reponses=0, nb_reponses_calibrees=0)
              .only("pk", "matiere_id", "difficulte_estimee", "a", "b")):
        c = conv.get(q.matiere_id)
        if c is None:
            continue
        a, b = c.a(), c.b(q.difficulte_estimee)
        if (q.a, q.b) != (a, b):
            q.a, q.b = a, b
            a_changer.append(q)
    Question.objects.bulk_update(a_changer, ["a", "b"], batch_size=500)
    return len(a_changer)
