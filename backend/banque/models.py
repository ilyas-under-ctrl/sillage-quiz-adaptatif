"""Banque de questions : concours, matières, chapitres et questions (chapitre 6 du CDC)."""

from django.conf import settings
from django.db import models


class Matiere(models.Model):
    code = models.CharField(max_length=20, primary_key=True)  # mathematiques, physique, chimie
    nom = models.CharField(max_length=60)

    def __str__(self) -> str:
        return self.nom


class Chapitre(models.Model):
    code = models.CharField(max_length=4, primary_key=True)  # M01, P03, C02…
    nom = models.CharField(max_length=120)
    matiere = models.ForeignKey(Matiere, on_delete=models.PROTECT, related_name="chapitres")
    ajout = models.BooleanField(default=False, help_text="Ajouté pendant l'extraction, à valider")

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return f"{self.code} — {self.nom}"


class Question(models.Model):
    class Concours(models.TextChoices):
        ENSA = "ENSA"
        ENSAM = "ENSAM"

    class Type(models.TextChoices):
        QCM = "qcm", "QCM"
        REPONSE_COURTE = "reponse_courte", "Réponse courte"

    class Statut(models.TextChoices):
        BROUILLON = "brouillon", "Brouillon"
        A_VALIDER = "a_valider", "À valider"
        VALIDE = "valide", "Validée"
        REJETE = "rejete", "Rejetée"

    class Origine(models.TextChoices):
        ANNALE = "annale", "Annale"
        VARIANTE = "variante", "Variante"

    cle = models.CharField(max_length=60, unique=True, help_text="Identifiant du fichier source, ex. ensa-2025-maths-q02")
    concours = models.CharField(max_length=5, choices=Concours.choices)
    matiere = models.ForeignKey(Matiere, on_delete=models.PROTECT, related_name="questions")
    chapitre = models.ForeignKey(Chapitre, on_delete=models.PROTECT, related_name="questions")
    annee = models.PositiveSmallIntegerField(null=True, blank=True)
    filiere = models.CharField(max_length=4, blank=True)
    origine = models.CharField(max_length=8, choices=Origine.choices, default=Origine.ANNALE)
    type = models.CharField(max_length=16, choices=Type.choices, default=Type.QCM)

    source_fichier = models.CharField(max_length=120, blank=True)
    source_page = models.PositiveSmallIntegerField(null=True, blank=True)
    question_originale = models.CharField(max_length=120, blank=True)
    groupe = models.CharField(max_length=60, blank=True)
    contexte = models.TextField(blank=True)
    depend_de = models.CharField(max_length=60, blank=True)

    enonce = models.TextField()
    options = models.JSONField(default=list, blank=True)
    bonne_reponse = models.PositiveSmallIntegerField(null=True, blank=True)
    reponse = models.TextField(blank=True, help_text="Réponse attendue d'une réponse courte (LaTeX)")
    reponse_numerique = models.FloatField(null=True, blank=True)
    tolerance = models.FloatField(default=0.01)
    unite = models.CharField(max_length=60, blank=True)
    reponse_corrige = models.TextField(blank=True, help_text="Réponse du corrigé publié quand elle est fausse")
    provenance_reponse = models.CharField(max_length=10, blank=True)
    explication = models.TextField(blank=True)

    class Verification(models.TextChoices):
        AUCUNE = "", "Non vérifiée"
        ACCORD = "accord", "Résolution indépendante d'accord"
        DESACCORD = "desaccord", "Résolution indépendante en désaccord"
        INCERTAIN = "incertain", "Résolution indépendante incertaine"

    # Correction détaillée rédigée sans voir la réponse stockée (pipeline/rediger_solutions.py).
    solution = models.TextField(blank=True, help_text="Correction détaillée (Markdown + LaTeX)")
    solution_reponse = models.TextField(blank=True, help_text="Réponse trouvée par la résolution indépendante")
    verification_solution = models.CharField(max_length=10, choices=Verification.choices, blank=True, default="")
    # Diagnostic des mauvaises options (pipeline/diagnostiquer_distracteurs.py), par indice d'option :
    # {"2": {"erreur": ..., "categorie": ..., "retour": ..., "plausible": ...}}. Signal machine.
    diagnostics_options = models.JSONField(default=dict, blank=True)

    figure = models.CharField(max_length=160, blank=True, help_text="Chemin relatif dans data/figures")
    figure_page = models.CharField(max_length=200, blank=True, help_text="Page source de la figure")
    figure_bbox = models.JSONField(null=True, blank=True)
    figure_description = models.TextField(blank=True)

    # Paramètres IRT (Rasch : a = 1, c = 1 / nombre d'options, 0 pour une réponse courte).
    difficulte_estimee = models.PositiveSmallIntegerField(default=3)
    a = models.FloatField(default=1.0)
    b = models.FloatField(default=0.0)
    c = models.FloatField(default=0.25)
    confiance_calibration = models.FloatField(default=0.0, help_text="Part de l'incertitude levée par les réponses (0 à 1)")
    nb_reponses = models.PositiveIntegerField(default=0)
    # Apprentissage en ligne de b (docs/demarrage_froid.md, « Dans le produit »). b ci-dessus reste la
    # difficulté de référence (annotation, ou calibration par lots) : c'est l'a priori de l'apprentissage
    # en ligne, jamais écrasé par lui ; les politiques de mesure et /estimation n'utilisent qu'elle.
    b_en_ligne = models.FloatField(null=True, blank=True,
                                   help_text="b apprise après chaque réponse d'entraînement comptée ; vide = rien appris")
    b_a_priori_en_ligne = models.FloatField(null=True, blank=True,
                                            help_text="b de référence prise pour a priori au dernier calcul de b_en_ligne")
    nb_maj_en_ligne = models.PositiveIntegerField(default=0, help_text="Réponses comptées dans b_en_ligne")
    en_ligne_depuis = models.DateTimeField(null=True, blank=True,
                                           help_text="Seules les réponses postérieures comptent (remise à zéro, calibration)")
    nb_reponses_calibrees = models.PositiveIntegerField(default=0,
                                                        help_text="Réponses absorbées par la dernière calibration par lots")

    # Pipeline d'extraction et de classement.
    confiance_extraction = models.FloatField(null=True, blank=True)
    chapitre_suggere = models.ForeignKey(
        Chapitre, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    confiance_classement = models.FloatField(null=True, blank=True)
    doublon_de = models.CharField(max_length=60, blank=True)

    forme = models.CharField(max_length=1, blank=True, help_text="A ou B : test diagnostique à forme fixe")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.A_VALIDER)
    annotateur = models.CharField(max_length=40, blank=True)
    notes = models.TextField(blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["concours", "annee", "cle"]
        indexes = [
            models.Index(fields=["matiere", "statut"]),
            models.Index(fields=["concours", "annee"]),
        ]

    def __str__(self) -> str:
        return self.cle

    @property
    def utilisable(self) -> bool:
        """Une question rejetée n'est jamais proposée ; une question dépendante non plus."""
        return self.statut != self.Statut.REJETE and not self.depend_de

    @property
    def priorite_validation(self) -> float:
        """Plus la valeur est basse, plus la question doit être relue tôt."""
        score = min(self.confiance_extraction if self.confiance_extraction is not None else 0.5, 1.0)
        if self.reponse_corrige:
            score -= 1.0  # désaccord avec le corrigé publié
        if self.chapitre_suggere_id and self.chapitre_suggere_id != self.chapitre_id:
            score -= 0.3  # le classement automatique propose un autre chapitre
        if self.provenance_reponse == "modele":
            score -= 0.1
        if self.verification_solution == self.Verification.DESACCORD:
            score -= 0.8  # une résolution indépendante trouve une autre réponse
        return score


class Signalement(models.Model):
    """Question signalée comme erronée par un candidat (F-29)."""

    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="signalements")
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    message = models.TextField()
    cree_le = models.DateTimeField(auto_now_add=True)
    traite = models.BooleanField(default=False)

    class Meta:
        ordering = ["-cree_le"]
