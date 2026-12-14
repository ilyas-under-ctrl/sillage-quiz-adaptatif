"""Apprentissage en ligne des difficultés dans le produit (docs/demarrage_froid.md, « Dans le produit »).

Interrupteur unique : settings.DIFFICULTE_EN_LIGNE (variable QUIZ_DIFFICULTE_EN_LIGNE), lu à chaque appel.

- « non » : comportement d'avant (aucune mise à jour, requêtes /selection inchangées) ;
- « en_ligne » : b apprise après chaque réponse d'entraînement comptée, transmise au moteur pour
  la politique d'entraînement (bras « défaut + en ligne » de l'étude) ;
- « melange » (défaut) : en plus, la politique d'entraînement devient « entrainement_melange »
  (classement des chapitres qui passe du taux de réussite à l'IRT selon les réponses par
  question ; bras « mélange + en ligne », le meilleur de l'étude).

Réponses comptées : notées (ni « je ne sais pas », ni auto-évaluation en attente), hors compte de
démonstration, hors modes de mesure (diagnostic, adaptatif, concours blanc) et hors révisions
(questions reposées après correction), hors questions des formes A/B, postérieures à la dernière
remise à zéro (calibration par lots ou commande reinitialiser_difficultes), et la PREMIÈRE de
chaque élève sur la question (comme dans l'étude, où un élève ne voit une question qu'une fois ;
calibrer garde aussi une réponse par élève). La mise à jour se fait dans la transaction de la réponse.
"""

from __future__ import annotations

from django.conf import settings
from django.db.models import Q, QuerySet

from banque.models import Question
from progression.regles import COMPTE_DEMO

from .difficulte_en_ligne import difficulte_apprise
from .models import REPONSE_MASQUEE, Reponse, Session

MODES = ("non", "en_ligne", "melange")
# Mesures : le moteur les sert comme avant, avec la b de référence, et leurs réponses ne
# déplacent pas les b en ligne (elles nourrissent seulement la calibration par lots).
MODES_MESURE = (Session.Mode.DIAGNOSTIC, Session.Mode.ADAPTATIF, Session.Mode.CONCOURS_BLANC)
# Réponses qui ne déplacent pas b en ligne : mesures, et révisions (la correction a déjà été vue).
MODES_SANS_EN_LIGNE = (*MODES_MESURE, Session.Mode.REVISION)
# Politiques du backend auxquelles le moteur applique les b apprises.
POLITIQUES_EN_LIGNE = {"entrainement"}
POLITIQUE_MELANGE = "entrainement_melange"


def mode() -> str:
    valeur = getattr(settings, "DIFFICULTE_EN_LIGNE", "non")
    return valeur if valeur in MODES else "non"


def reponses_comptees(question: Question) -> QuerySet[Reponse]:
    qs = (Reponse.objects.filter(question=question, correcte__isnull=False, theta_avant__isnull=False)
          .exclude(session__utilisateur__username=COMPTE_DEMO)
          .exclude(session__mode__in=MODES_SANS_EN_LIGNE)
          .exclude(REPONSE_MASQUEE))
    if question.en_ligne_depuis is not None:
        qs = qs.filter(cree_le__gt=question.en_ligne_depuis)
    return qs


def mettre_a_jour(session: Session, question: Question) -> None:
    """Recalcule b_en_ligne de la question à partir de ses réponses comptées (idempotent).

    À appeler dans la transaction de la réponse. L'a priori est la b de référence actuelle :
    si un validateur ou la calibration la change, le prochain calcul repart d'elle.
    """
    if (mode() == "non" or session.mode in MODES_SANS_EN_LIGNE or question.forme
            or session.utilisateur.username == COMPTE_DEMO):
        return
    q = Question.objects.select_for_update().get(pk=question.pk)
    premieres: dict[int, tuple[float, float]] = {}
    for eleve, theta, note in reponses_comptees(q).order_by("pk").values_list("session__utilisateur_id",
                                                                             "theta_avant", "correcte"):
        premieres.setdefault(eleve, (theta, float(note)))
    if premieres:
        b, _, n = difficulte_apprise(q.b, q.a, q.c, list(premieres.values()))
        q.b_en_ligne, q.b_a_priori_en_ligne, q.nb_maj_en_ligne = round(b, 6), q.b, n
    else:
        q.b_en_ligne, q.b_a_priori_en_ligne, q.nb_maj_en_ligne = None, None, 0
    q.save(update_fields=["b_en_ligne", "b_a_priori_en_ligne", "nb_maj_en_ligne"])


def reinitialiser(questions: QuerySet[Question], maintenant) -> int:
    """Oublie l'état en ligne : seules les réponses postérieures à maintenant compteront."""
    return questions.update(b_en_ligne=None, b_a_priori_en_ligne=None, nb_maj_en_ligne=0, en_ligne_depuis=maintenant)


def pour_selection(politique: str, cles: list[str]) -> tuple[str, dict]:
    """Politique et champs supplémentaires de /selection ; en mode « non », rien ne change.

    Les b apprises voyagent avec la requête (pas d'appel réseau par réponse, pas de
    synchronisation à attendre) ; la copie du service garde la b de référence.
    """
    m = mode()
    if m == "non" or politique not in POLITIQUES_EN_LIGNE:
        return politique, {}
    voulues = set(cles)
    lignes = (Question.objects.filter(Q(nb_maj_en_ligne__gt=0) | Q(nb_reponses_calibrees__gt=0))
              .values_list("cle", "b_en_ligne", "nb_maj_en_ligne", "nb_reponses_calibrees", "b",
                           "b_a_priori_en_ligne"))
    lignes = [ligne for ligne in lignes if ligne[0] in voulues]
    # Une b apprise depuis un autre a priori (b de référence changée depuis par un validateur ou
    # l'import) n'est pas servie : la b de référence la remplace jusqu'au prochain calcul.
    options = {"difficultes": {cle: b for cle, b, _, _, ref, prior in lignes if b is not None and prior == ref}}
    if m == "en_ligne":
        return politique, options
    # Réponses qui soutiennent la b servie : celles de la dernière calibration puis celles en ligne.
    options["nb_reponses"] = {cle: n_ligne + n_lots for cle, _, n_ligne, n_lots, _, _ in lignes}
    return POLITIQUE_MELANGE, options
