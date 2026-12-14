from django.contrib.auth.models import AbstractUser
from django.db import models


class Utilisateur(AbstractUser):
    """Compte de la plateforme : candidat, validateur ou administrateur (F-04)."""

    class Role(models.TextChoices):
        CANDIDAT = "candidat", "Candidat"
        VALIDATEUR = "validateur", "Validateur"
        ADMIN = "admin", "Administrateur"

    role = models.CharField(max_length=12, choices=Role.choices, default=Role.CANDIDAT)
    concours_vises = models.JSONField(default=list, blank=True, help_text='Ex. ["ENSA", "ENSAM"]')
    filiere = models.CharField(max_length=4, blank=True, help_text="SM, PC, SVT…")
    niveau_declare = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Niveau de départ déclaré, de 1 à 5"
    )
    objectif_score = models.PositiveSmallIntegerField(null=True, blank=True)

    @property
    def peut_valider(self) -> bool:
        return self.role in {self.Role.VALIDATEUR, self.Role.ADMIN} or self.is_staff
