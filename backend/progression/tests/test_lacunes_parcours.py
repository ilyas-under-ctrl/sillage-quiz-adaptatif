"""Trois lacunes vues dans le parcours élève réel.

1. Une leçon annonce le nombre de questions réellement disponibles (barre de progression juste).
2. Un concours blanc ne révèle jamais la réponse attendue pendant l'épreuve : une réponse courte
   symbolique reste « à juger » et l'élève se juge sur le bilan, une seule fois.
3. Les comptes de démonstration validateur / admin ne passent pas par l'accueil élève.
"""

import os

import pytest
from django.core.management import call_command

from banque.models import Question
from comptes.models import Utilisateur
from progression.models import ProfilApprenant
from quiz.models import Reponse, Session

from .conftest import demarrer, repondre


def test_lecon_annonce_le_nombre_de_questions_disponibles(api_candidat, creer_question, fake_ia):
    for i in range(3):
        creer_question(f"ensa-2024-maths-q0{i + 1}", chapitre_id="M01")
    r = demarrer(api_candidat, mode="lecon", matiere="mathematiques", chapitre="M01")
    assert r.status_code == 201
    assert r.json()["nb_max"] == 3
    assert Session.objects.get(pk=r.json()["id"]).nb_max == 3


@pytest.fixture
def examen(creer_question):
    symbolique = creer_question("ensam-2013-maths-sm-q01", concours="ENSAM", annee=2013, type=Question.Type.REPONSE_COURTE,
                                options=[], bonne_reponse=None, reponse="]-\\infty;1]", reponse_numerique=None)
    qcm = creer_question("ensam-2013-maths-sm-q02", concours="ENSAM", annee=2013)
    return symbolique, qcm


def test_concours_blanc_ne_montre_pas_la_reponse_attendue_pendant_l_epreuve(api_candidat, examen, fake_ia):
    r = demarrer(api_candidat, mode="concours_blanc", sujet="ensam-2013-maths-sm")
    assert r.status_code == 201
    sid = r.json()["id"]
    assert r.json()["question_courante"]["cle"] == "ensam-2013-maths-sm-q01"
    d = repondre(api_candidat, sid, "ensam-2013-maths-sm-q01", "x<=1").json()
    assert d["auto_evaluation_requise"] is False                 # on passe à la suite, sans juger
    assert d["session"]["question_courante"]["cle"] == "ensam-2013-maths-sm-q02"
    rep = Reponse.objects.get(session_id=sid, question__cle="ensam-2013-maths-sm-q01")
    assert rep.correcte is None and rep.auto_evaluee is True


def test_concours_blanc_ne_revele_ni_justesse_ni_bonne_reponse_avant_la_copie_rendue(api_candidat, creer_question,
                                                                                    fake_ia):
    for i in range(3):
        creer_question(f"ensam-2014-maths-q0{i + 1}", concours="ENSAM", annee=2014)
    sid = demarrer(api_candidat, mode="concours_blanc", sujet="ensam-2014-maths").json()["id"]
    d = repondre(api_candidat, sid, "ensam-2014-maths-q01", "1").json()   # bonne réponse
    assert d["correcte"] is None and d["points"] is None and d["gamification"] is None
    assert "bonne_reponse" not in d["question"] and "explication" not in d["question"]
    detail = api_candidat.get(f"/api/sessions/{sid}/").json()
    assert all("bonne_reponse" not in r["question"] for r in detail["reponses"])
    # Témoin : une fois la copie rendue, la correction est là.
    repondre(api_candidat, sid, "ensam-2014-maths-q02", "1")
    fin = repondre(api_candidat, sid, "ensam-2014-maths-q03", "1").json()
    assert fin["correcte"] is True and "bonne_reponse" in fin["question"]
    detail = api_candidat.get(f"/api/sessions/{sid}/").json()
    assert all("bonne_reponse" in r["question"] for r in detail["reponses"])


def test_auto_evaluation_apres_la_copie_rendue_une_seule_fois(api_candidat, candidat, examen, fake_ia):
    sid = demarrer(api_candidat, mode="concours_blanc", sujet="ensam-2013-maths-sm").json()["id"]
    url = f"/api/sessions/{sid}/auto-evaluer/"
    repondre(api_candidat, sid, "ensam-2013-maths-sm-q01", "x<=1")
    # Avant la fin de l'épreuve : refusé, rien ne change.
    assert api_candidat.post(url, {"cle": "ensam-2013-maths-sm-q01", "correcte": True}, format="json").status_code == 409
    repondre(api_candidat, sid, "ensam-2013-maths-sm-q02", "1")   # bonne réponse (+2)
    session = Session.objects.get(pk=sid)
    assert session.termine and session.score_bareme == 2

    r = api_candidat.post(url, {"cle": "ensam-2013-maths-sm-q01", "correcte": True}, format="json")
    assert r.status_code == 200
    session.refresh_from_db()
    assert session.score_bareme == 4 and session.score == 100.0
    # Une seconde fois : la réponse n'est plus « à juger ».
    assert api_candidat.post(url, {"cle": "ensam-2013-maths-sm-q01", "correcte": False}, format="json").status_code == 404
    session.refresh_from_db()
    assert session.score_bareme == 4


def test_auto_evaluation_refusee_hors_concours_blanc_et_pour_un_autre_eleve(api_candidat, client_de, creer_utilisateur,
                                                                          examen, fake_ia):
    sid = demarrer(api_candidat, mode="concours_blanc", sujet="ensam-2013-maths-sm").json()["id"]
    repondre(api_candidat, sid, "ensam-2013-maths-sm-q01", "x<=1")
    repondre(api_candidat, sid, "ensam-2013-maths-sm-q02", "1")
    autre = client_de(creer_utilisateur("autre_eleve"))
    r = autre.post(f"/api/sessions/{sid}/auto-evaluer/", {"cle": "ensam-2013-maths-sm-q01", "correcte": True}, format="json")
    assert r.status_code == 404
    assert Reponse.objects.get(session_id=sid, question__cle="ensam-2013-maths-sm-q01").correcte is None


def test_comptes_demo_validateur_sans_accueil_eleve(db, monkeypatch):
    monkeypatch.setitem(os.environ, "DEMO_MOT_DE_PASSE", "un-mot-de-passe-de-test-assez-long")
    call_command("creer_demo")
    for nom, attendu in (("validateur", True), ("admin", True)):
        assert ProfilApprenant.objects.get(utilisateur__username=nom).onboarding_fait is attendu
    candidat = Utilisateur.objects.get(username="candidat")
    assert not ProfilApprenant.objects.filter(utilisateur=candidat, onboarding_fait=True).exists()
