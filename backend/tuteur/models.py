"""Tuteur IA : aides demandées sur une question d'une session, journal des appels au modèle."""

from django.conf import settings
from django.db import models
from django.utils import timezone

from banque.models import Question
from quiz.models import Session


class AideQuestion(models.Model):
    """Aides du tuteur sur une question d'une session.

    Les indices ne sont donnés qu'avant la réponse : une réponse enregistrée pour
    (session, question) alors que `niveau_max` ≥ 1 compte comme « assistée ». Le
    barème et les XP n'en tiennent pas compte ; l'information est seulement gardée.
    """

    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="aides_tuteur")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="+")
    niveau_max = models.PositiveSmallIntegerField(default=0, help_text="Plus haut niveau d'indice obtenu (0 à 3)")
    indices = models.JSONField(default=dict, blank=True, help_text='{"1": {"texte": …, "verifie": bool}}')
    echanges = models.JSONField(default=list, blank=True,
                                help_text="« Pourquoi ? » après la réponse : [{role: eleve|tuteur, texte}]")
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["session", "question"], name="aide_unique_par_question")]


class AppelTuteur(models.Model):
    """Un appel au modèle : jetons, coût calculé depuis `response.usage`, statut. Sert aux quotas et au plafond."""

    class Type(models.TextChoices):
        INDICE = "indice", "Indice"
        EXPLICATION = "explication", "Pourquoi ?"

    class Statut(models.TextChoices):
        EN_COURS = "en_cours", "En cours"
        OK = "ok", "Réussi"
        ERREUR = "erreur", "Échec"

    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="appels_tuteur")
    session = models.ForeignKey(Session, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    question = models.ForeignKey(Question, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    type = models.CharField(max_length=12, choices=Type.choices)
    niveau = models.PositiveSmallIntegerField(null=True, blank=True)
    modele = models.CharField(max_length=60)
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.EN_COURS)
    erreur = models.CharField(max_length=80, blank=True, help_text="Classe de l'erreur ou motif (jamais la clé)")
    tokens_entree = models.PositiveIntegerField(default=0, help_text="Hors cache")
    tokens_sortie = models.PositiveIntegerField(default=0)
    tokens_cache_ecriture = models.PositiveIntegerField(default=0)
    tokens_cache_lecture = models.PositiveIntegerField(default=0)
    cout_usd = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    duree_ms = models.PositiveIntegerField(null=True, blank=True)
    jour = models.DateField(default=timezone.localdate, db_index=True, help_text="Date Africa/Casablanca")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-cree_le"]
        indexes = [models.Index(fields=["utilisateur", "jour"])]
