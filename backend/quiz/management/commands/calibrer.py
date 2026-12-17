"""Recalibre les difficultés à partir des réponses collectées (F-24, F-25, F-28).

La matrice candidats × questions (1, 0, vide) de chaque matière est envoyée au
microservice IA, qui ajuste b par EM marginal avec un a priori centré sur la
difficulté annotée. Le score de confiance de chaque question est mis à jour ;
celles dont la difficulté calibrée s'écarte de plus d'un point de l'annotation
remontent dans la file du validateur (statut repassé « à valider » si besoin).

Exclusions : le compte de démonstration et les réponses encore masquées (épreuve en cours,
diagnostic abandonné) ne calibrent jamais la banque.

Apprentissage en ligne (quiz/difficultes.py) : la calibration absorbe toutes les réponses
comptées, donc elle remet à zéro l'état en ligne des questions calibrées (b_en_ligne vide,
compteur à 0, en_ligne_depuis = maintenant) et note le nombre de réponses absorbées. L'en ligne
repart de la b calibrée avec les seules réponses suivantes : aucune réponse n'est comptée deux
fois et l'en ligne ne ramène pas b vers l'annotation.

Usage : python manage.py calibrer [--min-reponses 1]
"""

from collections import defaultdict

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from banque import difficultes_depart
from banque.models import Question
from progression.regles import COMPTE_DEMO
from quiz import ia
from quiz.models import REPONSE_MASQUEE, Reponse
from quiz.services import items_pour_ia, matieres_de

DIFFICULTE_VERS_B = difficultes_depart.NOTE_VERS_B


class Command(BaseCommand):
    help = "Calibration Rasch des difficultés à partir des réponses"

    def add_arguments(self, parser):
        parser.add_argument("--min-reponses", type=int, default=1)

    def handle(self, *args, min_reponses, **opts):
        for portee in ("mathematiques", "physique-chimie"):
            # Avant la lecture : une réponse arrivée pendant la calibration reste comptée en ligne.
            maintenant = timezone.now()
            # Les réponses simulées de l'élève de démonstration ne calibrent jamais la banque.
            reponses = (Reponse.objects.filter(question__matiere_id__in=matieres_de(portee))
                        .exclude(session__utilisateur__username=COMPTE_DEMO)
                        .exclude(REPONSE_MASQUEE)
                        .values_list("session__utilisateur_id", "question__cle", "correcte"))
            grille: dict[int, dict[str, float | None]] = defaultdict(dict)
            compte: dict[str, int] = defaultdict(int)
            for u, cle, correcte in reponses:
                if correcte is not None:
                    grille[u][cle] = float(correcte)
                    compte[cle] += 1
            cles = sorted(c for c, n in compte.items() if n >= min_reponses)
            if not cles:
                self.stdout.write(f"{portee} : aucune réponse")
                continue
            questions = {q.cle: q for q in Question.objects.filter(cle__in=cles)}
            # A priori centré sur la difficulté de départ, selon IRT_DIFFICULTES.
            conv = difficultes_depart.conversions()
            depart = {c: (conv.get(q.matiere_id) or difficultes_depart.Conversion([q.difficulte_estimee]))
                      .b(q.difficulte_estimee) for c, q in questions.items()}
            matrice = [[grille[u].get(c) for c in cles] for u in grille]
            res = ia.calibration(cles, matrice, [depart[c] for c in cles],
                                 [questions[c].c for c in cles])
            ecarts = 0
            with transaction.atomic():
                for cle, b, conf in zip(res["cles"], res["b"], res["confiance"]):
                    q = questions[cle]
                    # b mesurée (EM du service, a = 1) : l'incertitude de départ est levée.
                    q.a, q.b, q.confiance_calibration, q.nb_reponses = 1.0, b, conf, compte[cle]
                    q.b_en_ligne, q.b_a_priori_en_ligne, q.nb_maj_en_ligne, q.en_ligne_depuis = None, None, 0, maintenant
                    q.nb_reponses_calibrees = compte[cle]
                    if abs(b - depart[cle]) > 1.0 and q.statut == "valide":
                        q.statut = "a_valider"
                        q.notes = (q.notes + f" Calibration : b = {b:.2f} s'écarte de l'annotation.").strip()
                        ecarts += 1
                    q.save(update_fields=["a", "b", "confiance_calibration", "nb_reponses", "statut", "notes",
                                          "b_en_ligne", "b_a_priori_en_ligne", "nb_maj_en_ligne", "en_ligne_depuis",
                                          "nb_reponses_calibrees"])
            self.stdout.write(self.style.SUCCESS(f"{portee} : {len(cles)} question(s) calibrée(s), {ecarts} renvoyée(s) en validation"))
        n = ia.synchroniser(items_pour_ia())
        self.stdout.write(f"service IA synchronisé : {n} questions")
