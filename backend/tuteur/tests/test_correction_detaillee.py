"""« Correction détaillée » : montrée après la réponse, seulement si la résolution indépendante est d'accord.

Ce qui est protégé : la correction n'apparaît dans aucune réponse de l'API avant que
l'élève ait répondu à la question dans la session ; une correction en désaccord,
incertaine ou vide n'est jamais montrée ; pendant un concours blanc elle n'apparaît
ni dans la réponse à « repondre » ni dans le détail de la session, seulement au bilan.
"""

import pytest

from banque.models import Question

from .conftest import SOLUTION, demarrer, repondre

TEXTE = "On pose $u = x - 1$"  # extrait de SOLUTION, cherché dans le corps brut des réponses


def _question(creer_question, cle="m1", verification="accord", **champs):
    return creer_question(cle, solution=SOLUTION, solution_reponse="1", verification_solution=verification, **champs)


def test_cachee_avant_la_reponse_puis_montree_apres_si_accord(api_candidat, creer_question, fake_ia):
    _question(creer_question)
    r = demarrer(api_candidat, mode="entrainement")
    assert r.status_code == 201
    sid = r.json()["id"]
    assert "solution" not in r.json()["question_courante"] and TEXTE not in r.content.decode()
    detail = api_candidat.get(f"/api/sessions/{sid}/")
    assert TEXTE not in detail.content.decode()
    # La fiche publique et l'essai libre de la banque ne la donnent pas non plus.
    assert TEXTE not in api_candidat.get("/api/questions/m1/").content.decode()

    d = repondre(api_candidat, sid, "m1", "0")
    assert d.status_code == 200 and d.json()["correcte"] is False
    assert d.json()["solution"] == SOLUTION
    assert "solution" not in d.json()["question"]           # la banque reste inchangée
    reponses = api_candidat.get(f"/api/sessions/{sid}/").json()["reponses"]
    assert [r["solution"] for r in reponses] == [SOLUTION]


@pytest.mark.parametrize("verification, solution", [("desaccord", SOLUTION), ("incertain", SOLUTION),
                                                    ("", SOLUTION), ("accord", "  ")])
def test_jamais_montree_sans_accord(api_candidat, creer_question, fake_ia, verification, solution):
    creer_question("m1", solution=solution, verification_solution=verification)
    sid = demarrer(api_candidat, mode="lecon", chapitre="M01").json()["id"]
    d = repondre(api_candidat, sid, "m1", "1")
    assert d.status_code == 200
    assert d.json()["solution"] is None and TEXTE not in d.content.decode()
    detail = api_candidat.get(f"/api/sessions/{sid}/")
    assert detail.json()["reponses"][0]["solution"] is None and TEXTE not in detail.content.decode()


def test_montree_avec_l_auto_evaluation_d_une_reponse_symbolique(api_candidat, creer_question, fake_ia):
    _question(creer_question, type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None,
              reponse="]-\\infty;1]", reponse_numerique=None)
    sid = demarrer(api_candidat, mode="entrainement").json()["id"]
    d = repondre(api_candidat, sid, "m1", "x<=1").json()
    assert d["auto_evaluation_requise"] is True
    assert d["solution"] == SOLUTION


def test_concours_blanc_cachee_pendant_l_epreuve_montree_au_bilan(api_candidat, creer_question, fake_ia):
    _question(creer_question, cle="ensa-2025-maths-q01", annee=2025)
    _question(creer_question, cle="ensa-2025-maths-q02", annee=2025)
    r = demarrer(api_candidat, mode="concours_blanc", sujet="ensa-2025-maths")
    assert r.status_code == 201
    sid = r.json()["id"]
    d = repondre(api_candidat, sid, "ensa-2025-maths-q01", "1")
    assert d.status_code == 200 and d.json()["solution"] is None and TEXTE not in d.content.decode()
    pendant = api_candidat.get(f"/api/sessions/{sid}/")
    assert pendant.json()["termine"] is False
    assert pendant.json()["reponses"][0]["solution"] is None and TEXTE not in pendant.content.decode()

    # Copie rendue : le bilan montre la correction des questions répondues.
    assert api_candidat.post(f"/api/sessions/{sid}/abandonner/").status_code == 200
    apres = api_candidat.get(f"/api/sessions/{sid}/").json()
    assert apres["termine"] is True
    assert [r["solution"] for r in apres["reponses"]] == [SOLUTION]


def test_derniere_reponse_d_un_concours_blanc_sans_correction_dans_la_reponse(api_candidat, creer_question, fake_ia):
    _question(creer_question, cle="ensa-2025-maths-q01", annee=2025)
    sid = demarrer(api_candidat, mode="concours_blanc", sujet="ensa-2025-maths").json()["id"]
    d = repondre(api_candidat, sid, "ensa-2025-maths-q01", "1").json()
    assert d["session"]["termine"] is True and d["solution"] is None
    assert api_candidat.get(f"/api/sessions/{sid}/").json()["reponses"][0]["solution"] == SOLUTION
