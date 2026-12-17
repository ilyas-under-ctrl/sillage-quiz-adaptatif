"""Déroulement d'une session de quiz : choix des candidates, appel au moteur, correction.

Les règles qui dépendent du métier restent ici (et non dans le microservice IA) :

- portée d'une matière : « physique-chimie » regroupe les questions de physique
  et de chimie (une seule épreuve à l'ENSA) ;
- les questions des formes A et B sont réservées aux tests diagnostiques et
  exclues de l'entraînement (CDC, section 1.4) ;
- une question rejetée, dépendante d'une autre ou marquée doublon n'est jamais
  proposée ;
- les questions « à valider » sont proposées tant que QUIZ_QUESTIONS_A_VALIDER
  est vrai (démonstration) ; en production, seules les questions validées le sont ;
- une question dont la figure recadrée est absente du disque (images des annales
  hors dépôt, pas encore régénérées) n'est pas proposée : sans le schéma, elle
  est insoluble. QUIZ_FIGURES_ABSENTES=garder désactive ce filtre.
"""

from __future__ import annotations

import os

from django.conf import settings
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from banque.models import Question

from . import difficultes, ia
from .correction import Resultat, corriger, points_bareme
from .models import ProfilNiveau, Reponse, Session

PORTEES = {"mathematiques": ["mathematiques"], "physique-chimie": ["physique", "chimie"],
           "physique": ["physique"], "chimie": ["chimie"]}
NB_MAX = {Session.Mode.ADAPTATIF: 30, Session.Mode.DIAGNOSTIC: 20, Session.Mode.LECON: 8}
NB_MAX_REVISION = 10
# Politique du moteur IA pour chaque mode (les autres modes portent le nom de leur politique).
POLITIQUES = {Session.Mode.LECON: "entrainement", Session.Mode.REVISION: "aleatoire",
              Session.Mode.CONCOURS_BLANC: "diagnostic"}
INCLURE_A_VALIDER = os.environ.get("QUIZ_QUESTIONS_A_VALIDER", "1") == "1"
EXCLURE_FIGURES_ABSENTES = os.environ.get("QUIZ_FIGURES_ABSENTES", "exclure") != "garder"


def figures_disponibles() -> set[str]:
    """Chemins (relatifs à FIGURES_DIR) des figures recadrées présentes sur le disque.

    Relu à chaque appel (quelques centaines de fichiers au plus) : des figures
    régénérées sont prises en compte sans redémarrer l'API.
    """
    base = settings.FIGURES_DIR
    if not base.is_dir():
        return set()
    return {f.relative_to(base).as_posix() for f in base.rglob("*.png")}


def matieres_de(portee: str) -> list[str]:
    return PORTEES.get(portee, [portee])


def avec_figure_disponible(qs: QuerySet[Question]) -> QuerySet[Question]:
    """Retire les questions dont la figure recadrée manque sur le disque (sauf QUIZ_FIGURES_ABSENTES=garder)."""
    if not EXCLURE_FIGURES_ABSENTES:
        return qs
    return qs.filter(Q(figure="") | Q(figure__in=figures_disponibles()))


def questions_utilisables(portee: str, concours: str = "") -> QuerySet[Question]:
    statuts = [Question.Statut.VALIDE] + ([Question.Statut.A_VALIDER] if INCLURE_A_VALIDER else [])
    qs = Question.objects.filter(matiere_id__in=matieres_de(portee), statut__in=statuts, depend_de="", doublon_de="")
    qs = avec_figure_disponible(qs)
    if concours:
        qs = qs.filter(concours=concours)
    return qs


def candidates(session: Session) -> list[str]:
    from progression import services as progression

    if session.mode == Session.Mode.CONCOURS_BLANC:
        # Toutes les questions utilisables du sujet, dans l'ordre de l'épreuve (formes A/B comprises).
        sujet = progression.catalogue_annales().get(session.sujet)
        return sujet["cles"] if sujet else []
    if session.mode == Session.Mode.REVISION:
        portee = None if session.sujet == "toutes" else session.matiere_id
        return [c.question.cle for c in progression.cartes_dues(session.utilisateur, portee)[:NB_MAX_REVISION]]
    qs = questions_utilisables(session.matiere_id, session.concours)
    if session.mode == Session.Mode.DIAGNOSTIC:
        return list(qs.filter(forme=session.forme).order_by("cle").values_list("cle", flat=True))
    qs = qs.filter(forme="")
    if session.mode in (Session.Mode.CHAPITRE, Session.Mode.LECON) and session.chapitre_id:
        qs = qs.filter(chapitre_id=session.chapitre_id)
    return list(qs.values_list("cle", flat=True))


def diagnostics_faits(utilisateur, portee: str) -> QuerySet[Session]:
    """Diagnostics menés à leur terme. Un diagnostic abandonné ne compte pas : la forme reste à faire."""
    return Session.objects.filter(utilisateur=utilisateur, matiere_id=portee, mode=Session.Mode.DIAGNOSTIC,
                                  termine=True, abandonnee=False)


def forme_diagnostic(utilisateur, portee: str) -> str | None:
    """Forme du prochain diagnostic : la première est contrebalancée, la seconde est l'autre.

    Renvoie None si la matière n'a pas encore de formes (banque trop petite) ou si
    les deux diagnostics sont faits.
    """
    if not Question.objects.filter(matiere_id__in=matieres_de(portee)).exclude(forme="").exists():
        return None
    faites = set(diagnostics_faits(utilisateur, portee).values_list("forme", flat=True))
    if not faites:
        return "A" if utilisateur.pk % 2 == 0 else "B"
    restantes = {"A", "B"} - faites
    return min(restantes) if restantes else None


def historique(session: Session) -> tuple[list[str], list[float | None]]:
    reponses = list(session.reponses.select_related("question").order_by("ordre"))
    return [r.question.cle for r in reponses], [None if r.correcte is None else float(r.correcte) for r in reponses]


# Politiques qui tiennent compte de l'état de l'apprenant (docs/modele_apprenant.md). Les mesures
# (diagnostic, adaptatif, concours blanc) et les baselines restent indépendantes de l'historique.
POLITIQUES_A_PRIORI = {"entrainement", "entrainement_multi", "entrainement_chapitre"}


def a_priori_de(session: Session) -> dict | None:
    """État de l'apprenant tiré des sessions PRÉCÉDENTES (la session en cours n'est pas comptée deux fois).

    Une portée à plusieurs matières (physique-chimie) fusionne les chapitres ; le niveau global
    retenu est celui de la matière la plus pratiquée. None si aucun historique ou service absent.
    """
    reponses = (Reponse.objects.filter(session__utilisateur=session.utilisateur)
                .exclude(session=session).exclude(correcte__isnull=True, auto_evaluee=True)
                .filter(question__matiere_id__in=matieres_de(session.matiere_id))
                .values_list("question__cle", "question__matiere_id", "correcte", "cree_le"))
    par_matiere: dict[str, list[dict]] = {}
    for cle, matiere, correcte, date in reponses:
        par_matiere.setdefault(matiere, []).append(
            {"cle": cle, "note": None if correcte is None else float(correcte), "horodatage": date.isoformat()})
    if not par_matiere:
        return None
    globale, n_max, chapitres = None, -1, {}
    for matiere, historique in par_matiere.items():
        etat = ia.etat_apprenant(historique, matiere)
        if not etat:
            return None
        chapitres.update(etat["a_priori"]["chapitres"])
        if etat["globale"]["n"] > n_max:
            n_max, globale = etat["globale"]["n"], etat["a_priori"]
    return {"theta": globale["theta"], "se": globale["se"], "chapitres": chapitres}


def question_suivante(session: Session) -> dict:
    """Demande au moteur la prochaine question et met la session à jour."""
    cles, notes = historique(session)
    politique = POLITIQUES.get(session.mode, session.mode)
    if politique in POLITIQUES_A_PRIORI and not cles and session.a_priori is None:
        session.a_priori = a_priori_de(session)
        if session.a_priori is not None:
            session.save(update_fields=["a_priori"])
    a_priori = session.a_priori if politique in POLITIQUES_A_PRIORI else None
    candidats = candidates(session)
    # Interrupteur QUIZ_DIFFICULTE_EN_LIGNE : b apprises et politique mélange pour l'entraînement.
    politique, options = difficultes.pour_selection(politique, cles + candidats)
    choix = ia.selection(politique, f"session-{session.pk}", cles, notes, candidats, session.nb_max,
                         a_priori=a_priori, options=options)
    session.theta, session.se = choix["theta"], choix["se"]
    if choix["termine"] or not choix.get("cle"):
        terminer(session)
    else:
        session.question_courante = Question.objects.get(cle=choix["cle"])
        session.save(update_fields=["theta", "se", "question_courante"])
    return choix


@transaction.atomic
def repondre(session: Session, cle: str, saisie: str | None, temps_ms: int | None,
             auto_evaluation: bool | None) -> tuple[Reponse, Resultat]:
    question = Question.objects.get(cle=cle)
    resultat = corriger(question, saisie, auto_evaluation)
    reponse, _ = Reponse.objects.update_or_create(
        session=session, question=question,
        defaults={"reponse_donnee": saisie or "", "correcte": resultat.correcte,
                  "auto_evaluee": resultat.auto_evaluation, "temps_ms": temps_ms},
        create_defaults={"ordre": session.reponses.count() + 1, "reponse_donnee": saisie or "",
                         "correcte": resultat.correcte, "auto_evaluee": resultat.auto_evaluation, "temps_ms": temps_ms,
                         # Niveau servi par la dernière /selection, avant cette réponse (b en ligne).
                         "theta_avant": session.theta},
    )
    # b en ligne : recalculée depuis les réponses comptées, donc une réponse renvoyée ne compte qu'une fois
    # et une auto-évaluation en attente ne compte pas encore (quiz/difficultes.py).
    difficultes.mettre_a_jour(session, question)
    if resultat.correcte is None and resultat.auto_evaluation:
        return reponse, resultat  # le candidat doit encore se juger
    cles, notes = historique(session)
    est = ia.estimation(cles, notes)
    reponse.theta_apres, reponse.se_apres = est["theta"], est["se"]
    reponse.save(update_fields=["theta_apres", "se_apres"])
    question.nb_reponses = question.reponses.count()
    question.save(update_fields=["nb_reponses"])
    from progression import services as progression

    # XP, activité du jour, série, carte de révision, badges : même transaction que la réponse.
    reponse.gain = progression.apres_reponse(session, reponse)
    return reponse, resultat


def terminer(session: Session, abandon: bool = False) -> None:
    """Clôt la session ; le bonus de fin et les badges de fin sont rangés dans session.gain_fin.

    abandon : session arrêtée par l'élève (pas de bonus de fin, sauf un concours blanc rendu).
    """
    from progression import services as progression

    reponses = list(session.reponses.all())
    cles, notes = historique(session)
    est = ia.estimation(cles, notes)
    session.theta, session.se = est["theta"], est["se"]
    session.termine = True
    session.fin = timezone.now()
    session.question_courante = None
    session.abandonnee = abandon
    session.score = round(100 * sum(r.correcte is True for r in reponses) / len(reponses), 1) if reponses else None
    session.score_bareme = sum(points_bareme(r.correcte) for r in reponses)
    session.save()
    session.gain_fin = progression.apres_fin(session, abandon)
    # Une révision mélange des chapitres choisis par les erreurs passées : pas une mesure du niveau.
    # Un diagnostic abandonné n'est pas une mesure non plus (forme incomplète, à refaire).
    mesure = session.mode != Session.Mode.REVISION and not (abandon and session.mode == Session.Mode.DIAGNOSTIC)
    if reponses and mesure:
        ProfilNiveau.objects.create(utilisateur=session.utilisateur, matiere=session.matiere, theta=est["theta"],
                                    se=est["se"], session=session)
        for code, theta in est.get("chapitres", {}).items():
            ProfilNiveau.objects.create(utilisateur=session.utilisateur, matiere=session.matiere, chapitre_id=code,
                                        theta=theta, se=est["se"], session=session)


def items_pour_ia() -> list[dict]:
    """Paramètres IRT de toutes les questions, pour la synchronisation du microservice."""
    return [{"cle": q.cle, "matiere": q.matiere_id, "chapitre": q.chapitre_id, "a": q.a, "b": q.b, "c": q.c}
            for q in Question.objects.exclude(statut=Question.Statut.REJETE).only("cle", "matiere", "chapitre", "a", "b", "c")]
