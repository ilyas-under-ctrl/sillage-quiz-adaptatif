"""Quiz (F-10 à F-17, F-31 à F-33) et tableau de bord (F-18 à F-23)."""

from collections import defaultdict

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from banque.models import Chapitre, Question
from banque.serializers import QuestionCorrigeeSerializer, QuestionPubliqueSerializer
from progression import regles
from progression import services as progression

from . import services
from .correction import SaisieInvalide
from .models import MODES_EXAMEN, REPONSE_MASQUEE, ProfilNiveau, Reponse, Session
from .serializers import (
    NouvelleSessionSerializer,
    RepondreSerializer,
    RetourSerializer,
    SessionDetailSerializer,
    SessionSerializer,
    diagnostic_erreur,
    solution_verifiee,
)


# Politiques témoins de l'expérience (CDC) : réservées aux validateurs et administrateurs.
BASELINES = {Session.Mode.ALEATOIRE, Session.Mode.STAIRCASE}


@extend_schema(request=NouvelleSessionSerializer, responses=SessionSerializer)
@api_view(["GET", "POST"])
def sessions(request):
    """GET : mes sessions. POST : démarre une session et renvoie la première question."""
    if request.method == "GET":
        qs = Session.objects.filter(utilisateur=request.user).select_related("question_courante")[:50]
        return Response(SessionSerializer(qs, many=True, context={"request": request}).data)

    d = NouvelleSessionSerializer(data=request.data)
    d.is_valid(raise_exception=True)
    v = d.validated_data
    mode, sujet = v["mode"], ""
    if mode in BASELINES and not request.user.peut_valider:
        return Response({"detail": "Mode réservé à l'équipe (expérience)."}, status=status.HTTP_403_FORBIDDEN)
    nb_max = v.get("nb_max") or services.NB_MAX.get(mode, 15)
    if mode == Session.Mode.CONCOURS_BLANC:
        if not v["sujet"]:
            return Response({"sujet": "Choisir un sujet d'annale."}, status=status.HTTP_400_BAD_REQUEST)
        annale = progression.catalogue_annales().get(v["sujet"])
        if annale is None:
            return Response({"detail": "Sujet inconnu."}, status=status.HTTP_404_NOT_FOUND)
        sujet, nb_max = annale["sujet"], annale["nb_questions"]
        v.update(matiere=annale["matiere"], concours=annale["concours"], chapitre="")
    elif not v.get("matiere"):
        return Response({"matiere": "Choisir une matière."}, status=status.HTTP_400_BAD_REQUEST)
    elif v["matiere"] == "toutes" and mode != Session.Mode.REVISION:
        return Response({"matiere": "« toutes » est réservé aux révisions."}, status=status.HTTP_400_BAD_REQUEST)
    if mode == Session.Mode.REVISION:
        portee = None if v["matiere"] == "toutes" else v["matiere"]
        dues = list(progression.cartes_dues(request.user, portee)[:services.NB_MAX_REVISION])
        if not dues:
            return Response({"detail": "Aucune carte à réviser aujourd'hui."}, status=status.HTTP_404_NOT_FOUND)
        if portee is None:
            sujet, v["matiere"] = "toutes", regles.portee_de(dues[0].question.matiere_id)
        nb_max = len(dues)
    if mode == Session.Mode.LECON:
        if not v["chapitre"]:
            return Response({"chapitre": "Choisir un chapitre."}, status=status.HTTP_400_BAD_REQUEST)
        if not Chapitre.objects.filter(pk=v["chapitre"], matiere_id__in=services.matieres_de(v["matiere"])).exists():
            return Response({"chapitre": "Chapitre inconnu dans cette matière."}, status=status.HTTP_400_BAD_REQUEST)
    forme = ""
    if v["mode"] == Session.Mode.DIAGNOSTIC:
        forme = services.forme_diagnostic(request.user, v["matiere"])
        if forme is None:
            if not Question.objects.filter(matiere_id__in=services.matieres_de(v["matiere"])).exclude(forme="").exists():
                return Response({"detail": "Pas encore de test diagnostique pour cette matière."},
                                status=status.HTTP_404_NOT_FOUND)
            return Response({"detail": "Les deux tests diagnostiques de cette matière sont déjà faits."},
                            status=status.HTTP_409_CONFLICT)
    if v["mode"] == Session.Mode.CHAPITRE and not v["chapitre"]:
        return Response({"chapitre": "Choisir un chapitre."}, status=status.HTTP_400_BAD_REQUEST)
    session = Session.objects.create(
        utilisateur=request.user, mode=v["mode"], matiere_id=v["matiere"], concours=v["concours"],
        chapitre_id=v["chapitre"] or None, forme=forme, nb_max=nb_max, sujet=sujet,
    )
    disponibles = services.candidates(session)
    if not disponibles:
        session.delete()
        return Response({"detail": "Aucune question disponible pour ce choix."}, status=status.HTTP_404_NOT_FOUND)
    if len(disponibles) < session.nb_max:
        # La longueur annoncée (barre de progression) suit les questions réellement disponibles.
        session.nb_max = len(disponibles)
        session.save(update_fields=["nb_max"])
    choix = services.question_suivante(session)
    data = SessionSerializer(session, context={"request": request}).data
    data["degrade"] = bool(choix.get("degrade"))
    return Response(data, status=status.HTTP_201_CREATED)


@extend_schema(responses=SessionDetailSerializer)
@api_view(["GET"])
def session_detail(request, pk: int):
    session = get_object_or_404(Session.objects.prefetch_related("reponses__question__chapitre"),
                                pk=pk, utilisateur=request.user)
    return Response(SessionDetailSerializer(session, context={"request": request}).data)


@extend_schema(request=RepondreSerializer)
@api_view(["POST"])
def repondre(request, pk: int):
    """Enregistre la réponse, renvoie la correction et la question suivante (ou le bilan)."""
    try:
        # Réponse, progression (XP, série, révisions, badges) et éventuel bonus de fin : une seule transaction.
        with transaction.atomic():
            session = get_object_or_404(Session.objects.select_for_update(), pk=pk, utilisateur=request.user)
            if session.termine:
                return Response({"detail": "Session terminée."}, status=status.HTTP_409_CONFLICT)
            d = RepondreSerializer(data=request.data)
            d.is_valid(raise_exception=True)
            v = d.validated_data
            if not session.question_courante or session.question_courante.cle != v["cle"]:
                return Response({"detail": "Ce n'est pas la question en cours."}, status=status.HTTP_409_CONFLICT)
            # En épreuve, l'élève ne se juge qu'au bilan (auto-evaluer), après avoir vu la réponse attendue.
            auto = None if session.mode in MODES_EXAMEN else v.get("auto_evaluation")
            reponse, resultat = services.repondre(session, v["cle"], v.get("reponse"), v.get("temps_ms"), auto)
            if resultat.correcte is None and resultat.auto_evaluation and session.mode not in MODES_EXAMEN:
                # Réponse symbolique : on montre la réponse attendue, le candidat se juge.
                # En épreuve (concours blanc, diagnostic), elle reste « à juger » jusqu'au bilan.
                return Response({"correcte": None, "auto_evaluation_requise": True, "message": resultat.message,
                                 "question": QuestionCorrigeeSerializer(reponse.question, context={"request": request}).data,
                                 "solution": solution_verifiee(reponse.question)})
            choix = services.question_suivante(session)
            gamification = progression.gamification(session, [getattr(reponse, "gain", None),
                                                              getattr(session, "gain_fin", None)])
    except SaisieInvalide as exc:
        return Response({"reponse": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    session.refresh_from_db()
    if session.correction_masquee:
        # Épreuve en cours (concours blanc, diagnostic) : ni correction, ni bonne réponse, ni XP
        # gagnés (ils trahiraient la justesse de la réponse). Tout arrive dans le bilan, une fois
        # l'épreuve terminée.
        return Response({
            "correcte": None, "auto_evaluation_requise": False, "message": "", "points": None,
            "question": QuestionPubliqueSerializer(reponse.question, context={"request": request}).data,
            "solution": None, "diagnostic": None, "theta": None, "se": None, "similaires": [],
            "session": SessionSerializer(session, context={"request": request}).data,
            "degrade": bool(choix.get("degrade")), "gamification": None,
        })
    corrigee = QuestionCorrigeeSerializer(reponse.question, context={"request": request}).data
    return Response({
        "correcte": resultat.correcte, "auto_evaluation_requise": False, "message": resultat.message,
        "points": {True: 2, False: -1, None: 0}[resultat.correcte],
        "question": corrigee,
        # Correction détaillée vérifiée : après la réponse ; pour une épreuve, au bilan seulement.
        "solution": None if session.mode in MODES_EXAMEN else solution_verifiee(reponse.question),
        # Pourquoi l'option choisie est fausse (QCM à réponse confirmée seulement).
        "diagnostic": (diagnostic_erreur(reponse.question, reponse.reponse_donnee)
                       if resultat.correcte is False and session.mode not in MODES_EXAMEN else None),
        "theta": reponse.theta_apres, "se": reponse.se_apres,
        "similaires": _similaires(reponse.question.cle, requete=request),
        "session": SessionSerializer(session, context={"request": request}).data,
        "degrade": bool(choix.get("degrade")),
        "gamification": gamification,
    })


@api_view(["POST"])
def auto_evaluer(request, pk: int):
    """Concours blanc ou diagnostic : le candidat juge, après l'épreuve, une réponse symbolique en attente.

    Pendant l'épreuve, la réponse attendue n'est jamais montrée ; une réponse courte non
    numérique qui ne correspond pas exactement reste « à juger » (sans point). Une fois
    l'épreuve terminée, le bilan montre la réponse attendue et l'élève se juge une seule fois.
    Un diagnostic abandonné ne se juge pas : il ne compte pas et sa correction reste cachée.
    """
    correcte = request.data.get("correcte")
    if not isinstance(correcte, bool):
        return Response({"correcte": "true ou false attendu."}, status=status.HTTP_400_BAD_REQUEST)
    with transaction.atomic():
        session = get_object_or_404(Session.objects.select_for_update(), pk=pk, utilisateur=request.user,
                                    mode__in=MODES_EXAMEN)
        if session.correction_masquee:
            return Response({"detail": "Rendre la copie avant de se juger."}, status=status.HTTP_409_CONFLICT)
        reponse = get_object_or_404(session.reponses.select_related("question"), question__cle=request.data.get("cle"),
                                    auto_evaluee=True, correcte__isnull=True)
        reponse.correcte = correcte
        reponse.save(update_fields=["correcte"])
        reponses = list(session.reponses.all())
        session.score = round(100 * sum(r.correcte is True for r in reponses) / len(reponses), 1)
        session.score_bareme = sum({True: 2, False: -1, None: 0}[r.correcte] for r in reponses)
        session.save(update_fields=["score", "score_bareme"])
        progression.noter_carte(request.user, reponse.question, correcte)
    return Response(SessionDetailSerializer(session, context={"request": request}).data)


@extend_schema(request=RetourSerializer)
@api_view(["POST"])
def retour(request, pk: int):
    """Retour du candidat sur l'adaptation (F-33)."""
    session = get_object_or_404(Session, pk=pk, utilisateur=request.user)
    d = RetourSerializer(data=request.data)
    d.is_valid(raise_exception=True)
    session.retour_adaptation = d.validated_data["niveau"]
    session.save(update_fields=["retour_adaptation"])
    return Response({"ok": True})


@api_view(["POST"])
def abandonner(request, pk: int):
    """Arrête la session (pour un concours blanc : rendre la copie, avec le bonus de fin)."""
    with transaction.atomic():
        session = get_object_or_404(Session.objects.select_for_update(), pk=pk, utilisateur=request.user,
                                    termine=False)
        services.terminer(session, abandon=True)
        gamification = progression.gamification(session, [getattr(session, "gain_fin", None)])
    data = SessionSerializer(session, context={"request": request}).data
    data["gamification"] = gamification
    return Response(data)


def _similaires(cle: str, k: int = 3, requete=None) -> list[dict]:
    from banque.serializers import QuestionPubliqueSerializer

    trouves = services.ia.similaires(cle, k=k)
    par_cle = {q.cle: q for q in Question.objects.filter(cle__in=[s["cle"] for s in trouves]).select_related("chapitre")}
    contexte = {"request": requete} if requete is not None else {}
    return [{"score": s["score"], **QuestionPubliqueSerializer(par_cle[s["cle"]], context=contexte).data}
            for s in trouves if s["cle"] in par_cle]


@api_view(["GET"])
def tableau_de_bord(request):
    """Niveau par matière et par chapitre, historique, forces, faiblesses, gain diagnostique."""
    u = request.user
    resultat = {}
    for portee in ("mathematiques", "physique-chimie"):
        niveaux = ProfilNiveau.objects.filter(utilisateur=u, matiere_id=portee)
        global_ = list(niveaux.filter(chapitre__isnull=True).order_by("date").values("date", "theta", "se", "session__mode"))
        chapitres: dict[str, dict] = {}
        for p in niveaux.filter(chapitre__isnull=False).select_related("chapitre").order_by("date"):
            chapitres[p.chapitre_id] = {"code": p.chapitre_id, "nom": p.chapitre.nom, "theta": round(p.theta, 2)}
        # Une épreuve non rendue ne compte pas encore : sa justesse est secrète.
        reponses = (Reponse.objects.filter(session__utilisateur=u, question__matiere_id__in=services.matieres_de(portee))
                    .exclude(REPONSE_MASQUEE))
        stats = reponses.aggregate(n=Count("id"), justes=Count("id", filter=Q(correcte=True)),
                                   sans=Count("id", filter=Q(correcte__isnull=True)), temps=Avg("temps_ms"))
        par_chapitre = defaultdict(lambda: {"n": 0, "justes": 0})
        for code, correcte in reponses.values_list("question__chapitre_id", "correcte"):
            par_chapitre[code]["n"] += 1
            par_chapitre[code]["justes"] += correcte is True
        for code, c in par_chapitre.items():
            chapitres.setdefault(code, {"code": code, "nom": Chapitre.objects.get(pk=code).nom, "theta": None})
            chapitres[code].update(c)
        classes = sorted((c for c in chapitres.values() if c["theta"] is not None), key=lambda c: c["theta"])
        nb_faibles = min(3, (len(classes) + 1) // 2)
        nb_forts = min(3, len(classes) - nb_faibles)
        diag = {s.forme: s for s in services.diagnostics_faits(u, portee)}
        gain = None
        if len(diag) == 2:
            premier, second = sorted(diag.values(), key=lambda s: s.debut)
            if premier.score is not None and second.score is not None:
                hake = (second.score - premier.score) / (100 - premier.score) if premier.score < 100 else None
                gain = {"initial": premier.score, "final": second.score, "gain": round(second.score - premier.score, 1),
                        "hake": round(hake, 3) if hake is not None else None}
        resultat[portee] = {
            "theta": global_[-1]["theta"] if global_ else None,
            "se": global_[-1]["se"] if global_ else None,
            "historique": global_,
            "chapitres": sorted(chapitres.values(), key=lambda c: c["code"]),
            # Disjoints : avec moins de 6 chapitres mesurés, un chapitre n'est jamais à la fois fort et faible.
            "points_faibles": classes[:nb_faibles],
            "points_forts": classes[::-1][:nb_forts],
            "recommandation": classes[0] if classes else None,
            "reponses": stats["n"], "taux_reussite": round(100 * stats["justes"] / stats["n"], 1) if stats["n"] else None,
            "sans_reponse": stats["sans"], "temps_moyen_ms": round(stats["temps"]) if stats["temps"] else None,
            "diagnostic": {"faits": sorted(diag), "prochaine_forme": services.forme_diagnostic(u, portee), "gain": gain},
            # Score attendu au barème officiel sur 20 questions de difficulté moyenne (Rasch, c = 0,25).
            "score_estime": regles.score_estime(global_[-1]["theta"] if global_ else None),
        }
    recentes = SessionSerializer(Session.objects.filter(utilisateur=u)[:8], many=True,
                                 context={"request": request}).data
    return Response({"matieres": resultat, "sessions_recentes": recentes})
