"""Construit les tests diagnostiques à formes fixes A et B (CDC, section 1.4).

Pour chaque matière, les questions éligibles (vraies annales, QCM, indépendantes,
non doublons) sont réparties en deux formes de même taille, équilibrées par
chapitre et par difficulté : on trie par (chapitre, difficulté) et on distribue
alternativement A, B, B, A… (répartition en serpentin). Les questions des
formes sont ensuite exclues de l'entraînement.

Usage : python manage.py creer_formes [--taille 20] [--reinitialiser]
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from banque.models import Question
from quiz.services import EXCLURE_FIGURES_ABSENTES, figures_disponibles, matieres_de


class Command(BaseCommand):
    help = "Répartit des annales en formes diagnostiques A et B équilibrées"

    def add_arguments(self, parser):
        parser.add_argument("--taille", type=int, default=20, help="questions par forme")
        parser.add_argument("--reinitialiser", action="store_true")

    @transaction.atomic
    def handle(self, *args, taille, reinitialiser, **opts):
        if reinitialiser:
            Question.objects.exclude(forme="").update(forme="")
        for portee in ("mathematiques", "physique-chimie"):
            if Question.objects.filter(matiere_id__in=matieres_de(portee)).exclude(forme="").exists():
                self.stdout.write(f"{portee} : formes déjà créées (utiliser --reinitialiser)")
                continue
            pool = list(Question.objects.filter(
                matiere_id__in=matieres_de(portee), origine="annale", type="qcm", depend_de="", doublon_de="",
            ).exclude(statut="rejete").order_by("chapitre_id", "difficulte_estimee", "cle"))
            if EXCLURE_FIGURES_ABSENTES:
                # Une figure absente rendrait la question insoluble et déséquilibrerait A et B.
                dispo = figures_disponibles()
                pool = [q for q in pool if not q.figure or q.figure in dispo]
            # Les formes ne doivent pas vider la banque d'entraînement : 40 % au plus.
            n = min(taille, int(len(pool) * 0.2))
            if n < 3:
                self.stdout.write(f"{portee} : trop peu de questions ({len(pool)})")
                continue
            pas = max(len(pool) // (2 * n), 1)
            choisies = pool[::pas][: 2 * n]
            for i, q in enumerate(choisies):
                q.forme = "A" if (i % 4) in (0, 3) else "B"
                q.save(update_fields=["forme"])
            self.stdout.write(self.style.SUCCESS(f"{portee} : 2 formes de {len(choisies) // 2} questions"))
