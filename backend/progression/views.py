"""API de l'application élève : profil d'apprentissage, parcours, activité, badges, révisions,
annales (concours blancs), classement hebdomadaire et favoris. Contrat : docs/produit_etudiant.md."""

from collections import Counter
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from banque.models import Question
from banque.serializers import QuestionPubliqueSerializer
from quiz.models import REPONSE_MASQUEE, Reponse, Session
from validation.views import entier

from . import regles, services
from .models import ActiviteJour, CarteRevision, Favori, ObtentionBadge, ProfilApprenant

PORTEES = services.PORTEES


class ApprenantSerializer(serializers.Serializer):
    objectif_xp_jour = serializers.ChoiceField(choices=regles.OBJECTIFS, required=False)
    date_concours = serializers.DateField(required=False, allow_null=True)
    concours_cible = serializers.ChoiceField(choices=["", "ENSA", "ENSAM"], required=False)
    onboarding_fait = serializers.BooleanField(required=False)


def _apprenant(utilisateur) -> dict:
    profil = services.profil_de(utilisateur)
    jour = services.aujourdhui()
    activite = ActiviteJour.objects.filter(utilisateur=utilisateur, date=jour).first()
    xp_jour = activite.xp if activite else 0
    n = regles.niveau(profil.xp_total)
    return {
        "objectif_xp_jour": profil.objectif_xp_jour,
        "date_concours": profil.date_concours,
        "jours_avant_concours": max(0, (profil.date_concours - jour).days) if profil.date_concours else None,
        "concours_cible": profil.concours_cible,
        "onboarding_fait": profil.onboarding_fait,
        "xp_total": profil.xp_total,
        "niveau": n,
        "xp_niveau_actuel": regles.xp_du_niveau(n),
        "xp_niveau_suivant": regles.xp_du_niveau(n + 1),
        "serie": services.etat_serie(utilisateur, profil),
        "aujourdhui": {
            "xp": xp_jour, "objectif": profil.objectif_xp_jour,
            "questions": activite.questions if activite else 0, "justes": activite.justes if activite else 0,
            "objectif_atteint": bool(activite and activite.objectif_atteint) or xp_jour >= profil.objectif_xp_jour,
        },
        "revisions_dues": services.cartes_dues(utilisateur).count(),
        "recommandation": services.recommandation(utilisateur),
    }


@extend_schema(request=ApprenantSerializer)
@api_view(["GET", "PATCH"])
def apprenant(request):
    """Profil d'apprentissage : objectif, concours visé, XP, niveau, série, objectif du jour, recommandation."""
    if request.method == "PATCH":
        d = ApprenantSerializer(data=request.data, partial=True)
        d.is_valid(raise_exception=True)
        profil = services.profil_de(request.user)
        for champ, valeur in d.validated_data.items():
            setattr(profil, champ, valeur)
        if d.validated_data:  # seulement ces champs : une réponse concurrente garde son XP et ses gels
            profil.save(update_fields=list(d.validated_data))
    return Response(_apprenant(request.user))


def _portee(matiere: str) -> str:
    if matiere not in PORTEES:
        raise Http404
    return matiere


@api_view(["GET"])
def parcours(request, matiere: str):
    """Chemin d'unités d'une matière (une unité par chapitre, ordre du programme)."""
    portee = _portee(matiere)
    unites = services.unites(request.user, portee)
    avec_questions = [u for u in unites if u["nb_questions"] > 0]
    progression = round(sum(u["couronnes"] for u in avec_questions) / (5 * len(avec_questions)) * 100) \
        if avec_questions else 0
    return Response({"matiere": portee, "progression": progression, "unites": unites})


@api_view(["GET"])
def unite(request, matiere: str, chapitre: str):
    """Une unité, avec les annales du chapitre et l'historique de son niveau."""
    portee = _portee(matiere)
    u = next((x for x in services.unites(request.user, portee) if x["code"] == chapitre), None)
    if u is None:
        raise Http404
    from quiz.services import questions_utilisables

    dernieres: dict[str, bool | None] = {}
    for cle, correcte in (Reponse.objects.filter(services.REPONSE_COMPTEE, session__utilisateur=request.user,
                                                 question__chapitre_id=chapitre)
                          .order_by("cree_le", "id").values_list("question__cle", "correcte")):
        dernieres[cle] = correcte
    annales = [
        {"cle": q.cle, "annee": q.annee, "concours": q.concours, "enonce": q.enonce,
         "difficulte_estimee": q.difficulte_estimee, "repondue": q.cle in dernieres,
         "correcte": dernieres.get(q.cle)}
        for q in questions_utilisables(portee).filter(chapitre_id=chapitre, forme="",
                                                      origine=Question.Origine.ANNALE).order_by("-annee", "cle")
    ]
    return Response({**u, "annales": annales, "historique": services.historique_chapitre(request.user, chapitre)})


@extend_schema(parameters=[OpenApiParameter("jours", int)])
@api_view(["GET"])
def activite(request):
    """Jours actifs des n derniers jours (sans les jours vides ni les jours seulement gelés)."""
    n = entier(request, "jours", 120, maximum=730)
    jour = services.aujourdhui()
    qs = ActiviteJour.objects.filter(utilisateur=request.user, date__gt=jour - timedelta(days=n), date__lte=jour,
                                     questions__gt=0).order_by("date")
    return Response([{"date": a.date, "xp": a.xp, "questions": a.questions, "justes": a.justes,
                      "objectif_atteint": a.objectif_atteint} for a in qs])


@api_view(["GET"])
def badges(request):
    profil = services.profil_de(request.user)
    obtenus = dict(ObtentionBadge.objects.filter(utilisateur=request.user).values_list("code", "date"))
    valeurs = services.progression_badges(request.user, profil)
    return Response([
        {"code": code, "nom": nom, "description": description, "icone": icone, "obtenu": code in obtenus,
         "date": obtenus.get(code), "progression": {"actuel": min(valeurs[code], cible), "cible": cible}}
        for code, nom, description, icone, cible in regles.BADGES
    ])


@api_view(["GET"])
def revisions(request):
    cartes = CarteRevision.objects.filter(utilisateur=request.user)
    dues = list(services.cartes_dues(request.user).values_list("question__matiere_id", flat=True))
    par_boite = Counter(cartes.values_list("boite", flat=True))
    par_matiere = Counter(regles.portee_de(m) for m in dues)
    prochaine = cartes.filter(prochaine__gt=services.aujourdhui()).order_by("prochaine") \
        .values_list("prochaine", flat=True).first()
    return Response({
        "dues": len(dues), "total": cartes.count(),
        "par_boite": {str(b): par_boite.get(b, 0) for b in range(1, 6)},
        "par_matiere": {p: par_matiere.get(p, 0) for p in PORTEES},
        "prochaine_date": prochaine,
    })


@api_view(["GET"])
def annales(request):
    """Catalogue des concours blancs, avec les meilleurs résultats de l'élève."""
    mes = Session.objects.filter(utilisateur=request.user, mode=Session.Mode.CONCOURS_BLANC, termine=True,
                                 score__isnull=False).order_by("debut")
    tentatives: dict[str, list[Session]] = {}
    for s in mes:
        tentatives.setdefault(s.sujet, []).append(s)
    lignes = []
    for s in services.catalogue_annales().values():
        mien = tentatives.get(s["sujet"], [])
        lignes.append({
            "sujet": s["sujet"], "concours": s["concours"], "annee": s["annee"], "matiere": s["matiere"],
            "matiere_libelle": regles.MATIERE_LIBELLES[s["matiere"]], "nb_questions": s["nb_questions"],
            "duree_minutes": s["duree_minutes"],
            "meilleur_score": max((t.score for t in mien), default=None),
            "meilleur_bareme": max((t.score_bareme or 0 for t in mien), default=None),
            "tentatives": len(mien),
            "derniere": timezone.localdate(mien[-1].fin or mien[-1].debut) if mien else None,
        })
    lignes.sort(key=lambda x: (-(x["annee"] or 0), x["concours"], x["sujet"]))
    return Response(lignes)


@extend_schema(parameters=[OpenApiParameter("periode", str)])
@api_view(["GET"])
def erreurs(request):
    """Profil d'erreurs : ce qui revient derrière les options fausses choisies (QCM diagnostiqués).

    Les réponses d'une épreuve non rendue (concours blanc, diagnostic en cours ou abandonné) sont
    exclues : leur justesse est encore secrète.
    """
    from quiz.serializers import diagnostic_erreur

    reponses = (Reponse.objects.filter(session__utilisateur=request.user, correcte=False,
                                       question__type=Question.Type.QCM,
                                       question__verification_solution=Question.Verification.ACCORD)
                .exclude(REPONSE_MASQUEE)
                .select_related("question__chapitre").order_by("-cree_le")[:500])
    categories: dict[str, dict] = {}
    nb_fausses = nb_diagnostiquees = 0
    for r in reponses:
        nb_fausses += 1
        d = diagnostic_erreur(r.question, r.reponse_donnee)
        if not d:
            continue
        nb_diagnostiquees += 1
        c = categories.setdefault(d["categorie"], {"categorie": d["categorie"], "n": 0, "chapitres": Counter(),
                                                   "exemples": []})
        c["n"] += 1
        ch = r.question.chapitre
        if ch:
            c["chapitres"][(ch.code, ch.nom)] += 1
        if len(c["exemples"]) < 3:
            c["exemples"].append({"cle": r.question.cle, "erreur": d["erreur"], "retour": d["retour"],
                                  "chapitre": ch.nom if ch else "", "date": r.cree_le})
    lignes = sorted(categories.values(), key=lambda c: (-c["n"], c["categorie"]))
    for c in lignes:
        c["part"] = round(c["n"] / nb_diagnostiquees, 3)
        c["chapitres"] = [{"code": code, "nom": nom, "n": n} for (code, nom), n in c["chapitres"].most_common(3)]
    return Response({"nb_fausses": nb_fausses, "nb_diagnostiquees": nb_diagnostiquees, "categories": lignes})


@api_view(["GET"])
def classement(request):
    """XP de la semaine (lundi → dimanche, Africa/Casablanca) : 30 premiers, plus ma ligne."""
    periode = request.query_params.get("periode", "semaine")
    if periode != "semaine":
        return Response({"periode": "Seule la période « semaine » existe."}, status=status.HTTP_400_BAD_REQUEST)
    debut = regles.lundi(services.aujourdhui())
    fin = debut + timedelta(days=6)
    totaux = list(ActiviteJour.objects.filter(date__range=(debut, fin)).values("utilisateur")
                  .annotate(xp=Sum("xp")).filter(xp__gt=0).order_by("-xp", "utilisateur"))
    rangs = regles.rangs([t["xp"] for t in totaux])
    moi = next(({"rang": r, "xp": t["xp"]} for r, t in zip(rangs, totaux) if t["utilisateur"] == request.user.pk),
               {"rang": None, "xp": 0})
    retenus = [(r, t) for i, (r, t) in enumerate(zip(rangs, totaux)) if i < 30 or t["utilisateur"] == request.user.pk]
    ids = [t["utilisateur"] for _, t in retenus]
    utilisateurs = get_user_model().objects.in_bulk(ids)
    xp_totaux = dict(ProfilApprenant.objects.filter(utilisateur_id__in=ids).values_list("utilisateur_id", "xp_total"))
    lignes = []
    for r, t in retenus:
        u = utilisateurs[t["utilisateur"]]
        lignes.append({"rang": r, "nom": regles.nom_affiche(u.first_name, u.last_name, u.username), "xp": t["xp"],
                       "niveau": regles.niveau(xp_totaux.get(u.pk, 0)), "moi": u.pk == request.user.pk})
    return Response({"periode": "semaine", "debut": debut, "fin": fin, "moi": moi, "lignes": lignes})


@api_view(["GET", "POST"])
def favoris(request):
    if request.method == "POST":
        cle = str(request.data.get("cle", "")).strip()
        if not cle:
            return Response({"cle": "Clé de question attendue."}, status=status.HTTP_400_BAD_REQUEST)
        question = get_object_or_404(Question.objects.exclude(statut=Question.Statut.REJETE), cle=cle, forme="")
        Favori.objects.get_or_create(utilisateur=request.user, question=question)
        return Response({"cle": cle, "favori": True}, status=status.HTTP_201_CREATED)
    qs = (Question.objects.filter(pk__in=Favori.objects.filter(utilisateur=request.user).values("question"))
          .exclude(statut=Question.Statut.REJETE).select_related("chapitre").order_by("-annee", "cle"))
    return Response(QuestionPubliqueSerializer(qs, many=True, context={"request": request}).data)


@api_view(["DELETE"])
def favori(request, cle: str):
    Favori.objects.filter(utilisateur=request.user, question__cle=cle).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)
