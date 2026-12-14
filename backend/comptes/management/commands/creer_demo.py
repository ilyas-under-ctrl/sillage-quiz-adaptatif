"""Crée les comptes de démonstration.

Les identifiants viennent des variables d'environnement (voir .env.example) :
DEMO_MOT_DE_PASSE pour les trois comptes « candidat », « validateur » et « admin ».
Sans cette variable, la commande refuse de créer les comptes.

Usage : python manage.py creer_demo
"""

import os

from django.core.management.base import BaseCommand, CommandError

from comptes.models import Utilisateur

COMPTES = [
    ("candidat", Utilisateur.Role.CANDIDAT, False, "Candidat de démonstration"),
    ("validateur", Utilisateur.Role.VALIDATEUR, False, "Validateur de démonstration"),
    ("admin", Utilisateur.Role.ADMIN, True, "Administrateur"),
]


class Command(BaseCommand):
    help = "Crée (ou remet à zéro le mot de passe de) les comptes de démonstration"

    def handle(self, *args, **opts):
        mot_de_passe = os.environ.get("DEMO_MOT_DE_PASSE")
        if not mot_de_passe:
            raise CommandError("Définir DEMO_MOT_DE_PASSE (voir .env.example).")
        for nom, role, admin, prenom in COMPTES:
            u, cree = Utilisateur.objects.get_or_create(username=nom, defaults={
                "role": role, "first_name": prenom, "concours_vises": ["ENSA", "ENSAM"], "filiere": "SM"})
            u.role = role
            u.is_staff = u.is_superuser = admin
            u.set_password(mot_de_passe)
            u.save()
            if role != Utilisateur.Role.CANDIDAT:
                from progression.services import profil_de

                profil = profil_de(u)
                profil.onboarding_fait = True
                profil.save(update_fields=["onboarding_fait"])
            self.stdout.write(f"{'créé' if cree else 'mis à jour'} : {nom} ({role})")
