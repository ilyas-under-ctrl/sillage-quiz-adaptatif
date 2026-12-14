"""Anomalies vues par un nouvel élève (parcours complet).

1. Un diagnostic abandonné ne marque pas la forme comme faite, ne donne pas de niveau et
   n'entre pas dans le gain pré/post : l'élève peut le recommencer.
2. Points forts et points faibles sont disjoints, même avec peu de chapitres mesurés.
3. Les politiques témoins (aléatoire, staircase) sont réservées à l'équipe.
5. Une session abandonnée est signalée comme telle dans la liste des sessions.
"""

import pytest

from quiz.models import ProfilNiveau, Session


@pytest.fixture
def formes(creer_question):
    for i in range(3):
        creer_question(f"fa{i}", forme="A")
        creer_question(f"fb{i}", forme="B")


def demarrer(client, **donnees):
    return client.post("/api/sessions/", {"matiere": "mathematiques", **donnees}, format="json")


def repondre_juste(client, sid, cle):
    from banque.models import Question

    q = Question.objects.get(cle=cle)
    return client.post(f"/api/sessions/{sid}/repondre/", {"cle": cle, "reponse": str(q.bonne_reponse)},
                       format="json").json()


def diagnostic(client):
    return client.get("/api/tableau-de-bord/").json()["matieres"]["mathematiques"]["diagnostic"]


def test_diagnostic_abandonne_ne_compte_pas_et_se_recommence(api_candidat, candidat, formes, fake_ia):
    r = demarrer(api_candidat, mode="diagnostic")
    sid, forme = r.json()["id"], r.json()["forme"]
    corps = repondre_juste(api_candidat, sid, r.json()["question_courante"]["cle"])
    repondre_juste(api_candidat, sid, corps["session"]["question_courante"]["cle"])
    assert api_candidat.post(f"/api/sessions/{sid}/abandonner/").status_code == 200
    assert Session.objects.get(pk=sid).abandonnee is True

    d = diagnostic(api_candidat)
    assert d["faits"] == [] and d["prochaine_forme"] == forme and d["gain"] is None
    assert not ProfilNiveau.objects.filter(session_id=sid).exists()          # pas de niveau estimé
    tableau = api_candidat.get("/api/tableau-de-bord/").json()["matieres"]["mathematiques"]
    assert tableau["theta"] is None and tableau["historique"] == []

    # Recommencer : même forme, puis la mener au bout la marque comme faite.
    r = demarrer(api_candidat, mode="diagnostic")
    assert r.status_code == 201 and r.json()["forme"] == forme
    sid2, courante = r.json()["id"], r.json()["question_courante"]["cle"]
    while courante:
        courante = (repondre_juste(api_candidat, sid2, courante)["session"]["question_courante"] or {}).get("cle")
    d = diagnostic(api_candidat)
    assert d["faits"] == [forme] and d["prochaine_forme"] == {"A": "B", "B": "A"}[forme]
    assert ProfilNiveau.objects.filter(session_id=sid2, chapitre__isnull=True).exists()


def test_diagnostic_abandonne_hors_du_gain_pre_post(api_candidat, candidat, formes, fake_ia):
    premiere = "A" if candidat.pk % 2 == 0 else "B"
    # Deux diagnostics menés au bout, puis un troisième essai abandonné : le gain reste celui des deux complets.
    for _ in range(2):
        r = demarrer(api_candidat, mode="diagnostic")
        sid, courante = r.json()["id"], r.json()["question_courante"]["cle"]
        while courante:
            courante = (repondre_juste(api_candidat, sid, courante)["session"]["question_courante"] or {}).get("cle")
    assert sorted(diagnostic(api_candidat)["faits"]) == ["A", "B"]
    Session.objects.create(utilisateur=candidat, mode="diagnostic", matiere_id="mathematiques", forme=premiere,
                           termine=True, abandonnee=True, score=0.0)
    gain = diagnostic(api_candidat)["gain"]
    assert gain["initial"] == 100.0 and gain["final"] == 100.0


@pytest.mark.parametrize("thetas, faibles, forts", [
    ({"M01": 0.4}, ["M01"], []),
    ({"M01": 0.4, "M02": -0.3}, ["M02"], ["M01"]),
    ({"M01": 0.4, "M02": -0.3, "P9": 0.1}, ["M02", "P9"], ["M01"]),
])
def test_points_forts_et_faibles_disjoints(api_candidat, creer_question, fake_ia, thetas, faibles, forts):
    from banque.models import Chapitre

    Chapitre.objects.get_or_create(code="P9", defaults={"nom": "Suites", "matiere_id": "mathematiques"})
    creer_question("q1")
    fake_ia.chapitres = thetas
    r = demarrer(api_candidat, mode="entrainement")
    repondre_juste(api_candidat, r.json()["id"], "q1")
    m = api_candidat.get("/api/tableau-de-bord/").json()["matieres"]["mathematiques"]
    codes_faibles = [c["code"] for c in m["points_faibles"]]
    codes_forts = [c["code"] for c in m["points_forts"]]
    assert codes_faibles == faibles and codes_forts == forts
    assert not set(codes_faibles) & set(codes_forts)


@pytest.mark.parametrize("mode", ["aleatoire", "staircase"])
def test_baselines_refusees_aux_eleves_permises_a_l_equipe(api_candidat, api_validateur, creer_question, fake_ia,
                                                           mode):
    creer_question("q1")
    avant = Session.objects.count()
    r = demarrer(api_candidat, mode=mode)
    assert r.status_code == 403 and Session.objects.count() == avant
    assert demarrer(api_validateur, mode=mode).status_code == 201


def test_session_abandonnee_signalee(api_candidat, creer_question, fake_ia):
    creer_question("q1")
    creer_question("q2")
    sid = demarrer(api_candidat, mode="lecon", chapitre="M01").json()["id"]
    api_candidat.post(f"/api/sessions/{sid}/abandonner/")
    recentes = api_candidat.get("/api/tableau-de-bord/").json()["sessions_recentes"]
    assert recentes[0]["id"] == sid and recentes[0]["abandonnee"] is True
    assert api_candidat.get(f"/api/sessions/{sid}/").json()["abandonnee"] is True
