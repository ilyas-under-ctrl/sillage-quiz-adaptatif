from rest_framework import serializers

from banque.models import Question
from banque.serializers import QuestionCorrigeeSerializer, QuestionPubliqueSerializer

from .models import Reponse, Session


def solution_verifiee(question: Question) -> str | None:
    """Correction détaillée montrable : seulement si une résolution indépendante est d'accord.

    Elle n'est jamais dans les sérialiseurs de la banque : seule la couche quiz l'ajoute,
    une fois la question répondue dans la session (et, en concours blanc, la copie rendue).
    """
    if question.verification_solution == Question.Verification.ACCORD and question.solution.strip():
        return question.solution
    return None


def diagnostic_erreur(question: Question, reponse_donnee: str) -> dict | None:
    """Pourquoi l'option choisie est fausse : l'erreur probable et un retour ciblé.

    Seulement pour un QCM dont la réponse est confirmée par la résolution indépendante
    (sinon l'option « fausse » pourrait être la bonne) et pour une option fausse diagnostiquée.
    """
    if question.type != Question.Type.QCM or question.verification_solution != Question.Verification.ACCORD:
        return None
    try:
        indice = int(str(reponse_donnee).strip())
    except (TypeError, ValueError):
        return None
    if indice == question.bonne_reponse:
        return None
    d = (question.diagnostics_options or {}).get(str(indice))
    if not isinstance(d, dict) or not str(d.get("retour") or "").strip():
        return None
    return {"erreur": d.get("erreur") or "", "categorie": d.get("categorie") or "autre", "retour": d["retour"]}


class NouvelleSessionSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=Session.Mode.choices)
    matiere = serializers.ChoiceField(choices=["mathematiques", "physique-chimie", "physique", "chimie", "toutes"],
                                      required=False, help_text="Déduite du sujet pour un concours blanc ; "
                                                                "« toutes » pour une révision toutes matières")
    concours = serializers.ChoiceField(choices=["", "ENSA", "ENSAM"], required=False, default="")
    chapitre = serializers.CharField(required=False, allow_blank=True, default="")
    nb_max = serializers.IntegerField(required=False, min_value=5, max_value=40)
    sujet = serializers.RegexField(r"^[a-z0-9-]{1,60}$", required=False, allow_blank=True, default="",
                                   help_text="Concours blanc : préfixe des clés, ex. ensa-2025-maths")


class RepondreSerializer(serializers.Serializer):
    cle = serializers.CharField()
    reponse = serializers.CharField(required=False, allow_blank=True, allow_null=True, max_length=200,
                                    help_text="Indice de l'option (QCM), texte (réponse courte), vide = « je ne sais pas »")
    temps_ms = serializers.IntegerField(required=False, min_value=0)
    auto_evaluation = serializers.BooleanField(required=False, allow_null=True, default=None)


class RetourSerializer(serializers.Serializer):
    niveau = serializers.ChoiceField(choices=["trop_facile", "adapte", "trop_difficile"])


class ReponseSerializer(serializers.ModelSerializer):
    question = serializers.SerializerMethodField()
    solution = serializers.SerializerMethodField(help_text="Correction détaillée vérifiée (Markdown + LaTeX) ; "
                                                           "null pendant une épreuve non rendue")
    diagnostic = serializers.SerializerMethodField(help_text="Erreur probable derrière l'option fausse choisie ; "
                                                             "null pendant une épreuve non rendue")

    class Meta:
        model = Reponse
        fields = ["ordre", "question", "reponse_donnee", "correcte", "auto_evaluee", "temps_ms",
                  "theta_apres", "se_apres", "solution", "diagnostic"]

    def to_representation(self, obj: Reponse) -> dict:
        data = super().to_representation(obj)
        if obj.session.correction_masquee:
            # Épreuve non rendue (concours blanc, diagnostic) : ni justesse ni niveau après la réponse.
            data.update(correcte=None, auto_evaluee=None, theta_apres=None, se_apres=None)
        return data

    def get_question(self, obj: Reponse) -> dict:
        """Épreuve non rendue : la question sans sa correction."""
        if obj.session.correction_masquee:
            return QuestionPubliqueSerializer(obj.question, context=self.context).data
        return QuestionCorrigeeSerializer(obj.question, context=self.context).data

    def get_solution(self, obj: Reponse) -> str | None:
        if obj.session.correction_masquee:
            return None
        return solution_verifiee(obj.question)

    def get_diagnostic(self, obj: Reponse) -> dict | None:
        """Erreur probable derrière l'option choisie ; null pendant une épreuve non rendue."""
        if obj.session.correction_masquee or obj.correcte is not False:
            return None
        return diagnostic_erreur(obj.question, obj.reponse_donnee)


class SessionSerializer(serializers.ModelSerializer):
    matiere = serializers.CharField(source="matiere_id")
    chapitre = serializers.CharField(source="chapitre_id", allow_null=True)
    question_courante = QuestionPubliqueSerializer(read_only=True)
    nb_reponses = serializers.SerializerMethodField()
    mode_libelle = serializers.CharField(source="get_mode_display")
    duree_minutes = serializers.SerializerMethodField()

    class Meta:
        model = Session
        fields = ["id", "mode", "mode_libelle", "matiere", "concours", "chapitre", "forme", "nb_max", "debut", "fin",
                  "termine", "theta", "se", "score", "score_bareme", "retour_adaptation", "question_courante",
                  "nb_reponses", "sujet", "duree_minutes", "xp", "abandonnee"]

    def to_representation(self, obj: Session) -> dict:
        data = super().to_representation(obj)
        if obj.correction_masquee:
            # θ, XP et score bougent avec chaque bonne ou mauvaise réponse : rien avant la copie rendue.
            data.update(theta=None, se=None, xp=None, score=None, score_bareme=None)
        return data

    def get_nb_reponses(self, obj: Session) -> int:
        return obj.reponses.count()

    def get_duree_minutes(self, obj: Session) -> int | None:
        from progression.services import duree_session

        return duree_session(obj)


class SessionDetailSerializer(SessionSerializer):
    reponses = ReponseSerializer(many=True, read_only=True)
    classement = serializers.SerializerMethodField(help_text="Concours blanc terminé : rang parmi les meilleures "
                                                             "tentatives de chaque élève ; null sinon")

    class Meta(SessionSerializer.Meta):
        fields = SessionSerializer.Meta.fields + ["reponses", "classement"]

    def get_classement(self, obj: Session) -> dict | None:
        from progression.services import classement_session

        return classement_session(obj)
