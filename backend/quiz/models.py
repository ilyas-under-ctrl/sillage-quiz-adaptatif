"""Sessions de quiz, réponses et profils de niveau."""

from django.conf import settings
from django.db import models

from banque.models import Chapitre, Matiere, Question


class Session(models.Model):
    class Mode(models.TextChoices):
        DIAGNOSTIC = "diagnostic", "Test diagnostique (forme fixe)"
        ADAPTATIF = "adaptatif", "Évaluation adaptative"
        ENTRAINEMENT = "entrainement", "Entraînement"
        ALEATOIRE = "aleatoire", "Baseline : aléatoire"
        STAIRCASE = "staircase", "Baseline : staircase"
        CHAPITRE = "chapitre", "Révision d'un chapitre"
        LECON = "lecon", "Leçon"
        REVISION = "revision", "Révisions espacées"
        CONCOURS_BLANC = "concours_blanc", "Concours blanc"

    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sessions")
    mode = models.CharField(max_length=14, choices=Mode.choices)
    matiere = models.ForeignKey(Matiere, on_delete=models.PROTECT)
    concours = models.CharField(max_length=5, blank=True, help_text="Vide = les deux concours")
    chapitre = models.ForeignKey(Chapitre, null=True, blank=True, on_delete=models.SET_NULL)
    forme = models.CharField(max_length=1, blank=True)
    nb_max = models.PositiveSmallIntegerField(default=20)
    debut = models.DateTimeField(auto_now_add=True)
    fin = models.DateTimeField(null=True, blank=True)
    termine = models.BooleanField(default=False)
    question_courante = models.ForeignKey(Question, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    theta = models.FloatField(default=0.0)
    se = models.FloatField(default=1.0)
    score = models.FloatField(null=True, blank=True, help_text="Pourcentage de bonnes réponses")
    score_bareme = models.IntegerField(null=True, blank=True, help_text="Barème officiel +2 / -1 / 0")
    retour_adaptation = models.CharField(max_length=14, blank=True, help_text="trop_facile, adapte, trop_difficile (F-33)")
    sujet = models.CharField(max_length=60, blank=True, default="",
                             help_text="Concours blanc : préfixe des clés, ex. ensa-2025-maths ; révision : « toutes »")
    xp = models.PositiveIntegerField(default=0, help_text="XP gagnés dans la session, bonus compris")
    abandonnee = models.BooleanField(default=False, help_text="Terminée par « abandonner » (pas de bonus de fin, sauf concours blanc rendu)")
    a_priori = models.JSONField(null=True, blank=True,
                                help_text="État de l'apprenant au début de la session (sessions précédentes seulement), "
                                          "envoyé au moteur à chaque sélection d'une session d'entraînement")

    class Meta:
        ordering = ["-debut"]

    @property
    def correction_masquee(self) -> bool:
        """Épreuve en mode examen pas encore rendue : aucune justesse, correction, point ni XP visible.

        Concours blanc ou test diagnostique en cours. Un diagnostic abandonné reste masqué :
        il ne compte pas et sa forme est à refaire, sa correction l'apprendrait à l'élève.
        """
        if self.mode not in MODES_EXAMEN:
            return False
        return not self.termine or (self.mode == Session.Mode.DIAGNOSTIC and self.abandonnee)


# Épreuves passées sans correction (mesure propre) : la correction n'arrive qu'au bilan.
MODES_EXAMEN = (Session.Mode.CONCOURS_BLANC, Session.Mode.DIAGNOSTIC)
# Réponses dont la justesse est encore secrète (même règle que Session.correction_masquee).
REPONSE_MASQUEE = (models.Q(session__mode__in=MODES_EXAMEN, session__termine=False)
                   | models.Q(session__mode=Session.Mode.DIAGNOSTIC, session__abandonnee=True))


class Reponse(models.Model):
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="reponses")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="reponses")
    ordre = models.PositiveSmallIntegerField()
    reponse_donnee = models.TextField(blank=True, help_text="Indice de l'option, texte, ou vide pour « je ne sais pas »")
    correcte = models.BooleanField(null=True, help_text="Vide = « je ne sais pas »")
    auto_evaluee = models.BooleanField(default=False, help_text="Réponse courte non numérique jugée par le candidat")
    temps_ms = models.PositiveIntegerField(null=True, blank=True)
    theta_avant = models.FloatField(null=True, blank=True,
                                    help_text="Niveau estimé avant la réponse (apprentissage en ligne de b)")
    theta_apres = models.FloatField(null=True, blank=True)
    se_apres = models.FloatField(null=True, blank=True)
    xp = models.PositiveSmallIntegerField(null=True, blank=True, help_text="XP attribués ; vide = pas encore comptée")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["session", "ordre"]
        constraints = [models.UniqueConstraint(fields=["session", "question"], name="question_unique_par_session")]


class ProfilNiveau(models.Model):
    """Historique du niveau estimé d'un candidat, par matière et par chapitre (vide = global)."""

    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="niveaux")
    matiere = models.ForeignKey(Matiere, on_delete=models.PROTECT)
    chapitre = models.ForeignKey(Chapitre, null=True, blank=True, on_delete=models.CASCADE)
    theta = models.FloatField()
    se = models.FloatField()
    session = models.ForeignKey(Session, null=True, blank=True, on_delete=models.SET_NULL)
    date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date"]
