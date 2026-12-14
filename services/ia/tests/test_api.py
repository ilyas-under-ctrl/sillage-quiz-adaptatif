"""API du microservice IA (FastAPI), testée avec TestClient sur une base SQLite temporaire.

Ce qui est protégé : la banque synchronisée survit à un redémarrage et est
remplacée (pas cumulée) ; chaque politique renvoie une question autorisée ;
l'évaluation adaptative s'arrête dès que l'erreur standard passe sous 0,5 ou
au nombre maximal de questions ; le diagnostic respecte l'ordre imposé ; une
clé inconnue est refusée (422) ; chaque décision est journalisée.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import main, stockage
from app.similarite import Index

POLITIQUES = ["adaptatif", "entrainement", "entrainement_multi", "entrainement_chapitre",
              "aleatoire", "staircase", "chapitre", "diagnostic"]


def item(cle, b=0.0, a=1.0, c=0.25, chapitre="M01", matiere="mathematiques"):
    return {"cle": cle, "matiere": matiere, "chapitre": chapitre, "a": a, "b": b, "c": c}


BANQUE = [item(f"q{i}", b=b, chapitre="M01" if i % 2 else "M02") for i, b in enumerate([-2, -1, -0.5, 0, 0.5, 1, 2])]


@pytest.fixture
def base(monkeypatch, tmp_path):
    chemin = tmp_path / "ia.sqlite3"
    monkeypatch.setattr(stockage, "CHEMIN", chemin)
    main._items.clear()
    monkeypatch.setattr(main, "_index", Index())
    monkeypatch.setattr(main, "_rng", np.random.default_rng(0))
    yield chemin
    main._items.clear()


@pytest.fixture
def client(base):
    return TestClient(main.app)


@pytest.fixture
def banque(client):
    assert client.post("/banque/synchroniser", json={"items": BANQUE}).json() == {"items": len(BANQUE)}
    return client


def selection(client, politique="adaptatif", deja=(), reponses=(), candidats=None, nb_max=20, ref="s1"):
    return client.post("/selection", json={
        "politique": politique, "session_ref": ref, "deja_posees": list(deja), "reponses": list(reponses),
        "candidats": [it["cle"] for it in BANQUE] if candidats is None else candidats, "nb_max": nb_max})


# ------------------------------------------------------------------ synchronisation
def test_synchroniser_persiste_dans_la_base_du_service(client, base):
    r = client.post("/banque/synchroniser", json={"items": BANQUE})
    assert r.status_code == 200 and r.json() == {"items": 7}
    assert base.exists()
    assert sorted(stockage.charger_items(), key=lambda i: i["cle"]) == sorted(
        [{**it, "a": float(it["a"]), "b": float(it["b"])} for it in BANQUE], key=lambda i: i["cle"])
    assert client.get("/sante").json()["items"] == 7


def test_synchroniser_remplace_la_banque_precedente(banque):
    assert banque.post("/banque/synchroniser", json={"items": [item("q0"), item("nouvelle")]}).json() == {"items": 2}
    assert {i["cle"] for i in stockage.charger_items()} == {"q0", "nouvelle"}
    assert selection(banque, candidats=["q3"]).status_code == 422          # q3 n'existe plus
    assert selection(banque, candidats=["nouvelle"]).json()["cle"] == "nouvelle"


def test_la_banque_est_rechargee_au_redemarrage(banque):
    main._items.clear()                       # « redémarrage » : la mémoire est vide
    with TestClient(main.app) as neuf:        # le lifespan relit la base SQLite
        assert neuf.get("/sante").json()["items"] == 7
        assert selection(neuf).status_code == 200


@pytest.mark.parametrize("mauvais", [item("x", c=1.0), item("x", c=-0.1), {"cle": "x", "matiere": "m"}])
def test_synchroniser_refuse_un_item_invalide_sans_toucher_la_banque(banque, mauvais):
    r = banque.post("/banque/synchroniser", json={"items": [mauvais]})
    assert r.status_code == 422
    assert len(stockage.charger_items()) == 7


# ------------------------------------------------------------------ sélection
@pytest.mark.parametrize("politique", POLITIQUES)
def test_chaque_politique_renvoie_une_candidate_non_posee(banque, politique):
    candidats = ["q1", "q2", "q3", "q4", "q5"]
    for graine in range(5):
        main._rng = np.random.default_rng(graine)
        r = selection(banque, politique, deja=["q1"], reponses=[1.0], candidats=candidats)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["cle"] in {"q2", "q3", "q4", "q5"} and d["termine"] is False
        assert d["politique"] == politique and isinstance(d["decision_id"], int)
        assert 0.0 <= d["confiance"] <= 1.0 and d["se"] > 0


def test_adaptatif_choisit_une_question_proche_du_niveau(client):
    b = [-3, -2, -0.1, 0.0, 0.1, 2, 3]
    client.post("/banque/synchroniser", json={"items": [item(f"i{k}", b=v, c=0.0) for k, v in enumerate(b)]})
    for graine in range(10):
        main._rng = np.random.default_rng(graine)
        r = client.post("/selection", json={"politique": "adaptatif", "candidats": [f"i{k}" for k in range(7)]})
        assert r.json()["cle"] in {"i2", "i3", "i4"}       # information maximale autour de theta = 0


def test_adaptatif_s_arrete_quand_l_erreur_standard_passe_sous_0_5(client):
    banque = [item(f"d{k}", b=v, a=3.0, c=0.0) for k, v in enumerate(np.linspace(-1, 1, 12))]
    client.post("/banque/synchroniser", json={"items": banque})
    candidats = [it["cle"] for it in banque]
    deja, reponses = [], []
    while True:
        d = client.post("/selection", json={"politique": "adaptatif", "deja_posees": deja, "reponses": reponses,
                                            "candidats": candidats, "nb_max": 20}).json()
        if d["termine"]:
            break
        assert d["se"] > main.SE_ARRET or not deja          # on ne continue pas après le seuil
        deja.append(d["cle"])
        reponses.append(float(len(deja) % 2))
    assert d["cle"] is None and d["se"] <= main.SE_ARRET
    assert 0 < len(deja) < 20
    # contrôle : la même histoire en tirage aléatoire ne s'arrête pas sur l'erreur standard
    d = client.post("/selection", json={"politique": "aleatoire", "deja_posees": deja, "reponses": reponses,
                                        "candidats": candidats, "nb_max": 20}).json()
    assert d["termine"] is False


@pytest.mark.parametrize("politique", POLITIQUES)
def test_toute_politique_s_arrete_a_nb_max(banque, politique):
    deja = ["q0", "q1", "q2"]
    avant = selection(banque, politique, deja=deja[:2], reponses=[0.0, 1.0], nb_max=3).json()
    assert avant["termine"] is False
    d = selection(banque, politique, deja=deja, reponses=[0.0, 1.0, 0.0], nb_max=3).json()
    assert d["termine"] is True and d["cle"] is None


def test_entrainement_par_defaut_est_la_variante_trois_chapitres(client):
    # Chapitre M01 seul, faible après deux échecs, sans question proche de 0,7 ; M02 et M03 en ont une.
    items = [item("f1", b=0.0, chapitre="M01"), item("f2", b=0.0, chapitre="M01"), item("f3", b=3.0, chapitre="M01"),
             item("g1", b=-0.85, chapitre="M02"), item("h1", b=-0.85, chapitre="M03"), item("k1", b=3.0, chapitre="M04")]
    client.post("/banque/synchroniser", json={"items": items})
    corps = {"session_ref": "s1", "deja_posees": ["f1", "f2"], "reponses": [0.0, 0.0],
             "candidats": [it["cle"] for it in items]}
    choix = {}
    for politique in ("entrainement", "entrainement_multi", "entrainement_chapitre"):
        main._rng = np.random.default_rng(0)
        choix[politique] = client.post("/selection", json={"politique": politique, **corps}).json()["cle"]
    assert choix["entrainement"] == choix["entrainement_multi"]
    assert choix["entrainement_chapitre"] == "f3"            # ancienne politique : chapitre le plus faible seul
    assert choix["entrainement"] in {"g1", "h1", "f3"}       # variante : trois chapitres faibles, jamais M04


def test_selection_termine_quand_il_ne_reste_aucune_candidate(banque):
    d = selection(banque, "entrainement", deja=["q1"], reponses=[1.0], candidats=["q1"]).json()
    assert d["termine"] is True and d["cle"] is None


def test_diagnostic_respecte_l_ordre_impose(banque):
    ordre = ["q5", "q0", "q3", "q6"]
    deja, vus = [], []
    for _ in range(len(ordre)):
        d = selection(banque, "diagnostic", deja=deja, reponses=[1.0] * len(deja), candidats=ordre).json()
        vus.append(d["cle"])
        deja.append(d["cle"])
    assert vus == ordre
    assert selection(banque, "diagnostic", deja=deja, reponses=[1.0] * 4, candidats=ordre).json()["termine"] is True


@pytest.mark.parametrize("corps", [
    {"politique": "adaptatif", "candidats": ["q1", "inconnue"]},
    {"politique": "adaptatif", "deja_posees": ["inconnue"], "reponses": [1.0], "candidats": ["q1"]},
    {"politique": "adaptatif", "deja_posees": ["q1"], "reponses": [], "candidats": ["q2"]},   # longueurs
    {"politique": "adaptatif", "candidats": []},
    {"politique": "magique", "candidats": ["q1"]},
    {"politique": "adaptatif"},                                                              # candidats requis
])
def test_selection_invalide_422_sans_journaliser(banque, corps):
    assert banque.post("/selection", json=corps).status_code == 422
    assert banque.get("/decisions").json() == []


# ------------------------------------------------------------------ estimation
def test_estimation_forme_et_sens(banque):
    cles = ["q1", "q2", "q3", "q4"]
    justes = banque.post("/estimation", json={"cles": cles, "reponses": [1, 1, 1, 1]}).json()
    faux = banque.post("/estimation", json={"cles": cles, "reponses": [0, 0, 0, 0]}).json()
    assert set(justes) == {"theta", "se", "confiance", "chapitres"}
    assert justes["theta"] > 0 > faux["theta"]
    assert 0 < justes["se"] < 1 and 0 < justes["confiance"] < 1
    assert set(justes["chapitres"]) == {"M01", "M02"}


def test_estimation_sans_reponse_reste_l_a_priori(banque):
    vide = banque.post("/estimation", json={"cles": [], "reponses": []}).json()
    assert vide == {"theta": 0.0, "se": 1.0, "confiance": 0.0, "chapitres": {}}
    nsp = banque.post("/estimation", json={"cles": ["q1", "q2"], "reponses": [None, None]}).json()
    assert nsp["theta"] == pytest.approx(0.0, abs=1e-6) and nsp["se"] == pytest.approx(1.0, abs=1e-3)


@pytest.mark.parametrize("corps", [{"cles": ["inconnue"], "reponses": [1]}, {"cles": ["q1"], "reponses": []}])
def test_estimation_invalide_422(banque, corps):
    assert banque.post("/estimation", json=corps).status_code == 422


# ------------------------------------------------------------------ calibration
def test_calibration_forme_et_sens(client):
    rng = np.random.default_rng(1)
    facile, difficile = rng.random(60) < 0.9, rng.random(60) < 0.2
    matrice = [[float(f), float(d), None] for f, d in zip(facile, difficile)]
    r = client.post("/calibration", json={"cles": ["f", "d", "jamais"], "matrice": matrice,
                                          "b_prior": [0.0, 0.0, 0.5], "c": [0.0, 0.0, 0.0]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["cles"] == ["f", "d", "jamais"]
    assert len(d["b"]) == len(d["se"]) == len(d["confiance"]) == 3 and isinstance(d["iterations"], int)
    assert d["b"][0] < d["b"][1]                              # la question réussie est la plus facile
    assert d["b"][2] == pytest.approx(0.5, abs=0.05)         # sans réponse : reste à l'a priori
    assert d["confiance"][2] < min(d["confiance"][:2])
    assert all(0 <= c <= 1 for c in d["confiance"])


def test_calibration_colonnes_incoherentes_422(client):
    r = client.post("/calibration", json={"cles": ["a", "b"], "matrice": [[1, 0, 1]], "b_prior": [0, 0], "c": [0, 0]})
    assert r.status_code == 422


@pytest.mark.parametrize("corps", [
    {"cles": ["a", "b"], "matrice": [[1, 0], [1]], "b_prior": [0, 0], "c": [0, 0]},
    {"cles": ["a", "b"], "matrice": [[1, 0], [0, 1]], "b_prior": [0, 0, 0], "c": [0, 0]},
    {"cles": ["a", "b"], "matrice": [[1, 0], [0, 1]], "b_prior": [0, 0], "c": [0, 0, 0]},
])
def test_calibration_dimensions_incoherentes_422(base, corps):
    client = TestClient(main.app, raise_server_exceptions=False)
    assert client.post("/calibration", json=corps).status_code == 422


def test_synchroniser_cles_en_double_422_sans_perdre_la_banque(banque):
    client = TestClient(main.app, raise_server_exceptions=False)
    r = client.post("/banque/synchroniser", json={"items": [item("z"), item("z")]})
    assert r.status_code == 422
    assert len(stockage.charger_items()) == 7 and len(main._items) == 7


# ------------------------------------------------------------------ similaires
@pytest.fixture
def index_factice(tmp_path, monkeypatch):
    """Un petit questions.npz au format de pipeline/plongements.py."""
    cles = ["ensa-2024-maths-q01", "ensa-2024-maths-q02", "ensa-2023-maths-q05", "ensam-2022-maths-q03",
            "ensa-2024-physique-q01"]
    vecteurs = np.array([[1, 0, 0], [1, 0, 0], [0.9, 0.1, 0], [0.5, 0.5, 0], [1, 0, 0]], np.float32)
    meta = {"cles": cles, "matieres": ["mathematiques"] * 4 + ["physique"],
            "chapitres": ["M01", "M01", "M01", "M04", "P01"], "modele": "factice"}
    chemin = tmp_path / "questions.npz"
    np.savez(chemin, vecteurs=vecteurs, meta=np.array(json.dumps(meta)))
    index = Index.charger(chemin)
    monkeypatch.setattr(main, "_index", index)
    return index


def test_similaires_autres_sujets_meme_matiere_par_score(client, index_factice):
    d = client.get("/similaires/ensa-2024-maths-q01").json()
    assert d["disponible"] is True
    # q02 est du même sujet (exclue), la question de physique est d'une autre matière (exclue)
    assert [s["cle"] for s in d["similaires"]] == ["ensa-2023-maths-q05", "ensam-2022-maths-q03"]
    scores = [s["score"] for s in d["similaires"]]
    assert scores == sorted(scores, reverse=True) and scores[0] == pytest.approx(0.9939, abs=1e-3)
    assert [s["cle"] for s in client.get("/similaires/ensa-2024-maths-q01?k=1").json()["similaires"]] == [
        "ensa-2023-maths-q05"]
    assert client.get("/similaires/inconnue").json()["similaires"] == []
    assert client.get("/sante").json()["plongements"] == 5


def test_similaires_sans_index_disponible_false(client):
    assert client.get("/similaires/q1").json() == {"cle": "q1", "similaires": [], "disponible": False}


def test_classement_vote_des_voisins(client, index_factice):
    d = client.get("/classement/ensa-2024-maths-q01").json()
    assert d["chapitre"] == "M01" and 0.5 < d["confiance"] <= 1.0
    assert set(d["votes"]) == {"M01", "M04"}


# ------------------------------------------------------------------ journal des décisions
def test_un_test_ne_peut_pas_journaliser_dans_la_vraie_base(base, monkeypatch):
    vraie = Path(stockage.__file__).resolve().parents[1] / "ia.sqlite3"
    monkeypatch.setattr(stockage, "CHEMIN", vraie)
    with pytest.raises(AssertionError, match="vraie base"):
        stockage.journaliser("adaptatif", "garde-fou", "q0", 0.0, 1.0, 0.0, 1, {})
    monkeypatch.setattr(stockage, "CHEMIN", base)          # témoin : la base temporaire reste utilisable
    assert stockage.journaliser("adaptatif", "garde-fou", "q0", 0.0, 1.0, 0.0, 1, {}) == 1
    assert stockage.decisions(session_ref="garde-fou")[0]["cle"] == "q0"


def test_le_journal_des_decisions_grandit_et_se_filtre(banque):
    assert banque.get("/decisions").json() == []
    d1 = selection(banque, "adaptatif", ref="session-1").json()
    d2 = selection(banque, "entrainement", ref="session-2").json()
    fin = selection(banque, "aleatoire", deja=["q0"], reponses=[1.0], candidats=["q0"], ref="session-2").json()
    journal = banque.get("/decisions").json()
    assert [j["id"] for j in journal] == [fin["decision_id"], d2["decision_id"], d1["decision_id"]]
    assert journal[2]["cle"] == d1["cle"] and journal[2]["politique"] == "adaptatif"
    assert journal[2]["nb_candidats"] == 7 and journal[2]["details"]["n"] == 0
    assert journal[0]["cle"] is None and journal[0]["details"] == {"arret": True, "n": 1}
    assert [j["session_ref"] for j in banque.get("/decisions?session_ref=session-2").json()] == ["session-2"] * 2
    assert len(banque.get("/decisions?limite=1").json()) == 1
