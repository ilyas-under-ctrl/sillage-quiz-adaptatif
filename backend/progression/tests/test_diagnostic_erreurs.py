"""Diagnostic des mauvaises options : l'élève voit pourquoi l'option choisie est fausse.

Seulement sur un QCM dont la réponse est confirmée par la résolution indépendante, jamais
pendant un concours blanc non rendu (ni dans la réponse, ni dans le détail de la session,
ni dans le profil d'erreurs), et le profil d'erreurs agrège les catégories.
"""

from banque.models import Question
from quiz.models import Session

from .conftest import demarrer, repondre

DIAG = {
    "0": {"erreur": "Oubli du signe", "categorie": "signe", "retour": "Regarde le signe de $x$.", "plausible": True},
    "2": {"erreur": "Formule de dérivée inversée", "categorie": "formule", "retour": "Revois $(u/v)'$.",
          "plausible": True},
}


def qcm(creer_question, cle, **champs):
    return creer_question(cle, verification_solution=Question.Verification.ACCORD, solution="Sol.",
                          diagnostics_options=DIAG, **champs)


def test_option_fausse_diagnostiquee_apres_la_reponse(api_candidat, creer_question, fake_ia):
    qcm(creer_question, "ensa-2024-maths-q01")
    sid = demarrer(api_candidat, mode="chapitre", matiere="mathematiques", chapitre="M01").json()["id"]
    d = repondre(api_candidat, sid, "ensa-2024-maths-q01", "2").json()
    assert d["correcte"] is False
    assert d["diagnostic"] == {"erreur": "Formule de dérivée inversée", "categorie": "formule",
                               "retour": "Revois $(u/v)'$."}
    detail = api_candidat.get(f"/api/sessions/{sid}/").json()
    assert detail["reponses"][0]["diagnostic"]["categorie"] == "formule"

    profil = api_candidat.get("/api/apprenant/erreurs/").json()
    assert profil["nb_fausses"] == 1 and profil["nb_diagnostiquees"] == 1
    assert profil["categories"][0]["categorie"] == "formule" and profil["categories"][0]["part"] == 1.0
    assert profil["categories"][0]["chapitres"] == [{"code": "M01", "nom": "Limites", "n": 1}]


def test_pas_de_diagnostic_sans_confirmation_ni_pour_une_bonne_reponse(api_candidat, creer_question, fake_ia):
    # Réponse non confirmée : l'option « fausse » pourrait être la bonne.
    creer_question("ensa-2024-maths-q01", diagnostics_options=DIAG,
                   verification_solution=Question.Verification.DESACCORD)
    sid = demarrer(api_candidat, mode="chapitre", matiere="mathematiques", chapitre="M01").json()["id"]
    assert repondre(api_candidat, sid, "ensa-2024-maths-q01", "2").json()["diagnostic"] is None
    assert api_candidat.get("/api/apprenant/erreurs/").json()["nb_diagnostiquees"] == 0

    qcm(creer_question, "ensa-2024-maths-q02", chapitre_id="M02")
    sid = demarrer(api_candidat, mode="chapitre", matiere="mathematiques", chapitre="M02").json()["id"]
    d = repondre(api_candidat, sid, "ensa-2024-maths-q02", "1").json()   # bonne réponse
    assert d["correcte"] is True and d["diagnostic"] is None


def test_concours_blanc_ne_revele_aucun_diagnostic_avant_la_copie_rendue(api_candidat, creer_question, fake_ia):
    for i in range(3):
        qcm(creer_question, f"ensam-2014-maths-q0{i + 1}", concours="ENSAM", annee=2014)
    sid = demarrer(api_candidat, mode="concours_blanc", sujet="ensam-2014-maths").json()["id"]
    d = repondre(api_candidat, sid, "ensam-2014-maths-q01", "2").json()   # option fausse diagnostiquée
    assert d["diagnostic"] is None
    assert all(r["diagnostic"] is None for r in api_candidat.get(f"/api/sessions/{sid}/").json()["reponses"])
    assert api_candidat.get("/api/apprenant/erreurs/").json() == {"nb_fausses": 0, "nb_diagnostiquees": 0,
                                                                  "categories": []}
    # Témoin : copie rendue, le diagnostic apparaît dans le bilan et le profil.
    repondre(api_candidat, sid, "ensam-2014-maths-q02", "1")
    repondre(api_candidat, sid, "ensam-2014-maths-q03", "1")
    assert Session.objects.get(pk=sid).termine
    detail = api_candidat.get(f"/api/sessions/{sid}/").json()
    premiere = next(r for r in detail["reponses"] if r["ordre"] == 1)
    assert premiere["diagnostic"]["categorie"] == "formule"
    assert api_candidat.get("/api/apprenant/erreurs/").json()["nb_diagnostiquees"] == 1
