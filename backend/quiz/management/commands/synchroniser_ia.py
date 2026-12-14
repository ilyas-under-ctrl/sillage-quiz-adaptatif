"""Envoie les paramètres IRT de la banque au microservice IA.

Équivalent en ligne de commande de POST /api/validation/synchroniser-ia/, sans
authentification : utilisé au démarrage du conteneur (backend/entrypoint.sh).
Le service IA peut démarrer après l'API ; la commande réessaie donc jusqu'à ce
qu'il réponde.

Usage : python manage.py synchroniser_ia [--tentatives 30] [--delai 2]
"""

import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from quiz import ia
from quiz.services import items_pour_ia


class Command(BaseCommand):
    help = "Synchronise la banque (paramètres IRT) avec le microservice IA"

    def add_arguments(self, parser):
        parser.add_argument("--tentatives", type=int, default=30, help="nombre d'essais avant abandon")
        parser.add_argument("--delai", type=float, default=2.0, help="secondes entre deux essais")

    def handle(self, *args, tentatives, delai, **opts):
        items = items_pour_ia()
        for essai in range(1, tentatives + 1):
            try:
                total = ia.synchroniser(items)
            except ia.IAIndisponible as exc:
                self.stderr.write(f"essai {essai}/{tentatives} : service IA indisponible ({exc})")
                if essai < tentatives:
                    time.sleep(delai)
                continue
            self.stdout.write(self.style.SUCCESS(f"service IA synchronisé : {total} questions"))
            return
        raise CommandError(f"service IA injoignable après {tentatives} essais ({settings.IA_URL})")
