"""Banque de questions côté candidat (F-05, F-09, F-29) et fichiers d'images."""

import re
from pathlib import Path

from django.conf import settings
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from quiz import services
from quiz.correction import SaisieInvalide, corriger

from . import pages
from .models import Chapitre, Question, Signalement
from .serializers import ChapitreSerializer, QuestionCorrigeeSerializer, QuestionPubliqueSerializer


@api_view(["GET"])
def chapitres(request):
    qs = Chapitre.objects.annotate(nb_questions=Count("questions", filter=~Q(questions__statut="rejete")))
    if request.query_params.get("matiere"):
        qs = qs.filter(matiere_id__in=services.matieres_de(request.query_params["matiere"]))
    return Response(ChapitreSerializer(qs, many=True).data)


@extend_schema(parameters=[OpenApiParameter(n, str) for n in
                           ("matiere", "concours", "chapitre", "annee", "difficulte", "type", "recherche", "erreurs")])
@api_view(["GET"])
def questions(request):
    """Parcours de la banque, filtrable par concours, matière, chapitre, année et difficulté."""
    p = request.query_params
    qs = services.questions_utilisables(p.get("matiere", "mathematiques"), p.get("concours", "")) \
        if p.get("matiere") else services.avec_figure_disponible(Question.objects.exclude(statut="rejete"))
    if p.get("concours") and not p.get("matiere"):
        qs = qs.filter(concours=p["concours"])
    if p.get("chapitre"):
        qs = qs.filter(chapitre_id=p["chapitre"])
    if p.get("annee"):
        qs = qs.filter(annee=p["annee"])
    if p.get("difficulte"):
        qs = qs.filter(difficulte_estimee=p["difficulte"])
    if p.get("type"):
        qs = qs.filter(type=p["type"])
    if p.get("recherche"):
        qs = qs.filter(Q(enonce__icontains=p["recherche"]) | Q(contexte__icontains=p["recherche"]))
    if p.get("erreurs") in ("1", "true") and request.user.is_authenticated:
        qs = _mes_erreurs(qs, request.user)
    qs = qs.filter(forme="").select_related("chapitre").order_by("-annee", "cle")
    from rest_framework.pagination import PageNumberPagination

    pagination = PageNumberPagination()
    page = pagination.paginate_queryset(qs, request)
    return pagination.get_paginated_response(
        QuestionPubliqueSerializer(page, many=True, context={"request": request}).data)


def _mes_erreurs(qs, utilisateur):
    """« Mes erreurs » : questions dont la dernière réponse de l'élève est fausse ou « je ne sais pas ».

    Une réponse juste ensuite la retire de la liste ; une réponse courte en attente
    d'auto-évaluation ne compte pas encore.
    """
    from quiz.models import Reponse

    reponses = (Reponse.objects.filter(session__utilisateur=utilisateur, question=OuterRef("pk"))
                .exclude(correcte__isnull=True, auto_evaluee=True))
    derniere = reponses.order_by("-cree_le", "-pk").values("correcte")[:1]
    return (qs.annotate(derniere_correcte=Subquery(derniere))
            .filter(Exists(reponses))
            .filter(Q(derniere_correcte=False) | Q(derniere_correcte__isnull=True)))


@api_view(["GET"])
def question(request, cle: str):
    q = get_object_or_404(Question.objects.select_related("chapitre").exclude(statut="rejete"), cle=cle, forme="")
    return Response(QuestionPubliqueSerializer(q, context={"request": request}).data)


@api_view(["POST"])
def essayer(request, cle: str):
    """Répondre à une question hors session (parcours libre de la banque) : renvoie la correction."""
    q = get_object_or_404(Question.objects.exclude(statut="rejete"), cle=cle, forme="")
    try:
        resultat = corriger(q, request.data.get("reponse"), request.data.get("auto_evaluation"))
    except SaisieInvalide as exc:
        return Response({"reponse": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response({"correcte": resultat.correcte, "auto_evaluation_requise": resultat.correcte is None and resultat.auto_evaluation,
                     "message": resultat.message,
                     "question": QuestionCorrigeeSerializer(q, context={"request": request}).data})


@api_view(["GET"])
def similaires(request, cle: str):
    """Exercices proches (plongements), même matière."""
    from quiz.views import _similaires

    get_object_or_404(Question, cle=cle)
    from validation.views import entier

    return Response(_similaires(cle, k=entier(request, "k", 5, maximum=20), requete=request))


@api_view(["POST"])
def signaler(request, cle: str):
    q = get_object_or_404(Question, cle=cle)
    message = str(request.data.get("message", "")).strip()
    if not message:
        return Response({"message": "Décrire le problème."}, status=status.HTTP_400_BAD_REQUEST)
    Signalement.objects.create(question=q, utilisateur=request.user, message=message[:2000])
    return Response({"ok": True}, status=status.HTTP_201_CREATED)


def _fichier(base: Path, chemin: str) -> FileResponse:
    cible = (base / chemin).resolve()
    if not cible.is_relative_to(base.resolve()) or not cible.is_file() or cible.suffix.lower() != ".png":
        raise Http404
    return FileResponse(cible.open("rb"), content_type="image/png")


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def figure(request, chemin: str):
    """Figures recadrées : publiques (elles accompagnent les énoncés)."""
    return _fichier(settings.FIGURES_DIR, chemin)


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def page(request, chemin: str):
    """Pages complètes des annales : réservées aux liens signés émis pour les validateurs.

    La signature est vérifiée avant tout accès au disque ; sans elle, 403.
    """
    if not pages.signature_valide(chemin, request.query_params.get("s")):
        return HttpResponseForbidden("Lien expiré ou invalide.")
    reponse = _fichier(settings.PAGES_DIR, chemin)
    reponse["Cache-Control"] = "private, no-store"
    return reponse


# ------------------------------------------------------------------ fiches de cours
CODE_CHAPITRE = re.compile(r"^[A-Z][0-9]{2}$")


def lire_fiche(texte: str) -> tuple[dict[str, str], str]:
    """Sépare l'en-tête YAML simple (« clé: valeur » par ligne) du corps Markdown.

    Pas de dépendance YAML : l'en-tête des fiches ne contient que des scalaires.
    Tolère un BOM et des fins de ligne Windows.
    """
    texte = texte.removeprefix(chr(0xFEFF)).replace("\r\n", "\n")
    meta: dict[str, str] = {}
    if not texte.startswith("---\n"):
        return meta, texte
    fin = texte.find("\n---", 3)
    if fin == -1:
        return meta, texte
    for ligne in texte[4:fin].split("\n"):
        if ":" not in ligne or ligne.lstrip().startswith("#"):
            continue
        cle, valeur = ligne.split(":", 1)
        valeur = valeur.strip()
        if len(valeur) >= 2 and valeur[0] == valeur[-1] and valeur[0] in "\"'":
            valeur = valeur[1:-1]
        meta[cle.strip()] = valeur
    reste = texte[fin + 4:]
    corps = reste.split("\n", 1)[1] if "\n" in reste else ""
    return meta, corps.lstrip("\n")


@api_view(["GET"])
def fiche(request, code: str):
    """Fiche « L'essentiel » d'un chapitre : data/cours/<code>.md (Markdown + LaTeX, en-tête YAML)."""
    if not CODE_CHAPITRE.match(code):
        raise Http404
    chapitre = get_object_or_404(Chapitre, pk=code)
    chemin = settings.DATA_DIR / "cours" / f"{code}.md"
    if not chemin.is_file():
        raise Http404
    meta, contenu = lire_fiche(chemin.read_text(encoding="utf-8"))
    portee = "mathematiques" if chapitre.matiere_id == "mathematiques" else "physique-chimie"
    return Response({"code": chapitre.code, "nom": chapitre.nom, "matiere": portee,
                     "titre": meta.get("titre") or chapitre.nom, "statut": meta.get("statut", ""),
                     "auteur": meta.get("auteur", ""), "contenu": contenu})
