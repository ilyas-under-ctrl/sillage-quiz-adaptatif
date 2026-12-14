"""Registre d'erreurs : chaque correction humaine d'une décision du système (F-27)."""

from django.conf import settings
from django.db import models

from banque.models import Question


class CorrectionValidation(models.Model):
    class Decision(models.TextChoices):
        CONFIRME = "confirme", "Confirmée"
        CORRIGE = "corrige", "Corrigée"
        REJETE = "rejete", "Rejetée"

    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="corrections")
    validateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    decision = models.CharField(max_length=10, choices=Decision.choices)
    champ = models.CharField(max_length=40, blank=True, help_text="Champ corrigé, vide pour une confirmation")
    valeur_proposee = models.JSONField(null=True, blank=True)
    valeur_corrigee = models.JSONField(null=True, blank=True)
    confiance = models.FloatField(null=True, blank=True, help_text="Confiance du système au moment de la décision")
    source_decision = models.CharField(
        max_length=20, blank=True, help_text="extraction, classement, calibration, signalement"
    )
    commentaire = models.TextField(blank=True)
    date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date"]


class Audit(models.Model):
    """Campagne d'audit : un échantillon aléatoire stratifié de la banque, relu à l'aveugle.

    `population` fige, à la création, l'effectif de chaque strate dans la banque
    éligible : les taux d'erreur sont repondérés avec ces poids.
    """

    nom = models.CharField(max_length=80)
    graine = models.IntegerField()
    population = models.JSONField(default=dict, help_text="{strate: effectif dans la banque éligible}")
    actif = models.BooleanField(default=True)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-cree_le"]

    def __str__(self) -> str:
        return self.nom


class ElementAudit(models.Model):
    """Question tirée dans une campagne. `instantane` fige les valeurs jugées au tirage."""

    audit = models.ForeignKey(Audit, on_delete=models.CASCADE, related_name="elements")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="+")
    strate = models.CharField(max_length=60, help_text="matière/résolution indépendante, ex. physique/accord")
    ordre = models.PositiveIntegerField()
    double = models.BooleanField(default=False, help_text="Relue par les deux validateurs (accord inter-juges)")
    instantane = models.JSONField(default=dict)

    class Meta:
        ordering = ["audit", "ordre"]
        unique_together = [("audit", "question"), ("audit", "ordre")]


class RevueAudit(models.Model):
    """Relecture d'un élément par un validateur : réponse à l'aveugle, puis verdicts."""

    class Verdict(models.TextChoices):
        OUI = "oui", "Oui"
        NON = "non", "Non"
        INCERTAIN = "incertain", "Incertain"

    element = models.ForeignKey(ElementAudit, on_delete=models.CASCADE, related_name="revues")
    validateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    debut = models.DateTimeField(auto_now_add=True)

    # Étape 1 : réponse du validateur avant de voir la réponse stockée.
    aveugle_le = models.DateTimeField(null=True, blank=True)
    reponse_option = models.PositiveSmallIntegerField(null=True, blank=True)
    reponse_texte = models.TextField(blank=True)
    ne_sait_pas = models.BooleanField(default=False)
    concorde_auto = models.BooleanField(null=True, blank=True, help_text="Correction automatique de la réponse aveugle")

    # Étape 2 : verdicts après révélation.
    concorde = models.BooleanField(null=True, blank=True, help_text="Réponse aveugle = réponse stockée")
    enonce_fidele = models.CharField(max_length=10, choices=Verdict.choices, blank=True)
    reponse_correcte = models.CharField(max_length=10, choices=Verdict.choices, blank=True)
    chapitre_correct = models.CharField(max_length=10, choices=Verdict.choices, blank=True)
    chapitre_corrige = models.CharField(max_length=4, blank=True)
    commentaire = models.TextField(blank=True)
    duree_secondes = models.PositiveIntegerField(null=True, blank=True)
    termine_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["element__ordre"]
        unique_together = [("element", "validateur")]
