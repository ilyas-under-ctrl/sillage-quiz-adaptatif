"""/selection avec les difficultés apprises en ligne (docs/demarrage_froid.md, « Dans le produit »).

Ce qui est protégé : les b envoyées avec la requête remplacent la b synchronisée pour les seules
politiques d'entraînement (les mesures gardent la b de référence) ; « entrainement_melange » sert
le meilleur bras de l'étude, passe du taux de réussite à l'IRT avec les compteurs reçus et
utilise l'a priori inter-sessions ; sans ces champs, la requête d'avant est inchangée.
"""

from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import main, politiques, stockage
from app.similarite import Index


def item(cle, b=0.0, chapitre="M01"):
    return {"cle": cle, "matiere": "mathematiques", "chapitre": chapitre, "a": 1.0, "b": b, "c": 0.25}


BANQUE = [item(f"q{i}", b=0.0, chapitre="M01" if i % 2 else "M02") for i in range(6)]


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(stockage, "CHEMIN", tmp_path / "ia.sqlite3")
    main._items.clear()
    monkeypatch.setattr(main, "_index", Index())
    monkeypatch.setattr(main, "_rng", np.random.default_rng(0))
    with TestClient(main.app) as c:
        assert c.post("/banque/synchroniser", json={"items": BANQUE}).json() == {"items": 6}
        yield c
    main._items.clear()


def choisir(client, politique, **corps):
    r = client.post("/selection", json={"politique": politique, "candidats": ["q0"], "session_ref": "s", **corps})
    assert r.status_code == 200, r.text
    return r.json(), client.get("/decisions", params={"session_ref": "s"}).json()[0]["details"]


@pytest.mark.parametrize("politique", ["entrainement", "entrainement_multi", "entrainement_robuste",
                                       "entrainement_melange"])
def test_les_politiques_d_entrainement_utilisent_les_b_apprises(client, politique):
    choix, details = choisir(client, politique, difficultes={"q0": 1.234})
    assert choix["cle"] == "q0" and details["b"] == pytest.approx(1.234) and details["b_en_ligne"] == 1


@pytest.mark.parametrize("politique", ["adaptatif", "diagnostic", "staircase", "aleatoire"])
def test_les_mesures_et_baselines_gardent_la_b_synchronisee(client, politique):
    _, details = choisir(client, politique, difficultes={"q0": 1.234})
    assert details["b"] == 0.0 and "b_en_ligne" not in details


def test_sans_champs_en_ligne_la_requete_d_avant_est_inchangee(client):
    _, details = choisir(client, "entrainement")
    assert details["b"] == 0.0 and "b_en_ligne" not in details


def test_entrainement_melange_transmet_les_compteurs_et_l_a_priori(client, monkeypatch):
    vus = {}
    original = politiques.select_training_robuste

    def espion(*args, **kwargs):
        vus.update(n=kwargs["n_reponses"], prior=kwargs["chapter_prior"])
        return original(*args, **kwargs)

    monkeypatch.setattr(main, "select_training_robuste", espion)
    cles = [it["cle"] for it in BANQUE]
    r = client.post("/selection", json={
        "politique": "entrainement_melange", "candidats": cles, "deja_posees": ["q0"], "reponses": [1],
        "nb_reponses": {"q1": 12, "q3": 4}, "difficultes": {"q1": 0.5},
        "a_priori": {"theta": 0.2, "se": 0.8, "chapitres": {"M01": {"theta": -0.5, "sd": 0.4}}}})
    assert r.status_code == 200, r.text
    assert r.json()["cle"] in cles[1:]
    # Ordre des clés de la banque : déjà posées puis candidates ; une clé absente compte 0 réponse.
    assert vus["n"].tolist() == [0, 12, 0, 4, 0, 0]
    assert vus["prior"] == {0: (-0.5, 0.4)}
