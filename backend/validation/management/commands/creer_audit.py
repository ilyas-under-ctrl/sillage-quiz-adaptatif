"""Tire une campagne d'audit : échantillon aléatoire stratifié (matière × résolution indépendante).

    python manage.py creer_audit --n 150 --graine 30 --double 40
"""

from django.core.management.base import BaseCommand, CommandError

from validation import audit as A


class Command(BaseCommand):
    help = "Crée une campagne d'audit à l'aveugle (échantillon aléatoire stratifié) et affiche les strates."

    def add_arguments(self, parser):
        parser.add_argument("--n", type=int, default=150, help="Taille de l'échantillon")
        parser.add_argument("--graine", type=int, required=True, help="Graine du tirage (reproductible)")
        parser.add_argument("--double", type=int, default=0, help="Éléments relus par les deux validateurs")
        parser.add_argument("--min-chimie", type=int, default=10, help="Minimum de questions de chimie")
        parser.add_argument("--nom", default="", help="Nom de la campagne")

    def handle(self, *args, **o):
        if o["n"] < 1 or o["double"] < 0 or o["double"] > o["n"]:
            raise CommandError("Il faut 1 ≤ n et 0 ≤ double ≤ n.")
        nom = o["nom"] or f"Audit n={o['n']} graine={o['graine']}"
        audit = A.creer_audit(nom, o["n"], o["graine"], o["double"], o["min_chimie"])
        tailles: dict[str, int] = {}
        doubles: dict[str, int] = {}
        for e in audit.elements.all():
            tailles[e.strate] = tailles.get(e.strate, 0) + 1
            doubles[e.strate] = doubles.get(e.strate, 0) + e.double
        population = audit.population
        total_pop, total_n = sum(population.values()), sum(tailles.values())
        self.stdout.write(f"Campagne #{audit.id} « {audit.nom} » : {total_n} questions, "
                          f"{sum(doubles.values())} en double relecture.")
        self.stdout.write(f"{'strate':<28}{'banque':>8}{'part':>8}{'tirées':>8}{'part':>8}{'doubles':>9}")
        for s in sorted(population):
            n = tailles.get(s, 0)
            self.stdout.write(f"{s:<28}{population[s]:>8}{population[s] / total_pop:>8.1%}{n:>8}"
                              f"{n / total_n:>8.1%}{doubles.get(s, 0):>9}")
        self.stdout.write(f"{'total':<28}{total_pop:>8}{'':>8}{total_n:>8}{'':>8}{sum(doubles.values()):>9}")
