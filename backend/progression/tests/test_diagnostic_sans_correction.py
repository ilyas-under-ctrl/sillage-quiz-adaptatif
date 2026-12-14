"""Le test diagnostique est une mesure propre : aucune correction avant la fin.

La progression entre les formes A et B n'a de sens que si la forme passée n'a rien appris à
l'élève. Pendant un diagnostic (comme pendant un concours blanc) : ni justesse, ni bonne
réponse, ni explication, ni correction détaillée, ni « Ce qui a pu se passer », ni points, ni
XP, ni θ, dans la réponse, le détail de la session ou le profil d'erreurs. Une fois le
diagnostic terminé, tout est dans le bilan. Un diagnostic abandonné reste masqué (il est à refaire).
"""

import pytest

from banque.models import Question
from quiz.models import Reponse, Session

from .conftest import demarrer, repondre

DIAG = {"0": {"erreur": "Oubli du signe", "categorie": "signe", "retour": "Regarde le signe.", "plausible": True}}
REVELATEURS = ("bonne_reponse", "explication", "reponse")


@pytest.fixture
def formes(creer_question):
    for forme in "AB":
        for i in (1, 3):
            creer_question(f"ensa-2024-maths-{forme.lower()}{i}", forme=forme, solution="Sol.",
                           verification_solution=Question.Verification.ACCORD, diagnostics_options=DIAG)
        creer_question(f"ensa-2024-maths-{forme.lower()}2", forme=forme, type=Question.Type.REPONSE_COURTE,
                       options=[], bonne_reponse=None, reponse="]-\\infty;1]", reponse_numerique=None)


def sans_correction(question: dict) -> bool:
    return not any(champ in question for champ in REVELATEURS)


def test_diagnostic_ne_revele_rien_avant_la_fin_puis_bilan_complet(api_candidat, formes, fake_ia):
    r = demarrer(api_candidat, mode="diagnostic", matiere="mathematiques")
    assert r.status_code == 201
    sid, f = r.json()["id"], r.json()["forme"].lower()
    premiere, symbolique, derniere = (f"ensa-2024-maths-{f}{i}" for i in (1, 2, 3))

    d = repondre(api_candidat, sid, premiere, "0").json()           # option fausse diagnostiquée
    assert d["correcte"] is None and d["points"] is None and d["gamification"] is None
    assert d["solution"] is None and d["diagnostic"] is None and d["theta"] is None
    assert sans_correction(d["question"])
    assert d["session"]["xp"] is None and d["session"]["theta"] is None and d["session"]["score"] is None

    # Réponse courte symbolique : pas de réponse attendue montrée, elle reste « à juger ».
    d = repondre(api_candidat, sid, symbolique, "x<=1", auto_evaluation=True).json()
    assert d["auto_evaluation_requise"] is False and sans_correction(d["question"])
    assert Reponse.objects.get(session_id=sid, question__cle=symbolique).correcte is None
    url = f"/api/sessions/{sid}/auto-evaluer/"
    assert api_candidat.post(url, {"cle": symbolique, "correcte": True}, format="json").status_code == 409

    detail = api_candidat.get(f"/api/sessions/{sid}/").json()
    assert detail["theta"] is None and detail["xp"] is None
    for rep in detail["reponses"]:
        assert rep["correcte"] is None and rep["theta_apres"] is None
        assert rep["solution"] is None and rep["diagnostic"] is None and sans_correction(rep["question"])
    assert api_candidat.get("/api/apprenant/erreurs/").json()["nb_fausses"] == 0
    assert api_candidat.get("/api/tableau-de-bord/").json()["matieres"]["mathematiques"]["reponses"] == 0

    # Témoin : diagnostic terminé, la correction complète est dans le bilan.
    fin = repondre(api_candidat, sid, derniere, "1").json()
    assert fin["session"]["termine"] is True and fin["correcte"] is True
    detail = api_candidat.get(f"/api/sessions/{sid}/").json()
    assert detail["score"] is not None and detail["theta"] is not None
    par_cle = {rep["question"]["cle"]: rep for rep in detail["reponses"]}
    assert par_cle[premiere]["correcte"] is False and "bonne_reponse" in par_cle[premiere]["question"]
    assert par_cle[premiere]["solution"] == "Sol." and par_cle[premiere]["diagnostic"]["categorie"] == "signe"
    assert par_cle[symbolique]["auto_evaluee"] is True and "reponse" in par_cle[symbolique]["question"]
    assert api_candidat.get("/api/apprenant/erreurs/").json()["nb_diagnostiquees"] == 1

    # L'élève se juge au bilan, une seule fois ; le score du diagnostic suit.
    assert api_candidat.post(url, {"cle": symbolique, "correcte": True}, format="json").status_code == 200
    assert Session.objects.get(pk=sid).score == pytest.approx(66.7)


def test_diagnostic_abandonne_garde_sa_correction_cachee(api_candidat, formes, fake_ia):
    r = demarrer(api_candidat, mode="diagnostic", matiere="mathematiques")
    sid, f = r.json()["id"], r.json()["forme"].lower()
    repondre(api_candidat, sid, f"ensa-2024-maths-{f}1", "0")
    assert api_candidat.post(f"/api/sessions/{sid}/abandonner/").status_code == 200
    detail = api_candidat.get(f"/api/sessions/{sid}/").json()
    assert detail["termine"] is True and detail["abandonnee"] is True
    rep = detail["reponses"][0]
    assert rep["correcte"] is None and rep["diagnostic"] is None and sans_correction(rep["question"])
    assert api_candidat.get("/api/apprenant/erreurs/").json()["nb_fausses"] == 0
    # La même forme est à refaire : elle n'a rien appris.
    assert demarrer(api_candidat, mode="diagnostic", matiere="mathematiques").json()["forme"] == f.upper()
