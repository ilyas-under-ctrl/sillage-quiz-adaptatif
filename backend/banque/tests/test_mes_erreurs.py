"""Banque, filtre « Mes erreurs » : les questions que l'élève a ratées et pas encore réussies depuis.

La liste est propre à chaque élève ; une réponse juste plus récente retire la question.
"""

import pytest

from quiz.models import Reponse, Session


@pytest.fixture
def repondre(db):
    def fabrique(utilisateur, question, correcte, auto_evaluee=False):
        session = Session.objects.create(utilisateur=utilisateur, mode="entrainement", matiere_id="mathematiques",
                                         termine=True)
        return Reponse.objects.create(session=session, question=question, ordre=1, correcte=correcte,
                                      auto_evaluee=auto_evaluee, xp=0)

    return fabrique


def cles(r):
    assert r.status_code == 200, r.content
    return sorted(q["cle"] for q in r.json()["results"])


def test_mes_erreurs(api_candidat, candidat, creer_utilisateur, creer_question, repondre):
    fausse, inconnue, reprise, juste, rattee_puis_reussie, en_attente, jamais = (
        creer_question(c) for c in ("Q-FAUSSE", "Q-INCONNUE", "Q-REPRISE", "Q-JUSTE", "Q-REUSSIE", "Q-ATTENTE",
                                    "Q-JAMAIS"))
    repondre(candidat, fausse, False)
    repondre(candidat, inconnue, None)                           # « je ne sais pas »
    repondre(candidat, reprise, True)
    repondre(candidat, reprise, False)                           # juste puis fausse : à reprendre
    repondre(candidat, juste, True)
    repondre(candidat, rattee_puis_reussie, False)
    repondre(candidat, rattee_puis_reussie, True)                # réussie depuis : sortie de la liste
    repondre(candidat, en_attente, None, auto_evaluee=True)      # pas encore jugée
    autre = creer_utilisateur("autre")
    repondre(autre, jamais, False)                               # l'erreur d'un autre élève

    assert cles(api_candidat.get("/api/questions/?erreurs=true")) == ["Q-FAUSSE", "Q-INCONNUE", "Q-REPRISE"]
    assert len(cles(api_candidat.get("/api/questions/"))) == 7   # contrôle : sans le filtre, tout est là


def test_mes_erreurs_se_combine_aux_autres_filtres(api_candidat, candidat, creer_question, repondre):
    repondre(candidat, creer_question("Q-M01", chapitre_id="M01"), False)
    repondre(candidat, creer_question("Q-M02", chapitre_id="M02"), False)
    assert cles(api_candidat.get("/api/questions/?erreurs=true&chapitre=M02")) == ["Q-M02"]


@pytest.mark.parametrize("matiere, attendu", [("mathematiques", ["Q-MATHS"]), ("physique-chimie", ["Q-PHYS"])])
def test_mes_erreurs_par_matiere(api_candidat, candidat, creer_question, repondre, matiere, attendu):
    """Le filtre Matière passe par questions_utilisables : le filtre doit s'y appliquer aussi."""
    repondre(candidat, creer_question("Q-MATHS", statut="valide"), False)
    repondre(candidat, creer_question("Q-PHYS", statut="valide", matiere_id="physique", chapitre_id="P01"), False)
    creer_question("Q-MATHS-SANS-ERREUR", statut="valide")
    assert cles(api_candidat.get(f"/api/questions/?erreurs=true&matiere={matiere}")) == attendu
