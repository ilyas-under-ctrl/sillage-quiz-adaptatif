"""Mises à jour de la progression, appelées dans la transaction de la réponse.

- apres_reponse : XP de la réponse, activité du jour, série (gels), carte de
  Leitner, badges. Idempotent : une réponse n'est comptée qu'une fois
  (Reponse.xp non vide), jamais dans une session terminée, jamais tant que
  l'élève doit encore s'auto-évaluer.
- apres_fin : bonus de fin de session et badges de fin.
- gamification : l'objet renvoyé à l'interface après une réponse.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date

from django.conf import settings
from django.db.models import Count, F, Q
from django.utils import timezone

from banque.models import Chapitre, Question
from quiz.models import MODES_EXAMEN, Reponse, Session

from . import regles
from .models import ActiviteJour, CarteRevision, ObtentionBadge, ProfilApprenant

# Réponse enregistrée : tout sauf une réponse symbolique qui attend l'auto-évaluation.
REPONSE_COMPTEE = ~Q(correcte__isnull=True, auto_evaluee=True)
PORTEES = ("mathematiques", "physique-chimie")


def aujourdhui() -> date:
    """Date du jour à Casablanca (settings.TIME_ZONE). Remplacée dans les tests."""
    return timezone.localdate()


@dataclass
class Gain:
    xp: int = 0
    xp_avant: int = 0
    bonus_fin: int = 0
    badges: list[str] = field(default_factory=list)
    objectif_vient_d_etre_atteint: bool = False


# ------------------------------------------------------------------ profil
def profil_de(utilisateur, verrou: bool = False) -> ProfilApprenant:
    qs = ProfilApprenant.objects.select_for_update() if verrou else ProfilApprenant.objects
    jour = aujourdhui()
    profil, _ = qs.get_or_create(utilisateur=utilisateur, defaults={"semaine_gel": regles.lundi(jour)})
    gels, semaine = regles.recharger_gels(profil.gels, profil.semaine_gel, jour)
    if (gels, semaine) != (profil.gels, profil.semaine_gel):
        profil.gels, profil.semaine_gel = gels, semaine
        profil.save(update_fields=["gels", "semaine_gel"])
    return profil


def jours(utilisateur) -> tuple[set[date], set[date]]:
    actifs, geles = set(), set()
    for d, questions, gel in ActiviteJour.objects.filter(utilisateur=utilisateur).values_list("date", "questions", "gel"):
        if questions > 0:
            actifs.add(d)
        elif gel:
            geles.add(d)
    return actifs, geles


def etat_serie(utilisateur, profil: ProfilApprenant) -> dict:
    actifs, geles = jours(utilisateur)
    actuelle, _ = regles.serie(actifs, geles, profil.gels, aujourdhui())
    return {"actuelle": actuelle, "record": max(profil.serie_record, actuelle, regles.plus_longue_serie(actifs, geles)),
            "aujourdhui_fait": aujourdhui() in actifs, "gels": profil.gels}


# ------------------------------------------------------------------ statistiques par chapitre
def stats_chapitres(utilisateur, codes: list[str] | None = None) -> dict[str, dict]:
    """Réponses, bonnes réponses et θ (EAP sur toutes les réponses du chapitre) par chapitre."""
    qs = Reponse.objects.filter(REPONSE_COMPTEE, session__utilisateur=utilisateur)
    if codes is not None:
        qs = qs.filter(question__chapitre_id__in=codes)
    items: dict[str, list] = defaultdict(list)
    for code, correcte, a, b, c in qs.values_list("question__chapitre_id", "correcte", "question__a",
                                                  "question__b", "question__c"):
        items[code].append((a, b, c, 1.0 if correcte is True else 0.0))
    resultat = {}
    for code, liste in items.items():
        theta = regles.theta_eap(liste)
        resultat[code] = {"repondues": len(liste), "justes": int(sum(x for *_, x in liste)),
                          "theta": None if theta is None else round(theta, 2)}
    return resultat


def couronnes_de(stats: dict | None) -> int:
    return regles.couronnes(stats["theta"], stats["repondues"]) if stats else 0


def lecons_terminees(utilisateur) -> Counter:
    """Sessions « leçon » menées à leur terme (non abandonnées, au moins une réponse), par chapitre."""
    qs = (Session.objects.filter(utilisateur=utilisateur, mode=Session.Mode.LECON, termine=True, abandonnee=False)
          .annotate(n=Count("reponses")).filter(n__gte=1).values_list("chapitre_id", flat=True))
    return Counter(qs)


def chapitres_ordonnes(portee: str) -> list[Chapitre]:
    """Ordre du programme : codes M01…, et pour physique-chimie la physique puis la chimie."""
    from quiz.services import matieres_de

    matieres = matieres_de(portee)
    return sorted(Chapitre.objects.filter(matiere_id__in=matieres),
                  key=lambda ch: (matieres.index(ch.matiere_id), ch.code))


def fiche_existe(code: str) -> bool:
    return (settings.DATA_DIR / "cours" / f"{code}.md").is_file()


def unites(utilisateur, portee: str) -> list[dict]:
    from quiz.services import questions_utilisables

    nb = dict(questions_utilisables(portee).filter(forme="").values("chapitre_id").annotate(n=Count("id"))
              .values_list("chapitre_id", "n"))
    stats = stats_chapitres(utilisateur)
    lecons = lecons_terminees(utilisateur)
    resultat, recommandee = [], False
    for ordre, ch in enumerate(chapitres_ordonnes(portee), start=1):
        s = stats.get(ch.code) or {"repondues": 0, "justes": 0, "theta": None}
        n_couronnes = couronnes_de(s)
        unite = {
            "code": ch.code, "nom": ch.nom, "matiere": portee, "ordre": ordre,
            "nb_questions": nb.get(ch.code, 0), "repondues": s["repondues"], "justes": s["justes"],
            "theta": s["theta"], "maitrise": regles.maitrise(s["theta"]) if s["repondues"] else None,
            "couronnes": n_couronnes,
            "lecons_terminees": min(regles.LECONS_PAR_UNITE, lecons.get(ch.code, 0)),
            "lecons_total": regles.LECONS_PAR_UNITE,
            "statut": regles.statut_unite(s["repondues"], n_couronnes),
            "recommandee": False, "fiche": fiche_existe(ch.code),
        }
        if not recommandee and unite["nb_questions"] >= 3 and n_couronnes < 3:
            unite["recommandee"] = recommandee = True
        resultat.append(unite)
    return resultat


def recommandation(utilisateur) -> dict | None:
    """Unité recommandée : d'abord dans la matière de la dernière session, puis dans l'autre."""
    derniere = Session.objects.filter(utilisateur=utilisateur).values_list("matiere_id", flat=True).first()
    ordre = sorted(PORTEES, key=lambda p: p != regles.portee_de(derniere)) if derniere else list(PORTEES)
    for portee in ordre:
        for u in unites(utilisateur, portee):
            if u["recommandee"]:
                return {"matiere": portee, "chapitre": u["code"], "nom": u["nom"],
                        "lecon": min(regles.LECONS_PAR_UNITE, u["lecons_terminees"] + 1)}
    return None


# ------------------------------------------------------------------ révisions
def cartes_dues(utilisateur, portee: str | None = None):
    """Cartes à revoir aujourd'hui, sur des questions encore utilisables, les plus en retard d'abord."""
    from quiz.services import questions_utilisables

    portees = [portee] if portee else list(PORTEES)
    utilisables = Question.objects.none()
    for p in portees:
        utilisables = utilisables | questions_utilisables(p)
    return (CarteRevision.objects.filter(utilisateur=utilisateur, prochaine__lte=aujourdhui(),
                                         question__in=utilisables.filter(forme=""))
            .select_related("question").order_by("prochaine", "boite", "id"))


def noter_carte(utilisateur, question: Question, correcte: bool | None) -> None:
    if question.forme:  # questions des tests diagnostiques : jamais en révision
        return
    jour = aujourdhui()
    carte = CarteRevision.objects.select_for_update().filter(utilisateur=utilisateur, question=question).first()
    if correcte is True:
        if carte is None:
            return  # juste du premier coup : pas de carte
        carte.boite = min(5, carte.boite + 1)
    else:
        carte = carte or CarteRevision(utilisateur=utilisateur, question=question)
        carte.boite = 1
    carte.prochaine = regles.prochaine_revision(carte.boite, jour)
    carte.vues += 1
    carte.derniere_correcte = correcte
    carte.save()


# ------------------------------------------------------------------ badges
def progression_badges(utilisateur, profil: ProfilApprenant, chapitres: list[str] | None = None) -> dict[str, int]:
    """Valeur actuelle de chaque critère de badge (chapitres : limite le calcul des couronnes)."""
    reponses = Reponse.objects.filter(REPONSE_COMPTEE, session__utilisateur=utilisateur).count()
    serie = etat_serie(utilisateur, profil)["actuelle"]
    lecons = Session.objects.filter(utilisateur=utilisateur, mode=Session.Mode.LECON, termine=True, abandonnee=False)
    sans_faute = lecons.annotate(n=Count("reponses"), j=Count("reponses", filter=Q(reponses__correcte=True))) \
        .filter(n__gte=5, j=F("n")).exists()
    stats = stats_chapitres(utilisateur, chapitres)
    return {
        "premier_pas": reponses,
        "premiere_lecon": sum(lecons_terminees(utilisateur).values()),
        "serie_3": serie, "serie_7": serie, "serie_30": serie,
        "cent_questions": reponses,
        "sans_faute": int(sans_faute),
        "objectif_7": ActiviteJour.objects.filter(utilisateur=utilisateur, objectif_atteint=True).count(),
        "chapitre_maitrise": max((couronnes_de(s) for s in stats.values()), default=0),
        "concours_blanc": Session.objects.filter(utilisateur=utilisateur, mode=Session.Mode.CONCOURS_BLANC,
                                                 termine=True, score__isnull=False).count(),
        "revision_10": CarteRevision.objects.filter(utilisateur=utilisateur, boite=5).count(),
    }


def attribuer_badges(utilisateur, profil: ProfilApprenant, chapitres: list[str] | None = None) -> list[str]:
    deja = set(ObtentionBadge.objects.filter(utilisateur=utilisateur).values_list("code", flat=True))
    if len(deja) == len(regles.BADGES):
        return []
    valeurs = progression_badges(utilisateur, profil, chapitres)
    nouveaux = []
    for code, _nom, _desc, _icone, cible in regles.BADGES:
        if code not in deja and valeurs[code] >= cible:
            ObtentionBadge.objects.create(utilisateur=utilisateur, code=code, date=aujourdhui())
            nouveaux.append(code)
    return nouveaux


# ------------------------------------------------------------------ crochets de la session
def _ajouter_xp(profil: ProfilApprenant, session: Session, activite: ActiviteJour, xp: int, gain: Gain) -> None:
    profil.xp_total += xp
    session.xp += xp
    activite.xp += xp
    if not activite.objectif_atteint and activite.xp >= profil.objectif_xp_jour:
        activite.objectif_atteint = True
        gain.objectif_vient_d_etre_atteint = True


def apres_reponse(session: Session, reponse: Reponse) -> Gain | None:
    """Compte une réponse corrigée (à appeler dans la transaction de la réponse).

    Pendant une épreuve (concours blanc, diagnostic en cours), rien n'est compté : les XP
    dépendent de la justesse et l'en-tête les affiche, la carte de révision aussi. Les
    réponses sont comptées d'un coup au rendu de la copie (apres_fin).
    """
    if session.termine or reponse.xp is not None or (reponse.correcte is None and reponse.auto_evaluee):
        return None
    if session.correction_masquee:
        return None
    return _compter_reponse(session, reponse)


def _compter_reponse(session: Session, reponse: Reponse) -> Gain:
    """XP, activité du jour, série, carte de révision et badges d'une réponse."""
    utilisateur = session.utilisateur
    profil = profil_de(utilisateur, verrou=True)
    jour = aujourdhui()
    gain = Gain(xp_avant=profil.xp_total)
    question = reponse.question

    gain.xp = regles.xp_reponse(reponse.correcte, question.difficulte_estimee)
    reponse.xp = gain.xp
    reponse.save(update_fields=["xp"])

    activite, _ = ActiviteJour.objects.select_for_update().get_or_create(utilisateur=utilisateur, date=jour)
    activite.questions += 1
    activite.justes += reponse.correcte is True
    activite.temps_ms += reponse.temps_ms or 0
    activite.gel = False
    _ajouter_xp(profil, session, activite, gain.xp, gain)
    activite.save()
    session.save(update_fields=["xp"])

    # Série : les jours manqués que les gels peuvent combler sont gelés maintenant.
    actifs, geles = jours(utilisateur)
    actuelle, a_geler = regles.serie(actifs, geles, profil.gels, jour)
    for d in a_geler:
        ActiviteJour.objects.update_or_create(utilisateur=utilisateur, date=d, defaults={"gel": True})
    profil.gels -= len(a_geler)
    profil.serie_record = max(profil.serie_record, actuelle)
    profil.save()

    noter_carte(utilisateur, question, reponse.correcte)
    gain.badges = attribuer_badges(utilisateur, profil, [question.chapitre_id])
    return gain


def _compter_epreuve(session: Session) -> Gain | None:
    """Épreuve rendue : compte maintenant les réponses tenues secrètes pendant l'épreuve.

    Un diagnostic abandonné reste secret (il ne compte pas) : rien n'est compté.
    """
    if session.mode not in MODES_EXAMEN or session.correction_masquee:
        return None
    en_attente = list(session.reponses.filter(REPONSE_COMPTEE, xp__isnull=True)
                      .select_related("question").order_by("ordre"))
    if not en_attente:
        return None
    total = Gain(xp_avant=profil_de(session.utilisateur).xp_total)
    for reponse in en_attente:
        g = _compter_reponse(session, reponse)
        total.xp += g.xp
        total.badges += g.badges
        total.objectif_vient_d_etre_atteint |= g.objectif_vient_d_etre_atteint
    return total


def apres_fin(session: Session, abandon: bool) -> Gain | None:
    """Bonus de fin : session menée à son terme, ou concours blanc rendu ; jamais sans réponse.

    Pour une épreuve, les réponses (XP, cartes, badges) sont aussi comptées ici, au rendu.
    """
    reponses = list(session.reponses.filter(REPONSE_COMPTEE).values_list("correcte", flat=True))
    if not reponses:
        return None
    epreuve = _compter_epreuve(session)
    utilisateur = session.utilisateur
    profil = profil_de(utilisateur, verrou=True)
    gain = epreuve or Gain(xp_avant=profil.xp_total)
    eligible = session.mode == Session.Mode.CONCOURS_BLANC or not abandon
    bonus = regles.bonus_fin(session.mode, len(reponses), sum(r is True for r in reponses)) if eligible else 0
    if bonus:
        activite, _ = ActiviteJour.objects.select_for_update().get_or_create(utilisateur=utilisateur,
                                                                            date=aujourdhui())
        _ajouter_xp(profil, session, activite, bonus, gain)
        activite.save()
        session.save(update_fields=["xp"])
        profil.save(update_fields=["xp_total"])
        gain.xp += bonus
        gain.bonus_fin = bonus
    gain.badges += attribuer_badges(utilisateur, profil, [])
    return gain


def gamification(session: Session, gains: list[Gain | None]) -> dict:
    gains = [g for g in gains if g is not None]
    utilisateur = session.utilisateur
    profil = profil_de(utilisateur)
    activite = ActiviteJour.objects.filter(utilisateur=utilisateur, date=aujourdhui()).first()
    xp_jour = activite.xp if activite else 0
    xp_avant = gains[0].xp_avant if gains else profil.xp_total
    codes = [c for g in gains for c in g.badges]
    return {
        "xp_gagne": sum(g.xp for g in gains),
        "xp_session": session.xp,
        "xp_total": profil.xp_total,
        "niveau": regles.niveau(profil.xp_total),
        "niveau_monte": regles.niveau(profil.xp_total) > regles.niveau(xp_avant),
        "serie": etat_serie(utilisateur, profil)["actuelle"],
        "aujourdhui_xp": xp_jour,
        "objectif": profil.objectif_xp_jour,
        "objectif_atteint": bool(activite and activite.objectif_atteint) or xp_jour >= profil.objectif_xp_jour,
        "objectif_vient_d_etre_atteint": any(g.objectif_vient_d_etre_atteint for g in gains),
        "nouveaux_badges": [{"code": c, "nom": regles.BADGES_PAR_CODE[c][1], "icone": regles.BADGES_PAR_CODE[c][3]}
                            for c in codes],
        "bonus_fin": sum(g.bonus_fin for g in gains),
    }


# ------------------------------------------------------------------ concours blancs
def catalogue_annales() -> dict[str, dict]:
    """Sujets d'annales : préfixe commun des clés, questions utilisables dans l'ordre de l'épreuve.

    Les questions des formes A/B font partie de l'épreuve réelle : elles sont
    incluses dans le concours blanc (sinon un sujet serait amputé).
    """
    from quiz.services import questions_utilisables

    sujets: dict[str, dict] = {}
    for portee in PORTEES:
        for cle, concours, annee in questions_utilisables(portee).values_list("cle", "concours", "annee"):
            sujet = regles.sujet_de(cle)
            if not sujet:
                continue
            s = sujets.setdefault(sujet, {"sujet": sujet, "concours": concours, "annee": annee,
                                          "matiere": portee, "cles": []})
            s["cles"].append(cle)
    for s in sujets.values():
        s["cles"].sort(key=regles.ordre_dans_sujet)
        s["nb_questions"] = len(s["cles"])
        s["duree_minutes"] = regles.duree_officielle(s["concours"], s["annee"], s["matiere"])
    return sujets


def duree_session(session: Session) -> int | None:
    if session.mode != Session.Mode.CONCOURS_BLANC or not session.sujet:
        return None
    q = Question.objects.filter(cle__startswith=f"{session.sujet}-").values("concours", "annee").first()
    if not q:
        return None
    return regles.duree_officielle(q["concours"], q["annee"], regles.portee_de(session.matiere_id))


def meilleures_tentatives(sujet: str) -> dict[int, tuple[int, float]]:
    """Meilleure tentative terminée de chaque élève sur un sujet : (barème, score)."""
    meilleures: dict[int, tuple[int, float]] = {}
    for uid, bareme, score in Session.objects.filter(mode=Session.Mode.CONCOURS_BLANC, sujet=sujet, termine=True,
                                                     score__isnull=False).values_list("utilisateur_id",
                                                                                      "score_bareme", "score"):
        valeur = (bareme or 0, score)
        if uid not in meilleures or valeur > meilleures[uid]:
            meilleures[uid] = valeur
    return meilleures


def classement_session(session: Session) -> dict | None:
    """Rang de l'élève sur ce sujet : meilleure tentative terminée de chaque élève (barème, puis score)."""
    if session.mode != Session.Mode.CONCOURS_BLANC or not session.termine or session.score is None:
        return None
    meilleures = meilleures_tentatives(session.sujet)
    moi = meilleures[session.utilisateur_id]
    autres = [v for uid, v in meilleures.items() if uid != session.utilisateur_id]
    rang = 1 + sum(v > moi for v in autres)
    sur = len(autres) + 1
    percentile = 100 if sur == 1 else round(100 * (sur - rang) / sur)
    return {"rang": rang, "sur": sur, "percentile": percentile}


def historique_chapitre(utilisateur, code: str) -> list[dict]:
    """θ du chapitre à la fin de chaque jour actif : même calcul que l'unité (EAP cumulé sur les réponses)."""
    items, par_jour = [], {}
    for cree_le, correcte, a, b, c in (Reponse.objects.filter(REPONSE_COMPTEE, session__utilisateur=utilisateur,
                                                              question__chapitre_id=code)
                                       .order_by("cree_le", "id")
                                       .values_list("cree_le", "correcte", "question__a", "question__b", "question__c")):
        items.append((a, b, c, 1.0 if correcte is True else 0.0))
        par_jour[timezone.localdate(cree_le).isoformat()] = len(items)
    return [{"date": d, "theta": round(regles.theta_eap(items[:n]), 2)} for d, n in par_jour.items()]
