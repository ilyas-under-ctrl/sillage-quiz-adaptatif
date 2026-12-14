"""Commande creer_parcours_demo : l'élève de démonstration et son historique simulé.

Ce qui doit tenir :
- sans DEMO_MOT_DE_PASSE, rien n'est créé ; le mot de passe n'est jamais affiché ;
- avec ou sans service IA, l'historique est construit par les fonctions de l'application
  sur trois semaines, et la sortie dit quel mode a servi ;
- relancer la commande donne le même parcours et ne touche que ce compte ;
- un parcours incomplet est annulé en entier ;
- les réponses simulées n'entrent pas dans la calibration.
"""

from __future__ import annotations

import io
from datetime import timedelta

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from banque.models import Question
from comptes.models import Utilisateur
from progression import regles
from progression.models import ActiviteJour, CarteRevision, ObtentionBadge, ProfilApprenant
from quiz import ia
from quiz.models import ProfilNiveau, Reponse, Session

MOT_DE_PASSE = "mot-de-passe-de-test-41"
DIAGNOSTICS = {str(i): {"erreur": f"Erreur {i}", "categorie": "calcul", "retour": f"Vérifie l'étape {i}."}
               for i in (0, 2, 3)}


@pytest.fixture(autouse=True)
def jour():
    """Remplace la date fixe du conftest : la commande déplace elle-même l'horloge de Django."""


@pytest.fixture(autouse=True)
def mot_de_passe(monkeypatch):
    monkeypatch.setenv("DEMO_MOT_DE_PASSE", MOT_DE_PASSE)


@pytest.fixture
def banque_demo(creer_question):
    """Deux formes de 5 questions et 18 questions d'entraînement sur deux chapitres.

    Les QCM d'entraînement sont difficiles (b = 1) : l'élève virtuel en rate assez pour que
    des cartes restent dues aujourd'hui malgré la petite taille de la banque.
    """
    for forme in "AB":
        for i in range(5):
            creer_question(f"ensa-2020-maths-{forme.lower()}{i}", forme=forme, chapitre_id=f"M0{1 + i % 2}")
    for i in range(12):
        creer_question(f"ensam-2019-maths-q{i:02d}", concours="ENSAM", chapitre_id=f"M0{1 + i % 2}",
                       verification_solution=Question.Verification.ACCORD, diagnostics_options=DIAGNOSTICS, b=1.0)
    for i in range(4):
        creer_question(f"ensam-2018-maths-n{i}", concours="ENSAM", chapitre_id=f"M0{1 + i % 2}", c=0.0,
                       type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None,
                       reponse=str(i + 2), reponse_numerique=float(i + 2))
    for i in range(2):
        creer_question(f"ensam-2017-maths-s{i}", concours="ENSAM", chapitre_id="M01", c=0.0,
                       type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None,
                       reponse="]-\\infty;1]", reponse_numerique=None)


def lancer() -> str:
    sortie = io.StringIO()
    call_command("creer_parcours_demo", stdout=sortie)
    return sortie.getvalue()


def demo() -> Utilisateur:
    return Utilisateur.objects.get(username=regles.COMPTE_DEMO)


def empreinte(u: Utilisateur) -> dict:
    return {
        "sessions": sorted(Session.objects.filter(utilisateur=u).values_list("mode", "forme", "chapitre_id")),
        "reponses": sorted(Reponse.objects.filter(session__utilisateur=u)
                           .values_list("question__cle", "reponse_donnee", "correcte")),
        "jours": sorted(ActiviteJour.objects.filter(utilisateur=u).values_list("date", "xp", "questions", "gel")),
        "badges": sorted(ObtentionBadge.objects.filter(utilisateur=u).values_list("code", "date")),
        "cartes": sorted(CarteRevision.objects.filter(utilisateur=u).values_list("question__cle", "boite", "prochaine")),
        "xp": ProfilApprenant.objects.get(utilisateur=u).xp_total,
    }


def test_refuse_sans_mot_de_passe(banque_demo, fake_ia, monkeypatch):
    monkeypatch.delenv("DEMO_MOT_DE_PASSE")
    with pytest.raises(CommandError, match="DEMO_MOT_DE_PASSE"):
        lancer()
    assert not Utilisateur.objects.filter(username=regles.COMPTE_DEMO).exists()


def test_parcours_avec_le_service_ia(banque_demo, fake_ia, client_de):
    sortie = lancer()

    assert "DONNÉES SIMULÉES" in sortie and "service IA joignable" in sortie
    assert MOT_DE_PASSE not in sortie
    u = demo()
    assert u.role == "candidat" and u.first_name == "Élève de démonstration" and u.check_password(MOT_DE_PASSE)
    assert ProfilApprenant.objects.get(utilisateur=u).onboarding_fait

    # Deux diagnostics, une forme chacun, le second aujourd'hui ; leçons, entraînements et révisions entre les deux.
    diagnostics = list(Session.objects.filter(utilisateur=u, mode="diagnostic", termine=True).order_by("debut"))
    assert sorted(s.forme for s in diagnostics) == ["A", "B"]
    aujourdhui = timezone.localdate()
    assert timezone.localdate(diagnostics[0].debut) == aujourdhui - timedelta(days=20)
    assert timezone.localdate(diagnostics[1].debut) == aujourdhui
    modes = set(Session.objects.filter(utilisateur=u).values_list("mode", flat=True))
    assert {"lecon", "entrainement", "revision"} <= modes
    assert ActiviteJour.objects.filter(utilisateur=u, questions__gt=0).count() >= 15

    # Les écrans ont du contenu : niveaux par chapitre (moteur), cartes dues, erreurs expliquées, gain.
    assert ProfilNiveau.objects.filter(utilisateur=u, chapitre__isnull=False).exists()
    client = client_de(u)
    tableau = client.get("/api/tableau-de-bord/").json()["matieres"]["mathematiques"]
    assert tableau["diagnostic"]["gain"] is not None and tableau["points_faibles"]
    assert client.get("/api/apprenant/").json()["revisions_dues"] > 0
    assert client.get("/api/apprenant/erreurs/").json()["nb_diagnostiquees"] > 0
    # Le classement de la semaine n'exclut pas ce compte (actif aujourd'hui).
    assert client.get("/api/classement/").json()["moi"]["rang"] == 1
    # Réponses symboliques : l'élève virtuel en rate aussi (la réponse fausse diffère du texte attendu).
    symboliques = Reponse.objects.filter(session__utilisateur=u, question__cle__startswith="ensam-2017-maths-s")
    assert symboliques.filter(correcte=False).exists() and symboliques.filter(correcte=True).exists()


def test_parcours_en_mode_degrade(banque_demo, ia_hors_ligne):
    sortie = lancer()

    assert "DÉGRADÉ" in sortie
    assert len(ia_hors_ligne) == 1  # un seul essai (/sante), puis les appels sont coupés
    u = demo()
    assert Session.objects.filter(utilisateur=u, mode="diagnostic", termine=True).count() == 2
    assert Reponse.objects.filter(session__utilisateur=u).count() > 50
    # Sans moteur, pas de niveau par chapitre : la sortie le dit.
    assert not ProfilNiveau.objects.filter(utilisateur=u, chapitre__isnull=False).exists()
    assert "0 attendu en mode dégradé" in sortie


def test_repli_du_service_pendant_le_rejeu_annule_tout(banque_demo, fake_ia, monkeypatch):
    # /sante répond, mais la sélection échoue (banque non synchronisée, par exemple) : pas de mélange des modes.
    def appel(methode, chemin, **kw):
        if chemin == "/selection":
            raise ia.IAIndisponible("panne simulée")
        return fake_ia(methode, chemin, **kw)

    monkeypatch.setattr("quiz.ia._appel", appel)
    with pytest.raises(CommandError, match="mode dégradé"):
        lancer()
    assert not Utilisateur.objects.filter(username=regles.COMPTE_DEMO).exists()
    assert not Session.objects.exists()


def test_relancer_redonne_le_meme_parcours_sans_toucher_aux_autres(banque_demo, fake_ia, candidat):
    q = Question.objects.get(cle="ensam-2019-maths-q00")
    autre = Session.objects.create(utilisateur=candidat, mode="entrainement", matiere_id="mathematiques", termine=True)
    Reponse.objects.create(session=autre, question=q, ordre=1, correcte=True, xp=10)

    lancer()
    u = demo()
    premiere = empreinte(u)
    lancer()

    assert demo().pk == u.pk
    assert empreinte(u) == premiere
    assert Reponse.objects.filter(session=autre).count() == 1
    for question in Question.objects.all():
        assert question.nb_reponses == question.reponses.count()


def test_parcours_incomplet_annule_en_entier(creer_question, fake_ia):
    # Aucune option fausse diagnostiquée : « Erreurs fréquentes » serait vide, la commande refuse.
    for forme in "AB":
        for i in range(5):
            creer_question(f"ensa-2020-maths-{forme.lower()}{i}", forme=forme)
    for i in range(8):
        creer_question(f"ensam-2019-maths-q{i:02d}", concours="ENSAM", chapitre_id=f"M0{1 + i % 2}")

    with pytest.raises(CommandError, match="incomplet"):
        lancer()
    assert not Utilisateur.objects.filter(username=regles.COMPTE_DEMO).exists()
    assert not Reponse.objects.exists()


def test_calibration_ignore_les_reponses_simulees(banque_demo, fake_ia, candidat, monkeypatch):
    lancer()
    q = Question.objects.get(cle="ensam-2019-maths-q00")
    autre = Session.objects.create(utilisateur=candidat, mode="entrainement", matiere_id="mathematiques", termine=True)
    Reponse.objects.create(session=autre, question=q, ordre=1, correcte=False, xp=0)
    matrices = []

    def calibration(cles, matrice, b_prior, c):
        matrices.append(matrice)
        return {"cles": cles, "b": [0.0] * len(cles), "confiance": [0.1] * len(cles)}

    monkeypatch.setattr(ia, "calibration", calibration)
    monkeypatch.setattr(ia, "synchroniser", lambda items: len(items))
    call_command("calibrer", stdout=io.StringIO())

    assert matrices == [[[0.0]]]  # une seule ligne (l'autre candidat), une seule question
