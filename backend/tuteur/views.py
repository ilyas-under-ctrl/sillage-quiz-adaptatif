"""Tuteur IA : « Demander un indice » (avant la réponse) et « Pourquoi ? » (après).

Refus communs : session d'un autre élève → 404 ; concours blanc ou test diagnostique
→ 403 (jamais d'aide pendant une épreuve). Les refus et pannes renvoient {"code", "detail"} et, quand
c'est utile, l'état du quota.
"""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from banque.models import Question
from quiz.models import Reponse, Session

from . import services
from .models import AideQuestion
from .services import LONGUEUR_MAX_MESSAGE, TuteurIndisponible


class IndiceSerializer(serializers.Serializer):
    session = serializers.IntegerField()
    cle = serializers.CharField(max_length=80)
    niveau = serializers.ChoiceField(choices=[1, 2, 3], help_text="1 coup de pouce, 2 méthode, 3 premières étapes")


class ExpliquerSerializer(serializers.Serializer):
    session = serializers.IntegerField()
    cle = serializers.CharField(max_length=80)
    message = serializers.CharField(max_length=LONGUEUR_MAX_MESSAGE, trim_whitespace=True)


def _refus(code: str, detail: str, statut: int, **extra) -> Response:
    return Response({"code": code, "detail": detail, **extra}, status=statut)


def _contexte(request, session_id, cle) -> tuple[Session, Question] | Response:
    session = get_object_or_404(Session, pk=session_id, utilisateur=request.user)
    if session.mode == Session.Mode.CONCOURS_BLANC:
        return _refus("examen", "Le tuteur n'est pas disponible pendant un concours blanc.", status.HTTP_403_FORBIDDEN)
    if session.mode == Session.Mode.DIAGNOSTIC:
        # Le diagnostic mesure le niveau : une aide fausserait la comparaison des deux formes.
        return _refus("examen", "Le tuteur n'est pas disponible pendant un test diagnostique.",
                      status.HTTP_403_FORBIDDEN)
    question = get_object_or_404(Question.objects.select_related("chapitre"), cle=cle)
    return session, question


def _erreur(exc: TuteurIndisponible, utilisateur) -> Response:
    return _refus(exc.code, exc.detail, exc.statut, quota=services.etat_quota(utilisateur))


@extend_schema(parameters=[OpenApiParameter("session", int), OpenApiParameter("cle", str)])
@api_view(["GET"])
def etat(request):
    """Disponibilité du tuteur, quota du jour et aides déjà obtenues sur cette question."""
    try:
        session_id = int(request.query_params.get("session", ""))
    except ValueError:
        return _refus("parametres", "Paramètre « session » attendu.", status.HTTP_400_BAD_REQUEST)
    contexte = _contexte(request, session_id, request.query_params.get("cle", ""))
    if isinstance(contexte, Response):
        return contexte
    session, question = contexte
    refus = services.raison_indisponible(request.user)
    return Response({
        "disponible": refus is None,
        "raison": refus.code if refus else None,
        "detail": refus.detail if refus else None,
        "quota": services.etat_quota(request.user),
        "repondue": services.deja_repondue(session, question),
        "aide": services.donnees_aide(AideQuestion.objects.filter(session=session, question=question).first()),
    })


@extend_schema(request=IndiceSerializer)
@api_view(["POST"])
def indice(request):
    """Indice de niveau 1, 2 puis 3 sur la question en cours, avant d'y répondre."""
    d = IndiceSerializer(data=request.data)
    d.is_valid(raise_exception=True)
    v = d.validated_data
    contexte = _contexte(request, v["session"], v["cle"])
    if isinstance(contexte, Response):
        return contexte
    session, question = contexte
    if services.deja_repondue(session, question):
        return _refus("deja_repondue", "Tu as déjà répondu : demande plutôt « Pourquoi ? ».", status.HTTP_409_CONFLICT)
    if session.termine or session.question_courante_id != question.pk:
        return _refus("pas_en_cours", "Ce n'est pas la question en cours.", status.HTTP_409_CONFLICT)
    try:
        return Response(services.demander_indice(request.user, session, question, int(v["niveau"])))
    except TuteurIndisponible as exc:
        return _erreur(exc, request.user)


@extend_schema(request=ExpliquerSerializer)
@api_view(["POST"])
def expliquer(request):
    """« Pourquoi ? » : explication de la réponse donnée, avec la réponse de l'élève, puis questions de suivi."""
    d = ExpliquerSerializer(data=request.data)
    d.is_valid(raise_exception=True)
    v = d.validated_data
    contexte = _contexte(request, v["session"], v["cle"])
    if isinstance(contexte, Response):
        return contexte
    session, question = contexte
    reponse = Reponse.objects.filter(session=session, question=question).first()
    if reponse is None:
        return _refus("pas_encore_repondue", "Réponds d'abord à la question.", status.HTTP_409_CONFLICT)
    try:
        return Response(services.expliquer(request.user, session, question, reponse, v["message"]))
    except TuteurIndisponible as exc:
        return _erreur(exc, request.user)
