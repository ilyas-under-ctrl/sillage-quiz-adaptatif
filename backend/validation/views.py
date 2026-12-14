"""Validation humaine (HITL) : file, corrections, registre d'erreurs, statistiques (F-25 à F-29)."""

from django.db import transaction
from django.db.models import Avg, Count, F, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from banque.models import Question, Signalement
from banque.serializers import QuestionValidationSerializer, SignalementSerializer
from quiz import ia
from quiz.models import Reponse, Session
from quiz.services import items_pour_ia

from .models import CorrectionValidation
from .services import corriger_question


def entier(request, nom: str, defaut: int, maximum: int = 500) -> int:
    """Lit un paramètre entier positif ; une valeur invalide donne une erreur 400."""
    brut = request.query_params.get(nom)
    if brut is None:
        return defaut
    try:
        valeur = int(brut)
    except ValueError:
        raise serializers.ValidationError({nom: "Entier attendu."})
    if not 1 <= valeur <= maximum:
        raise serializers.ValidationError({nom: f"Entre 1 et {maximum}."})
    return valeur


class EstValidateur(permissions.BasePermission):
    message = "Réservé aux validateurs."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.peut_valider)


class DecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["confirme", "rejete"])
    commentaire = serializers.CharField(required=False, allow_blank=True, default="")


class CorrectionSerializer(serializers.ModelSerializer):
    question = serializers.CharField(source="question.cle")
    validateur = serializers.CharField(source="validateur.username")

    class Meta:
        model = CorrectionValidation
        fields = ["id", "question", "validateur", "decision", "champ", "valeur_proposee", "valeur_corrigee",
                  "confiance", "source_decision", "commentaire", "date"]


@api_view(["GET"])
@permission_classes([EstValidateur])
def file(request):
    """Questions à relire, les plus douteuses d'abord."""
    p = request.query_params
    qs = Question.objects.select_related("chapitre").annotate(nb_signalements=Count("signalements", filter=Q(signalements__traite=False)))
    statut = p.get("statut", "a_valider")
    if statut != "tous":
        qs = qs.filter(statut=statut)
    for champ in ("concours", "annee"):
        if p.get(champ):
            qs = qs.filter(**{champ: p[champ]})
    if p.get("matiere"):
        qs = qs.filter(matiere_id=p["matiere"])
    if p.get("filtre") == "desaccord_corrige":
        qs = qs.exclude(reponse_corrige="")
    elif p.get("filtre") == "desaccord_chapitre":
        qs = qs.exclude(chapitre_suggere__isnull=True).exclude(chapitre_suggere=F("chapitre"))
    elif p.get("filtre") == "desaccord_resolution":
        qs = qs.filter(verification_solution="desaccord")
    elif p.get("filtre") == "signalees":
        qs = qs.filter(nb_signalements__gt=0)
    questions = sorted(qs, key=lambda q: (-q.nb_signalements, q.priorite_validation, q.cle))
    limite = entier(request, "limite", 50)
    return Response({"total": len(questions),
                     "questions": QuestionValidationSerializer(questions[:limite], many=True).data})


@extend_schema(request=QuestionValidationSerializer, responses=QuestionValidationSerializer)
@api_view(["GET", "PATCH"])
@permission_classes([EstValidateur])
def question(request, cle: str):
    """GET : tout le détail. PATCH : corrige des champs ; chaque champ modifié entre au registre."""
    q = get_object_or_404(Question.objects.select_related("chapitre").annotate(nb_signalements=Count("signalements")), cle=cle)
    if request.method == "GET":
        return Response(QuestionValidationSerializer(q).data)

    corriger_question(q, request.data, request.user, request.data.get("commentaire", ""))
    return Response(QuestionValidationSerializer(q).data)


@extend_schema(request=DecisionSerializer)
@api_view(["POST"])
@permission_classes([EstValidateur])
def decision(request, cle: str):
    """Confirme (statut « validée ») ou rejette une question."""
    q = get_object_or_404(Question, cle=cle)
    d = DecisionSerializer(data=request.data)
    d.is_valid(raise_exception=True)
    v = d.validated_data
    with transaction.atomic():
        q.statut = Question.Statut.VALIDE if v["decision"] == "confirme" else Question.Statut.REJETE
        q.save(update_fields=["statut"])
        CorrectionValidation.objects.create(
            question=q, validateur=request.user, decision=v["decision"], confiance=q.confiance_extraction,
            source_decision="extraction", commentaire=v["commentaire"],
            valeur_proposee={"statut": "a_valider"}, valeur_corrigee={"statut": q.statut},
        )
        q.signalements.update(traite=True)
    return Response(QuestionValidationSerializer(q).data)


@api_view(["GET"])
@permission_classes([EstValidateur])
def registre(request):
    qs = CorrectionValidation.objects.select_related("question", "validateur")[:200]
    return Response(CorrectionSerializer(qs, many=True).data)


@api_view(["GET"])
@permission_classes([EstValidateur])
def signalements(request):
    qs = Signalement.objects.select_related("question", "utilisateur").filter(traite=False)[:200]
    return Response(SignalementSerializer(qs, many=True).data)


@api_view(["GET"])
@permission_classes([EstValidateur])
def decisions_ia(request):
    """Journal des décisions temps réel du microservice IA (contrôle a posteriori)."""
    return Response(ia.decisions(entier(request, "limite", 100)))


@api_view(["GET"])
@permission_classes([EstValidateur])
def statistiques(request):
    """Vue d'ensemble pour l'administrateur et le rapport (F-23)."""
    qs = Question.objects.all()
    par = lambda champ: dict(qs.values_list(champ).annotate(n=Count("id")).order_by())  # noqa: E731
    corrections = CorrectionValidation.objects.all()
    decisions_qs = corrections.filter(decision__in=["confirme", "corrige", "rejete"])
    relues = decisions_qs.values("question").distinct().count()
    corrigees = corrections.filter(decision="corrige").values("question").distinct().count()
    gains = []
    for s in Session.objects.filter(mode="diagnostic", termine=True, abandonnee=False).order_by("utilisateur", "matiere", "debut"):
        gains.append(s)
    par_utilisateur: dict = {}
    for s in gains:
        par_utilisateur.setdefault((s.utilisateur_id, s.matiere_id), []).append(s.score)
    deltas = [v[1] - v[0] for v in par_utilisateur.values() if len(v) >= 2 and None not in v[:2]]
    retours = dict(Session.objects.exclude(retour_adaptation="").values_list("retour_adaptation").annotate(n=Count("id")).order_by())
    problematiques = (Question.objects.annotate(n=Count("reponses"), justes=Count("reponses", filter=Q(reponses__correcte=True)))
                      .filter(n__gte=5).order_by("justes")[:10].values("cle", "n", "justes"))
    return Response({
        "questions": qs.count(), "par_statut": par("statut"), "par_concours": par("concours"),
        "par_matiere": par("matiere"), "par_provenance": par("provenance_reponse"), "par_type": par("type"),
        "desaccords_corrige": qs.exclude(reponse_corrige="").count(),
        "desaccords_chapitre": qs.exclude(chapitre_suggere__isnull=True).exclude(chapitre_suggere=F("chapitre")).count(),
        "doublons": qs.exclude(doublon_de="").count(),
        "resolution_independante": par("verification_solution"),
        "questions_relues": relues, "questions_corrigees": corrigees,
        "taux_correction_humaine": round(corrigees / relues, 3) if relues else None,
        "corrections_par_champ": dict(corrections.filter(decision="corrige").values_list("champ").annotate(n=Count("id")).order_by()),
        "confiance_extraction_moyenne": qs.aggregate(m=Avg("confiance_extraction"))["m"],
        "utilisateurs_actifs": Session.objects.values("utilisateur").distinct().count(),
        "reponses": Reponse.objects.count(),
        "gain_moyen_diagnostic": round(sum(deltas) / len(deltas), 1) if deltas else None,
        "nb_gains": len(deltas),
        "retours_adaptation": retours,
        "questions_problematiques": list(problematiques),
        "signalements_ouverts": Signalement.objects.filter(traite=False).count(),
        "service_ia": ia.sante(),
    })


@api_view(["POST"])
@permission_classes([EstValidateur])
def synchroniser_ia(request):
    """Envoie les paramètres IRT de la banque au microservice IA."""
    try:
        n = ia.synchroniser(items_pour_ia())
    except ia.IAIndisponible as exc:
        return Response({"detail": f"Service IA indisponible : {exc}"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({"items": n})
