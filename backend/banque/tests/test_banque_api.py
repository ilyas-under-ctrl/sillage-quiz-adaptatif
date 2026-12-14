"""Parcours libre de la banque côté candidat : liste, détail, essai, signalement.

Le candidat ne doit jamais voir une question rejetée ou réservée à un diagnostic,
ni la réponse d'une question avant d'y avoir répondu.
"""

import pytest

from banque.models import Question, Signalement

SECRETS = {"bonne_reponse", "reponse", "reponse_numerique", "explication"}


@pytest.fixture
def banque_publique(creer_question):
    creer_question("q-ok", annee=2024)
    creer_question("q-valide", annee=2023, statut=Question.Statut.VALIDE, chapitre_id="M02")
    creer_question("q-rejetee", statut=Question.Statut.REJETE)
    creer_question("q-forme", forme="A")
    creer_question("q-physique", matiere_id="physique", chapitre_id="P01", concours="ENSAM")
    creer_question("q-num", type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None,
                   reponse="3,2.10^{-3}", reponse_numerique=3.2e-3)


def cles(r):
    return {q["cle"] for q in r.json()["results"]}


def test_liste_sans_rejetees_ni_formes_ni_reponses(api_candidat, banque_publique):
    r = api_candidat.get("/api/questions/")
    assert r.status_code == 200
    assert cles(r) == {"q-ok", "q-valide", "q-physique", "q-num"}
    for q in r.json()["results"]:
        assert not SECRETS & q.keys()


@pytest.mark.parametrize("filtre, attendu", [
    ("matiere=mathematiques", {"q-ok", "q-valide", "q-num"}),
    ("matiere=physique-chimie", {"q-physique"}),
    ("concours=ENSAM", {"q-physique"}),
    ("chapitre=M02", {"q-valide"}),
    ("annee=2023", {"q-valide"}),
    ("type=reponse_courte", {"q-num"}),
    ("recherche=q-valide", {"q-valide"}),
])
def test_filtres_de_la_banque(api_candidat, banque_publique, filtre, attendu):
    assert cles(api_candidat.get(f"/api/questions/?{filtre}")) == attendu


def test_banque_exige_une_connexion(api, banque_publique):
    assert api.get("/api/questions/").status_code == 401
    assert api.get("/api/chapitres/").status_code == 401


@pytest.mark.parametrize("cle, statut", [("q-ok", 200), ("q-rejetee", 404), ("q-forme", 404), ("absente", 404)])
def test_detail_d_une_question(api_candidat, banque_publique, cle, statut):
    r = api_candidat.get(f"/api/questions/{cle}/")
    assert r.status_code == statut
    if statut == 200:
        assert not SECRETS & r.json().keys()


def test_chapitres_comptent_les_questions_non_rejetees(api_candidat, banque_publique):
    r = api_candidat.get("/api/chapitres/?matiere=mathematiques")
    nb = {c["code"]: c["nb_questions"] for c in r.json()}
    assert nb == {"M01": 3, "M02": 1}                          # q-ok, q-forme, q-num ; pas q-rejetee


def test_essayer_corrige_hors_session(api_candidat, banque_publique):
    r = api_candidat.post("/api/questions/q-num/essayer/", {"reponse": "3,2.10^-3"}, format="json")
    assert r.status_code == 200
    assert r.json()["correcte"] is True and r.json()["question"]["reponse_numerique"] == 3.2e-3
    assert api_candidat.post("/api/questions/q-ok/essayer/", {"reponse": "0"}).json()["correcte"] is False
    assert api_candidat.post("/api/questions/q-ok/essayer/", {"reponse": "9"}).status_code == 400
    assert api_candidat.post("/api/questions/q-num/essayer/", {"reponse": "__import__('os')"}).status_code == 400


@pytest.mark.parametrize("cle", ["q-rejetee", "q-forme"])
def test_essayer_ne_revele_pas_les_questions_cachees(api_candidat, banque_publique, cle):
    r = api_candidat.post(f"/api/questions/{cle}/essayer/", {"reponse": "1"})
    assert r.status_code == 404
    assert "bonne_reponse" not in r.content.decode()


def test_signaler_une_question(api_candidat, candidat, banque_publique):
    assert api_candidat.post("/api/questions/q-ok/signaler/", {"message": "   "}).status_code == 400
    assert Signalement.objects.count() == 0
    r = api_candidat.post("/api/questions/q-ok/signaler/", {"message": "L'option C est aussi juste."})
    assert r.status_code == 201
    s = Signalement.objects.get()
    assert (s.question.cle, s.utilisateur, s.traite) == ("q-ok", candidat, False)


def test_similaires_de_la_banque_degrade_en_liste_vide(api_candidat, banque_publique, ia_hors_ligne):
    r = api_candidat.get("/api/questions/q-ok/similaires/")
    assert r.status_code == 200 and r.json() == []
