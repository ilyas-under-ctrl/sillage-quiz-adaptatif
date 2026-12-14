from rest_framework import serializers

from . import pages
from .models import Chapitre, Matiere, Question, Signalement


class ChapitreSerializer(serializers.ModelSerializer):
    matiere = serializers.CharField(source="matiere_id")
    nb_questions = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Chapitre
        fields = ["code", "nom", "matiere", "ajout", "nb_questions"]


class QuestionPubliqueSerializer(serializers.ModelSerializer):
    """Question telle qu'un candidat la voit avant de répondre : sans la réponse."""

    matiere = serializers.CharField(source="matiere_id")
    chapitre = serializers.CharField(source="chapitre_id")
    chapitre_nom = serializers.CharField(source="chapitre.nom")
    figure_url = serializers.SerializerMethodField()

    class Meta:
        model = Question
        fields = [
            "cle", "concours", "annee", "filiere", "matiere", "chapitre", "chapitre_nom", "type",
            "groupe", "contexte", "enonce", "options", "unite", "figure_url", "figure_description",
            "difficulte_estimee", "question_originale", "statut",
        ]

    def get_figure_url(self, obj: Question) -> str | None:
        return f"/media/figures/{obj.figure}" if obj.figure else None

    def to_representation(self, obj: Question) -> dict:
        data = super().to_representation(obj)
        favoris = self._favoris()
        if favoris is not None:
            data["favori"] = obj.cle in favoris
        return data

    def _favoris(self) -> set[str] | None:
        """Clés favorites de l'utilisateur connu (contexte « request » ou « favoris »), lues une fois par réponse."""
        if "favoris" not in self.context:
            requete = self.context.get("request")
            utilisateur = getattr(requete, "user", None)
            if utilisateur is None or not utilisateur.is_authenticated:
                return None
            from progression.models import Favori

            self.context["favoris"] = set(Favori.objects.filter(utilisateur=utilisateur)
                                          .values_list("question__cle", flat=True))
        return self.context["favoris"]


class QuestionCorrigeeSerializer(QuestionPubliqueSerializer):
    """Question avec sa correction, affichée après la réponse."""

    class Meta(QuestionPubliqueSerializer.Meta):
        fields = QuestionPubliqueSerializer.Meta.fields + [
            "bonne_reponse", "reponse", "reponse_numerique", "explication", "provenance_reponse",
        ]


CHAMPS_CORRIGEABLES = [
    "enonce", "contexte", "options", "bonne_reponse", "reponse", "reponse_numerique", "tolerance", "unite",
    "explication", "matiere", "chapitre", "difficulte_estimee", "type", "figure_description",
]


class QuestionValidationSerializer(serializers.ModelSerializer):
    """Toutes les informations utiles au validateur ; les champs corrigeables sont modifiables."""

    matiere = serializers.PrimaryKeyRelatedField(queryset=Matiere.objects.all())
    chapitre = serializers.PrimaryKeyRelatedField(queryset=Chapitre.objects.all())
    chapitre_nom = serializers.CharField(source="chapitre.nom", read_only=True)
    chapitre_suggere = serializers.CharField(source="chapitre_suggere_id", read_only=True)
    figure_url = serializers.SerializerMethodField()
    page_url = serializers.SerializerMethodField()
    priorite = serializers.FloatField(source="priorite_validation", read_only=True)
    difficulte_estimee = serializers.IntegerField(min_value=1, max_value=5, required=False)
    nb_signalements = serializers.IntegerField(read_only=True, required=False)

    CORRIGEABLES = CHAMPS_CORRIGEABLES

    class Meta:
        model = Question
        fields = [
            "id", "cle", "concours", "annee", "filiere", "origine", "type", "matiere", "chapitre", "chapitre_nom",
            "chapitre_suggere", "confiance_classement", "source_fichier", "source_page", "question_originale",
            "groupe", "contexte", "depend_de", "enonce", "options", "bonne_reponse", "reponse", "reponse_numerique",
            "tolerance", "unite", "reponse_corrige", "provenance_reponse", "explication", "figure_url",
            "figure_description", "figure_bbox", "page_url", "difficulte_estimee", "a", "b", "c", "confiance_calibration",
            "nb_reponses", "confiance_extraction", "doublon_de", "forme", "statut", "annotateur", "notes",
            "priorite", "nb_signalements", "modifie_le",
            "solution", "solution_reponse", "verification_solution",
        ]
        read_only_fields = [f for f in fields if f not in CHAMPS_CORRIGEABLES]

    def get_figure_url(self, obj: Question) -> str | None:
        return f"/media/figures/{obj.figure}" if obj.figure else None

    def get_page_url(self, obj: Question) -> str | None:
        """Lien signé et temporaire vers la page source (les scans ne sont pas publics)."""
        if obj.figure_page:
            chemin = obj.figure_page.removeprefix("data/")
            if not chemin.startswith("pages/"):
                return None
            return pages.url_signee(chemin.removeprefix("pages/"))
        if obj.source_fichier and obj.source_page:
            stem = obj.source_fichier.rsplit(".", 1)[0]
            page = 1 if obj.source_fichier.lower().endswith((".jpg", ".jpeg", ".png")) else obj.source_page
            return pages.url_signee(f"{stem}/p{page:02d}.png")
        return None

    def validate(self, attrs):
        type_ = attrs.get("type", getattr(self.instance, "type", Question.Type.QCM))
        options = attrs.get("options", getattr(self.instance, "options", []))
        bonne = attrs.get("bonne_reponse", getattr(self.instance, "bonne_reponse", None))
        if type_ == Question.Type.QCM:
            if not isinstance(options, list) or not 2 <= len(options) <= 6:
                raise serializers.ValidationError({"options": "Un QCM a de 2 à 6 propositions."})
            if bonne is None or not 0 <= bonne < len(options):
                raise serializers.ValidationError({"bonne_reponse": "Indice de la bonne option attendu."})
        chapitre = attrs.get("chapitre", getattr(self.instance, "chapitre", None))
        matiere = attrs.get("matiere", getattr(self.instance, "matiere", None))
        if chapitre and matiere and chapitre.matiere_id != matiere.pk:
            raise serializers.ValidationError({"chapitre": "Ce chapitre n'appartient pas à la matière."})
        return attrs


class SignalementSerializer(serializers.ModelSerializer):
    question = serializers.CharField(source="question.cle", read_only=True)
    utilisateur = serializers.CharField(source="utilisateur.username", read_only=True)

    class Meta:
        model = Signalement
        fields = ["id", "question", "utilisateur", "message", "cree_le", "traite"]
        read_only_fields = ["id", "question", "utilisateur", "cree_le"]
