"""Tableau de bord du candidat : forme de la réponse pour un nouveau compte, puis après des sessions.

Un nouveau candidat doit voir un état vide explicite (None, listes vides) et non
des zéros trompeurs ; après une session, ses niveaux, forces et faiblesses
reflètent ce qu'il a réellement répondu.
"""

import pytest

from banque.models import Question

CLES_MATIERE = {
    "theta", "se", "historique", "chapitres", "points_faibles", "points_forts", "recommandation", "reponses",
    "taux_reussite", "sans_reponse", "temps_moyen_ms", "diagnostic", "score_estime",
}


def jouer(client, mode, reponses, **donnees):
    """Démarre une session et répond dans l'ordre : True juste, False faux, None « je ne sais pas »."""
    r = client.post("/api/sessions/", {"matiere": "mathematiques", "mode": mode, **donnees}, format="json")
    assert r.status_code == 201, r.content
    sid, courante = r.json()["id"], r.json()["question_courante"]["cle"]
    for i, juste in enumerate(reponses):
        q = Question.objects.get(cle=courante)
        saisie = None if juste is None else str(q.bonne_reponse if juste else (q.bonne_reponse + 1) % 4)
        corps = client.post(f"/api/sessions/{sid}/repondre/",
                            {"cle": courante, "reponse": saisie, "temps_ms": 1000 * (i + 1)}, format="json").json()
        courante = (corps["session"]["question_courante"] or {}).get("cle")
    assert courante is None, "la session devait se terminer"
    return sid


def test_nouveau_candidat_etat_vide_explicite(api_candidat, candidat, db):
    r = api_candidat.get("/api/tableau-de-bord/")
    assert r.status_code == 200
    data = r.json()
    assert set(data) == {"matieres", "sessions_recentes"}
    assert data["sessions_recentes"] == []
    assert set(data["matieres"]) == {"mathematiques", "physique-chimie"}
    for m in data["matieres"].values():
        assert set(m) == CLES_MATIERE
        assert m["theta"] is None and m["se"] is None and m["recommandation"] is None
        assert m["historique"] == m["chapitres"] == m["points_faibles"] == m["points_forts"] == []
        assert m["reponses"] == 0 and m["sans_reponse"] == 0
        assert m["taux_reussite"] is None and m["temps_moyen_ms"] is None
        assert m["score_estime"] is None                        # pas de θ, pas de score estimé
        # Banque vide : aucune forme diagnostique, donc aucun diagnostic proposé.
        assert m["diagnostic"] == {"faits": [], "prochaine_forme": None, "gain": None}


def test_diagnostic_propose_seulement_si_la_matiere_a_des_formes(api_candidat, candidat, creer_question, db):
    creer_question("fa", forme="A")
    creer_question("fb", forme="B")
    data = api_candidat.get("/api/tableau-de-bord/").json()["matieres"]
    premiere = "A" if candidat.pk % 2 == 0 else "B"
    assert data["mathematiques"]["diagnostic"]["prochaine_forme"] == premiere
    assert data["physique-chimie"]["diagnostic"]["prochaine_forme"] is None
    r = api_candidat.post("/api/sessions/", {"mode": "diagnostic", "matiere": "physique-chimie"}, format="json")
    assert r.status_code == 404


def test_tableau_de_bord_exige_une_connexion(api, db):
    assert api.get("/api/tableau-de-bord/").status_code == 401


def test_apres_une_session_niveau_chapitres_et_statistiques(api_candidat, creer_question, fake_ia):
    creer_question("q1")
    creer_question("q2", chapitre_id="M02")
    creer_question("q3")
    fake_ia.chapitres = {"M01": 0.4, "M02": -0.3}
    jouer(api_candidat, "adaptatif", [True, False, None])

    data = api_candidat.get("/api/tableau-de-bord/").json()
    maths = data["matieres"]["mathematiques"]
    assert maths["theta"] == pytest.approx(0.0)          # estimation du (faux) moteur : 1 juste, 1 faux
    assert maths["se"] == pytest.approx(0.6)
    assert [h["session__mode"] for h in maths["historique"]] == ["adaptatif"]
    assert maths["reponses"] == 3 and maths["sans_reponse"] == 1
    assert maths["taux_reussite"] == pytest.approx(33.3)
    assert maths["temps_moyen_ms"] == 2000
    chapitres = {c["code"]: c for c in maths["chapitres"]}
    assert chapitres["M01"] == {"code": "M01", "nom": "Limites", "theta": 0.4, "n": 2, "justes": 1}
    assert chapitres["M02"] == {"code": "M02", "nom": "Dérivation", "theta": -0.3, "n": 1, "justes": 0}
    assert [c["code"] for c in maths["points_faibles"]] == ["M02"]      # disjoints
    assert [c["code"] for c in maths["points_forts"]] == ["M01"]
    assert maths["recommandation"]["code"] == "M02"

    pc = data["matieres"]["physique-chimie"]
    assert pc["theta"] is None and pc["reponses"] == 0     # les maths ne débordent pas sur la physique
    assert len(data["sessions_recentes"]) == 1 and data["sessions_recentes"][0]["termine"] is True


def test_gain_entre_les_deux_diagnostics(api_candidat, candidat, creer_question, fake_ia):
    for i in range(2):
        creer_question(f"a{i}", forme="A")
        creer_question(f"b{i}", forme="B")
    jouer(api_candidat, "diagnostic", [False, False])
    jouer(api_candidat, "diagnostic", [True, True])
    diag = api_candidat.get("/api/tableau-de-bord/").json()["matieres"]["mathematiques"]["diagnostic"]
    assert diag["faits"] == ["A", "B"]
    assert diag["prochaine_forme"] is None
    assert diag["gain"] == {"initial": 0.0, "final": 100.0, "gain": 100.0, "hake": 1.0}
