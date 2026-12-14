"""Crée l'élève de démonstration « demo-eleve » et trois semaines d'historique SIMULÉ.

Les réponses sont produites par un élève virtuel, pas par une personne : ce compte
sert à montrer les écrans (accueil, Progrès, parcours, comparaison des deux
diagnostics) et ne doit jamais entrer dans un résultat présenté comme une preuve.

Ce que fait la commande, dans une seule transaction :

1. remet à zéro les données de ce seul compte (sessions, réponses, niveaux,
   activité, badges, cartes, favoris, aides du tuteur, signalements) et recalcule
   `nb_reponses` des questions touchées ; la ligne de l'utilisateur est gardée
   (sa clé primaire décide de la forme du premier diagnostic, A ou B) ;
2. rejoue, à des dates passées, le parcours d'un élève avec les MÊMES fonctions
   que l'application (`quiz.services.question_suivante`, `quiz.services.repondre`,
   donc `progression.services.apres_reponse` / `apres_fin`) : accueil fait,
   diagnostic de maths (première forme), treize leçons et entraînements répartis
   sur trois semaines, des séances de révision des cartes dues, puis le second diagnostic
   (l'autre forme) aujourd'hui. L'horloge de Django (`django.utils.timezone.now`)
   est déplacée pendant le rejeu : séries, cartes de Leitner, badges et dates
   d'activité sont calculés au moment de chaque réponse, comme en vrai ;
3. affiche le mode utilisé et des comptes de contrôle.

Élève virtuel : la règle de dérive de `services/ia/simulation/apprentissage.py`
(`DriftStudent`), réécrite ici en Python pur parce que l'image de l'API n'a ni
NumPy ni le code du microservice. P(juste) = c + (1 − c)·σ(θ_k − b) ; après une
question d'entraînement du chapitre k : θ_k += η·4σ(1 − σ)·(y + λ(1 − y)). Les
niveaux de départ diffèrent d'un chapitre à l'autre (graine fixe).

Service IA : s'il répond, la sélection, l'estimation et l'état de l'apprenant
viennent du moteur (niveaux par chapitre dans le tableau de bord, journal des
décisions alimenté). S'il ne répond pas, l'application passe en mode dégradé
(`quiz/ia.py` : tirage aléatoire, estimation par taux de réussite, pas de niveau
par chapitre) ; la commande le signale et coupe les appels pour ne pas attendre
le délai de connexion à chaque réponse.

Mot de passe : variable d'environnement DEMO_MOT_DE_PASSE (comme `creer_demo`),
jamais affiché. Usage : python manage.py creer_parcours_demo [--graine 30]
"""

from __future__ import annotations

import math
import os
import random
from collections import Counter
from contextlib import ExitStack
from datetime import datetime, time, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from banque.models import Chapitre, Question, Signalement
from comptes.models import Utilisateur
from progression import regles
from progression import services as progression
from progression.models import ActiviteJour, CarteRevision, Favori, ObtentionBadge, ProfilApprenant
from quiz import ia
from quiz import services
from quiz.models import ProfilNiveau, Reponse, Session
from tuteur.models import AppelTuteur

NOM_UTILISATEUR = regles.COMPTE_DEMO
NOM_AFFICHE = "Élève de démonstration"
PORTEE = "mathematiques"

# (jours avant aujourd'hui, mode). Treize leçons et entraînements ; à partir de la troisième
# séance, l'élève commence la soirée par ses révisions dues (comme le propose l'accueil) ;
# un diagnostic au début et un aujourd'hui. Les jours 16, 14 et 10 sont sans séance (gels de série).
_R = Session.Mode.REVISION
PLAN = [
    (20, Session.Mode.DIAGNOSTIC),
    (19, Session.Mode.LECON), (18, Session.Mode.ENTRAINEMENT),
    (17, _R), (17, Session.Mode.LECON), (15, _R), (15, Session.Mode.ENTRAINEMENT),
    (13, _R), (13, Session.Mode.LECON), (12, Session.Mode.ENTRAINEMENT),
    (11, _R), (9, _R), (9, Session.Mode.LECON), (8, Session.Mode.ENTRAINEMENT),
    (7, _R), (6, Session.Mode.LECON), (5, _R), (5, Session.Mode.ENTRAINEMENT),
    (4, Session.Mode.LECON), (3, _R), (2, _R), (2, Session.Mode.ENTRAINEMENT),
    (1, _R), (1, Session.Mode.LECON),
    (0, Session.Mode.DIAGNOSTIC),
]
APPRENTISSAGE = {Session.Mode.LECON, Session.Mode.ENTRAINEMENT, Session.Mode.REVISION}

# Élève virtuel : règle du modèle « derive_feedback » de docs/simulation_apprentissage.md (λ = 0,5),
# avec un η plus petit (0,05 contre 0,18) et des chapitres plus dispersés (0,7 contre 0,5) pour
# un progrès modéré et des points forts / faibles visibles. Choix de présentation, pas un résultat.
THETA_DEPART = -1.6
ECART_CHAPITRES = 0.7
ETA = 0.05
LAMBDA = 0.5
PART_JE_NE_SAIS_PAS = 0.15  # part des erreurs laissées en « je ne sais pas »


class EleveSimule:
    """Niveau par chapitre qui dérive après chaque question d'entraînement (règle DriftStudent)."""

    def __init__(self, rng: random.Random, chapitres: list[str]):
        self.rng = rng
        self.theta = {code: THETA_DEPART + rng.gauss(0.0, ECART_CHAPITRES) for code in chapitres}

    def repondre(self, q: Question, apprendre: bool) -> bool:
        theta = self.theta.get(q.chapitre_id, THETA_DEPART)
        s = 1.0 / (1.0 + math.exp(-(q.a or 1.0) * (theta - q.b)))
        juste = self.rng.random() < q.c + (1.0 - q.c) * s
        if apprendre:
            self.theta[q.chapitre_id] = theta + ETA * 4.0 * s * (1.0 - s) * (1.0 if juste else LAMBDA)
        return juste


def saisie_pour(q: Question, juste: bool, rng: random.Random) -> tuple[str | None, bool | None]:
    """(saisie, auto_évaluation) telle que l'interface l'enverrait pour cette réponse."""
    if not juste and rng.random() < PART_JE_NE_SAIS_PAS:
        return None, None
    if q.type == Question.Type.QCM:
        if juste and q.bonne_reponse is not None:
            return str(q.bonne_reponse), None
        fausses = [i for i in range(len(q.options)) if i != q.bonne_reponse]
        if not fausses:
            return None, None
        # Une option fausse diagnostiquée d'abord : c'est ce que montrent « Ce qui a pu se passer »
        # et « Erreurs fréquentes ».
        diagnostiquees = [i for i in fausses
                          if str(((q.diagnostics_options or {}).get(str(i)) or {}).get("retour") or "").strip()]
        return str(rng.choice(diagnostiquees or fausses)), None
    if q.reponse_numerique is not None:
        v = q.reponse_numerique if juste else (q.reponse_numerique * 1.5 + 1.0)
        return f"{v:.6g}", None
    # Réponse symbolique : l'élève se juge après avoir vu la réponse attendue. Une réponse fausse
    # doit différer du texte attendu, sinon la comparaison exacte la compterait juste.
    attendue = (q.reponse or "").strip()[:70] or "x"
    return (attendue if juste else f"({attendue})+1"), juste


class Horloge:
    def __init__(self, debut: datetime):
        self.actuel = debut

    def __call__(self) -> datetime:
        return self.actuel

    def avancer(self, secondes: float) -> None:
        self.actuel += timedelta(seconds=secondes)


def _appel_coupe(methode: str, chemin: str, **kwargs):
    raise ia.IAIndisponible("service IA injoignable au démarrage de creer_parcours_demo")


class Command(BaseCommand):
    help = "Crée l'élève de démonstration (demo-eleve) avec trois semaines d'historique simulé (idempotent)"

    def add_arguments(self, parser):
        parser.add_argument("--graine", type=int, default=30, help="Graine de l'élève virtuel (défaut 30)")

    def handle(self, *args, graine: int, **opts):
        mot_de_passe = os.environ.get("DEMO_MOT_DE_PASSE")
        if not mot_de_passe:
            raise CommandError("Définir DEMO_MOT_DE_PASSE (voir .env.example).")
        if not Question.objects.filter(
                matiere_id__in=services.matieres_de(PORTEE)).exclude(forme="").exists():
            raise CommandError("Pas de formes diagnostiques en maths : lancer importer_questions puis creer_formes.")
        existant = Utilisateur.objects.filter(username=NOM_UTILISATEUR).first()
        if existant is not None and existant.role != Utilisateur.Role.CANDIDAT:
            raise CommandError(f"« {NOM_UTILISATEUR} » existe avec le rôle {existant.role} : refus de le modifier.")

        sante = ia.sante()
        en_ligne = sante.get("statut") != "indisponible"
        self.stdout.write(self.style.WARNING(
            "DONNÉES SIMULÉES : les réponses de ce compte sont produites par un élève virtuel. "
            "Ne jamais les citer comme résultat."))
        if en_ligne:
            self.stdout.write("Mode : service IA joignable (sélection, estimation et niveaux par chapitre du moteur).")
        else:
            self.stdout.write(self.style.WARNING(
                "Mode : DÉGRADÉ, service IA injoignable. Sélection aléatoire, estimation par taux de réussite, "
                "pas de niveau par chapitre ni de points forts / faibles dans le tableau de bord. "
                "Relancer la commande une fois le service IA démarré pour une démonstration complète."))

        random.seed(graine)  # tirage du mode dégradé (quiz.ia) reproductible
        rng = random.Random(graine)
        zone = ZoneInfo(settings.TIME_ZONE)
        maintenant = timezone.now()
        aujourdhui = timezone.localtime(maintenant, zone).date()

        with ExitStack() as pile, transaction.atomic():
            if not en_ligne:
                pile.enter_context(mock.patch.object(ia, "_appel", _appel_coupe))
            eleve_u = self._reinitialiser(existant, mot_de_passe)
            chapitres = list(Chapitre.objects.filter(matiere_id__in=services.matieres_de(PORTEE))
                             .order_by("code").values_list("code", flat=True))
            eleve = EleveSimule(rng, chapitres)
            horloge = Horloge(maintenant)
            pile.enter_context(mock.patch("django.utils.timezone.now", horloge))

            formes = []
            veille = None
            for jours_avant, mode in PLAN:
                jour = aujourdhui - timedelta(days=jours_avant)
                if jours_avant == veille:
                    horloge.avancer(rng.randint(120, 600))  # séance suivante du même soir
                elif jours_avant == 0:
                    horloge.actuel = max(maintenant - timedelta(minutes=45),
                                         datetime.combine(jour, time(0, 5), tzinfo=zone))
                else:
                    horloge.actuel = (datetime.combine(jour, time(17, 30), tzinfo=zone)
                                      + timedelta(minutes=rng.randint(0, 150)))
                veille = jours_avant
                if jours_avant == PLAN[0][0]:
                    self._accueil(eleve_u, aujourdhui)
                session = self._jouer(eleve_u, mode, eleve, rng, horloge, en_ligne)
                if session is not None and mode == Session.Mode.DIAGNOSTIC:
                    formes.append(session.forme)
            # Contrôle dans la transaction : un parcours incomplet est annulé en entier.
            self._afficher(self._bilan(eleve_u, aujourdhui, formes), en_ligne)

    # ------------------------------------------------------------------ étapes
    def _reinitialiser(self, u: Utilisateur | None, mot_de_passe: str) -> Utilisateur:
        if u is None:
            u = Utilisateur(username=NOM_UTILISATEUR)
        else:
            touchees = set(Reponse.objects.filter(session__utilisateur=u).values_list("question_id", flat=True))
            Session.objects.filter(utilisateur=u).delete()  # réponses et aides du tuteur en cascade
            for modele in (ProfilNiveau, ActiviteJour, ObtentionBadge, CarteRevision, Favori, AppelTuteur,
                           Signalement, ProfilApprenant):
                modele.objects.filter(utilisateur=u).delete()
            for q in Question.objects.filter(pk__in=touchees):
                q.nb_reponses = q.reponses.count()
                q.save(update_fields=["nb_reponses"])
        u.role = Utilisateur.Role.CANDIDAT
        u.first_name, u.last_name = NOM_AFFICHE, ""
        u.concours_vises, u.filiere, u.niveau_declare = ["ENSA", "ENSAM"], "SM", 2
        u.is_staff = u.is_superuser = False
        u.set_password(mot_de_passe)
        u.save()
        return u

    def _accueil(self, u: Utilisateur, aujourdhui) -> None:
        profil = progression.profil_de(u)
        profil.onboarding_fait = True
        profil.objectif_xp_jour = 50
        profil.concours_cible = ""
        # Date arbitraire, pour l'affichage du compte à rebours seulement.
        profil.date_concours = aujourdhui + timedelta(days=180)
        profil.save(update_fields=["onboarding_fait", "objectif_xp_jour", "concours_cible", "date_concours"])

    def _creer_session(self, u: Utilisateur, mode: str) -> Session | None:
        """Même création que la vue POST /api/sessions/ (quiz/views.py)."""
        chapitre, forme, nb_max = None, "", services.NB_MAX.get(mode, 15)
        if mode == Session.Mode.DIAGNOSTIC:
            forme = services.forme_diagnostic(u, PORTEE)
            if forme is None:
                return None
        elif mode == Session.Mode.LECON:
            reco = next((x for x in progression.unites(u, PORTEE) if x["recommandee"]), None)
            if reco is None:
                return None
            chapitre = reco["code"]
        elif mode == Session.Mode.REVISION:
            dues = list(progression.cartes_dues(u, PORTEE)[:services.NB_MAX_REVISION])
            if not dues:
                return None
            nb_max = len(dues)
        session = Session.objects.create(utilisateur=u, mode=mode, matiere_id=PORTEE, concours="",
                                         chapitre_id=chapitre, forme=forme, nb_max=nb_max)
        disponibles = services.candidates(session)
        if not disponibles:
            session.delete()
            return None
        if len(disponibles) < session.nb_max:
            session.nb_max = len(disponibles)
            session.save(update_fields=["nb_max"])
        return session

    def _jouer(self, u: Utilisateur, mode: str, eleve: EleveSimule, rng: random.Random,
               horloge: Horloge, en_ligne: bool) -> Session | None:
        session = self._creer_session(u, mode)
        if session is None:
            return None
        with transaction.atomic():
            self._verifier(services.question_suivante(session), en_ligne)
        while not session.termine and session.question_courante is not None:
            q = session.question_courante
            juste = eleve.repondre(q, apprendre=mode in APPRENTISSAGE)
            saisie, auto = saisie_pour(q, juste, rng)
            temps_ms = rng.randint(25_000, 150_000)
            horloge.avancer(temps_ms / 1000)
            with transaction.atomic():  # comme la vue : réponse, progression et question suivante ensemble
                services.repondre(session, q.cle, saisie, temps_ms, auto)
                self._verifier(services.question_suivante(session), en_ligne)
            horloge.avancer(rng.randint(3, 15))
        return session

    @staticmethod
    def _verifier(choix: dict, en_ligne: bool) -> None:
        """Le service a répondu à /sante : un repli pendant le rejeu mélangerait les deux modes."""
        if en_ligne and choix.get("degrade"):
            raise CommandError("Le service IA répond à /sante mais une sélection est passée en mode dégradé "
                               "(banque non synchronisée ? lancer synchroniser_ia). Transaction annulée.")

    # ------------------------------------------------------------------ contrôle
    def _bilan(self, u: Utilisateur, aujourdhui, formes: list[str]) -> dict:
        from quiz.serializers import diagnostic_erreur

        sessions = Session.objects.filter(utilisateur=u)
        reponses = Reponse.objects.filter(session__utilisateur=u)
        diag = sorted(services.diagnostics_faits(u, PORTEE), key=lambda s: s.debut)
        gain = None
        if len(diag) == 2 and diag[0].score is not None and diag[1].score is not None:
            hake = (diag[1].score - diag[0].score) / (100 - diag[0].score) if diag[0].score < 100 else None
            gain = (diag[0].score, diag[1].score, hake)
        fausses = reponses.filter(correcte=False, question__type=Question.Type.QCM,
                                  question__verification_solution=Question.Verification.ACCORD).select_related("question")
        diagnostiquees = sum(1 for r in fausses if diagnostic_erreur(r.question, r.reponse_donnee))
        profil = ProfilApprenant.objects.get(utilisateur=u)
        lundi = regles.lundi(aujourdhui)
        xp_semaine = ActiviteJour.objects.filter(utilisateur=u, date__range=(lundi, lundi + timedelta(days=6))) \
            .aggregate(xp=Sum("xp"))["xp"] or 0
        chapitres_mesures = ProfilNiveau.objects.filter(utilisateur=u, chapitre__isnull=False) \
            .values("chapitre_id").distinct().count()
        return {
            "sessions": Counter(sessions.values_list("mode", flat=True)),
            "reponses": reponses.count(),
            "justes": reponses.filter(correcte=True).count(),
            "formes": formes,
            "gain": gain,
            "jours_actifs": ActiviteJour.objects.filter(utilisateur=u, questions__gt=0).count(),
            "serie": progression.etat_serie(u, profil)["actuelle"],
            "xp": profil.xp_total,
            "niveau": regles.niveau(profil.xp_total),
            "badges": list(ObtentionBadge.objects.filter(utilisateur=u).values_list("code", flat=True)),
            "cartes": CarteRevision.objects.filter(utilisateur=u).count(),
            "cartes_dues": progression.cartes_dues(u).count(),
            "erreurs_diagnostiquees": diagnostiquees,
            "chapitres_mesures": chapitres_mesures,
            "xp_semaine": xp_semaine,
        }

    def _afficher(self, b: dict, en_ligne: bool) -> None:
        manquants = [nom for nom, ok in [
            ("deux diagnostics", len(b["formes"]) == 2 and b["gain"] is not None),
            ("réponses", b["reponses"] > 0),
            ("cartes de révision dues", b["cartes_dues"] > 0),
            ("erreurs diagnostiquées (« Erreurs fréquentes »)", b["erreurs_diagnostiquees"] > 0),
            ("badges", bool(b["badges"])),
            ("niveaux par chapitre (service IA)", b["chapitres_mesures"] > 0 or not en_ligne),
        ] if not ok]
        sessions = ", ".join(f"{mode} {n}" for mode, n in sorted(b["sessions"].items()))
        self.stdout.write(f"Compte : {NOM_UTILISATEUR} (« {NOM_AFFICHE} »), mot de passe : DEMO_MOT_DE_PASSE")
        self.stdout.write(f"Sessions : {sum(b['sessions'].values())} ({sessions})")
        self.stdout.write(f"Réponses simulées : {b['reponses']} dont {b['justes']} justes ; "
                          f"{b['jours_actifs']} jours actifs, série actuelle {b['serie']} jours")
        if b["gain"]:
            initial, final, hake = b["gain"]
            texte_hake = "non défini" if hake is None else f"{hake:.3f}"
            self.stdout.write(f"Diagnostics : forme {b['formes'][0]} puis {b['formes'][1]} ; "
                              f"{initial:.1f} % puis {final:.1f} % (gain de Hake {texte_hake}, simulé)")
        self.stdout.write(f"XP : {b['xp']} (niveau {b['niveau']}) ; badges : {', '.join(b['badges']) or 'aucun'}")
        self.stdout.write(f"Cartes de révision : {b['cartes']} dont {b['cartes_dues']} dues aujourd'hui")
        self.stdout.write(f"Erreurs diagnostiquées (QCM, option fausse expliquée) : {b['erreurs_diagnostiquees']}")
        self.stdout.write(f"Chapitres avec un niveau dans le tableau de bord : {b['chapitres_mesures']}"
                          + ("" if en_ligne else " (0 attendu en mode dégradé)"))
        if b["xp_semaine"] > 0:
            self.stdout.write(self.style.WARNING(
                f"Classement de la semaine : ce compte y apparaît ({b['xp_semaine']} XP cette semaine) ; "
                "le classement n'exclut aucun compte."))
        else:
            self.stdout.write("Classement de la semaine : ce compte n'y apparaît pas (aucun XP cette semaine).")
        if manquants:
            raise CommandError("Parcours de démonstration incomplet : " + ", ".join(manquants)
                               + ". Transaction annulée : la base est inchangée.")
        self.stdout.write(self.style.SUCCESS("Parcours de démonstration prêt (données simulées)."))
