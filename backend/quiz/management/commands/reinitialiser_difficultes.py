"""Remet à zéro l'apprentissage en ligne des difficultés (docs/demarrage_froid.md, « Dans le produit »).

Par défaut : oublie b_en_ligne et son compteur ; seules les réponses postérieures compteront,
avec pour a priori la b de référence actuelle (annotation ou dernière calibration).
--annotation : ramène aussi la b de référence à l'annotation (difficulte_estimee 1-5) et oublie
la calibration par lots, puis resynchronise le service IA.

Usage : python manage.py reinitialiser_difficultes [--annotation] [--cles q1 q2 ...]
"""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from banque.models import Question
from quiz import difficultes, ia
from banque import difficultes_depart
from quiz.services import items_pour_ia


class Command(BaseCommand):
    help = "Remise à zéro de l'apprentissage en ligne des difficultés"

    def add_arguments(self, parser):
        parser.add_argument("--annotation", action="store_true", help="Ramener aussi b à l'annotation")
        parser.add_argument("--cles", nargs="*", default=None)

    def handle(self, *args, annotation, cles, **opts):
        questions = Question.objects.all() if cles is None else Question.objects.filter(cle__in=cles)
        with transaction.atomic():
            n = difficultes.reinitialiser(questions, timezone.now())
            if annotation:
                conv = difficultes_depart.conversions()
                for q in questions.only("pk", "matiere_id", "difficulte_estimee"):
                    c = conv.get(q.matiere_id) or difficultes_depart.Conversion([q.difficulte_estimee])
                    q.a, q.b, q.confiance_calibration, q.nb_reponses_calibrees = (
                        c.a(), c.b(q.difficulte_estimee), 0.0, 0)
                    q.save(update_fields=["a", "b", "confiance_calibration", "nb_reponses_calibrees"])
        self.stdout.write(self.style.SUCCESS(f"{n} question(s) remise(s) à zéro"))
        if annotation:
            try:
                self.stdout.write(f"service IA synchronisé : {ia.synchroniser(items_pour_ia())} questions")
            except ia.IAIndisponible:
                self.stdout.write(self.style.WARNING("service IA indisponible : lancer synchroniser_ia"))
