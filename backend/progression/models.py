"""Progression de l'élève : profil d'apprentissage, activité quotidienne, badges, révisions, favoris.

Les règles de calcul (XP, niveaux, série, couronnes…) sont dans regles.py ;
les mises à jour liées à une réponse dans services.py. Voir docs/produit_etudiant.md.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone

from banque.models import Question


class ProfilApprenant(models.Model):
    """Réglages et compteurs de l'élève, créé à la première demande."""

    utilisateur = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                       related_name="profil_apprenant")
    objectif_xp_jour = models.PositiveSmallIntegerField(default=50)
    date_concours = models.DateField(null=True, blank=True)
    concours_cible = models.CharField(max_length=5, blank=True, help_text="ENSA, ENSAM ou vide = les deux")
    onboarding_fait = models.BooleanField(default=False)
    xp_total = models.PositiveIntegerField(default=0)
    gels = models.PositiveSmallIntegerField(default=1, help_text="Gels de série disponibles (au plus 2)")
    semaine_gel = models.DateField(null=True, blank=True, help_text="Lundi de la dernière semaine où un gel a été accordé")
    serie_record = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"Profil de {self.utilisateur}"


class ActiviteJour(models.Model):
    """Activité d'un jour (date Africa/Casablanca). Une ligne `gel` comble un jour manqué de la série."""

    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activites")
    date = models.DateField()
    xp = models.PositiveIntegerField(default=0)
    questions = models.PositiveIntegerField(default=0)
    justes = models.PositiveIntegerField(default=0)
    temps_ms = models.PositiveBigIntegerField(default=0)
    objectif_atteint = models.BooleanField(default=False)
    gel = models.BooleanField(default=False, help_text="Jour manqué comblé par un gel")

    class Meta:
        ordering = ["date"]
        constraints = [models.UniqueConstraint(fields=["utilisateur", "date"], name="activite_unique_par_jour")]


class ObtentionBadge(models.Model):
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="badges")
    code = models.CharField(max_length=30)
    date = models.DateField(default=timezone.localdate)

    class Meta:
        ordering = ["date"]
        constraints = [models.UniqueConstraint(fields=["utilisateur", "code"], name="badge_unique_par_utilisateur")]


class CarteRevision(models.Model):
    """Carte de Leitner : une question ratée revient selon sa boîte (1, 2, 4, 8, 16 jours)."""

    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cartes")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="+")
    boite = models.PositiveSmallIntegerField(default=1)
    prochaine = models.DateField()
    vues = models.PositiveIntegerField(default=0)
    derniere_correcte = models.BooleanField(null=True)

    class Meta:
        ordering = ["prochaine", "boite", "id"]
        constraints = [models.UniqueConstraint(fields=["utilisateur", "question"], name="carte_unique_par_question")]
        indexes = [models.Index(fields=["utilisateur", "prochaine"])]


class Favori(models.Model):
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favoris")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="+")
    date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date"]
        constraints = [models.UniqueConstraint(fields=["utilisateur", "question"], name="favori_unique")]
