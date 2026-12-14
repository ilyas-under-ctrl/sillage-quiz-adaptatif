"""Classifieur de chapitre servi par le microservice IA (app/chapitres.py).

Ce qui est protégé : le top-3 est restreint à la matière de la question et ses probabilités
somment à 1 ; une question d'entraînement reçoit sa prédiction HORS PLI (pas celle du modèle
qui a mémorisé son étiquette) ; chaque prédiction est journalisée avec sa confiance ; sans point
de contrôle ou sans plongement, pas de prédiction inventée (/classement retombe sur le kNN) ;
POST /chapitres/recharger prend un nouveau point de contrôle sans redémarrer.
"""

from __future__ import annotations

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import chapitres, main, stockage
from app.similarite import Index

CODES = ["M01", "M04", "P01", "P02"]
CLES = ["ensa-2024-maths-q01", "ensa-2023-maths-q05", "ensa-2024-physique-q01", "nouvelle-maths-q01"]
VECTEURS = np.array([[1, 0, 0], [0.9, 0.1, 0], [0, 0, 1], [0, 1, 0]], np.float32)


def ecrire_point(chemin, version="lr_e5-v1", biais_m04=0.0, hors_pli=None, exactitude=0.70):
    """Un point de contrôle au format de ml.chapitres.exporter_service, en dimension 3.
    Poids : l'axe 0 pousse M01, l'axe 1 pousse M04 ; la physique (axe 2) pousse P01."""
    coef = np.array([[4, 0, 0], [0, 4, 0], [0, 0, 4], [0, 0, 0]], np.float32)
    intercept = np.array([0, biais_m04, 0, 0], np.float32)
    hors_pli = hors_pli or {"ensa-2024-maths-q01": [0.2, 0.8, 0, 0]}
    meta = {"version": version, "modele": "lr_e5", "date": "2026-12-14T03:10:09+00:00", "codes": CODES,
            "etiquettes": 3, "corrections": 0, "exactitude_hors_pli": 0.74, "precedente": None,
            "test": {"test": 1, "avant": {"exactitude": exactitude}, "apres": {"exactitude": exactitude}}}
    with open(chemin, "wb") as f:
        np.savez(f, coef=coef, intercept=intercept, classes=np.arange(4, dtype=np.int16),
                 hors_pli=np.array(list(hors_pli.values()), np.float32), hors_pli_cles=np.array(list(hors_pli)),
                 meta=np.array(json.dumps(meta)))


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(stockage, "CHEMIN", tmp_path / "ia.sqlite3")
    monkeypatch.setattr(chapitres, "CHEMIN", tmp_path / "lr_e5.npz")
    monkeypatch.setattr(chapitres, "_etat", {"charge": False, "modele": None})
    meta = {"cles": CLES, "matieres": ["mathematiques", "mathematiques", "physique", "mathematiques"],
            "chapitres": ["M01", "M01", "P01", "M04"], "modele": "factice"}
    np.savez(tmp_path / "questions.npz", vecteurs=VECTEURS, meta=np.array(json.dumps(meta)))
    monkeypatch.setattr(main, "_index", Index.charger(tmp_path / "questions.npz"))
    return TestClient(main.app)


@pytest.fixture
def avec_point(client):
    ecrire_point(chapitres.CHEMIN)
    return client


def test_top3_restreint_a_la_matiere_et_probabilites_normees(avec_point):
    d = avec_point.get("/chapitres/predire/ensa-2023-maths-q05").json()
    assert d["disponible"] and d["source"] == "modele" and d["matiere"] == "mathematiques"
    assert [t["chapitre"] for t in d["top"]] == ["M01", "M04"]          # jamais P01/P02
    assert sum(t["probabilite"] for t in d["top"]) == pytest.approx(1.0, abs=1e-3)
    assert d["chapitre"] == "M01" and d["confiance"] == d["top"][0]["probabilite"]
    # softmax restreinte à M01/M04 sur le vecteur normé (0.9, 0.1, 0) / ‖·‖
    x = np.array([0.9, 0.1]) / np.hypot(0.9, 0.1)
    assert d["confiance"] == pytest.approx(1 / (1 + np.exp(4 * x[1] - 4 * x[0])), abs=1e-3)
    phys = avec_point.get("/chapitres/predire/ensa-2024-physique-q01").json()
    assert {t["chapitre"] for t in phys["top"]} <= {"P01", "P02"} and phys["chapitre"] == "P01"


def test_question_d_entrainement_recoit_la_prediction_hors_pli(avec_point):
    # le modèle final dirait M01 (axe 0) ; la prédiction hors pli jointe au point dit M04
    d = avec_point.get("/chapitres/predire/ensa-2024-maths-q01").json()
    assert d["source"] == "hors_pli" and d["chapitre"] == "M04" and d["confiance"] == pytest.approx(0.8)
    assert d["chapitre_annote"] == "M01"


def test_chaque_prediction_est_journalisee_avec_sa_confiance(avec_point):
    d = avec_point.get("/chapitres/predire/ensa-2023-maths-q05").json()
    ligne = stockage.decisions(1)[0]
    assert ligne["id"] == d["decision_id"] and ligne["politique"] == "classement_chapitre"
    assert ligne["cle"] == "ensa-2023-maths-q05" and ligne["confiance"] == pytest.approx(d["confiance"])
    assert ligne["theta"] is None and ligne["details"]["version"] == "lr_e5-v1"
    assert [t["chapitre"] for t in ligne["details"]["top"]] == ["M01", "M04"]


def test_sans_plongement_pas_de_prediction(avec_point):
    d = avec_point.get("/chapitres/predire/inconnue-q01").json()
    assert d["disponible"] is False and "plongement" in d["raison"]
    assert stockage.decisions() == []


def test_classement_garde_sa_forme_et_utilise_le_modele(avec_point):
    d = avec_point.get("/classement/ensa-2023-maths-q05").json()
    assert {"cle", "chapitre", "confiance", "votes"} <= set(d) and d["source"] == "modele"
    assert d["chapitre"] == "M01" and list(d["votes"]) == ["M01", "M04"]


def test_sans_point_de_controle_classement_retombe_sur_le_knn(client):
    assert client.get("/chapitres/modele").json()["disponible"] is False
    assert client.get("/chapitres/predire/ensa-2023-maths-q05").json()["disponible"] is False
    d = client.get("/classement/ensa-2023-maths-q05").json()
    assert d["source"] == "knn" and d["chapitre"] == "M01" and "votes" in d
    assert stockage.decisions() == []


def test_info_du_modele(avec_point):
    d = avec_point.get("/chapitres/modele").json()
    assert d["version"] == "lr_e5-v1" and d["etiquettes_entrainement"] == 3
    assert d["date_entrainement"].startswith("2026-12-14") and d["exactitude_test"] == pytest.approx(0.70)


def test_recharger_prend_le_nouveau_point_de_controle(avec_point):
    assert avec_point.get("/chapitres/predire/nouvelle-maths-q01").json()["chapitre"] == "M04"
    assert avec_point.get("/chapitres/predire/ensa-2023-maths-q05").json()["chapitre"] == "M01"
    # réentraînement : M04 très favorisé, une autre version et un autre score de test
    ecrire_point(chapitres.CHEMIN, version="lr_e5-v2", biais_m04=10.0, exactitude=0.75)
    assert avec_point.get("/chapitres/modele").json()["version"] == "lr_e5-v1"   # pas avant le rechargement
    r = avec_point.post("/chapitres/recharger").json()
    assert r["version"] == "lr_e5-v2" and r["version_avant_rechargement"] == "lr_e5-v1"
    assert r["exactitude_test"] == pytest.approx(0.75)
    d = avec_point.get("/chapitres/predire/ensa-2023-maths-q05").json()
    assert d["version"] == "lr_e5-v2" and d["chapitre"] == "M04"
