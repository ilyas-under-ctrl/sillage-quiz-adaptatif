"""Tests des astuces : normalisation des noms, plis groupés (les doublons ne sont jamais séparés),
métriques sur données jouets. Aucun modèle n'est chargé.

Lancer depuis la racine : python -m pytest ml/tests/test_astuces.py -q
"""

from __future__ import annotations

from collections import Counter

import numpy as np
import pytest

from ml.astuces import classifieur as K
from ml.astuces import commun as C
from ml.astuces import taxonomie as T

# ---------------------------------------------------------------- normalisation


@pytest.mark.parametrize("a, b", [
    ("Théorème des gendarmes", "theoreme des  GENDARMES !"),
    ("Conservation de l'énergie mécanique", "Conservation de l’énergie mécanique."),
    ("Binôme de Newton avec a=b=1", "binome de newton avec a = b = 1"),
    ("Intégration par parties (IPP)", "integration par parties - ipp"),
])
def test_normaliser_fusionne_les_variantes(a, b):
    assert C.normaliser(a) == C.normaliser(b)


def test_normaliser_garde_ce_qui_distingue():
    assert C.normaliser("Loi des mailles") != C.normaliser("Loi des nœuds")
    assert C.normaliser("Dérivée d'ordre 2") != C.normaliser("Dérivée d'ordre 3")
    assert C.normaliser("") == ""


def test_unites_fusionnent_doublons_exacts_par_famille():
    questions = {"q1": {"matiere": "mathematiques", "chapitre": "M01"},
                 "q2": {"matiere": "mathematiques", "chapitre": "M02"},
                 "q3": {"matiere": "physique", "chapitre": "P01"}}
    astuces = {
        "q1": {"astuces": [{"nom": "Théorème des gendarmes", "description": "d1", "role": "cle"}]},
        "q2": {"astuces": [{"nom": "theoreme des gendarmes", "description": "d2", "role": "routine"}]},
        "q3": {"astuces": [{"nom": "Théorème des gendarmes", "description": "d3", "role": "cle"}]},
    }
    unites = T.construire_unites(astuces, questions)
    assert len(unites) == 2  # maths fusionnées, la physique reste à part
    maths = next(u for u in unites if u.famille == "maths")
    assert maths.questions == {"q1", "q2"} and len(maths.mentions) == 2
    assert maths.description == "d1"  # nom le plus fréquent à égalité : rôle clé d'abord


# ---------------------------------------------------------------- groupes et plis


def test_plis_groupes_ne_separent_jamais_doublons_ni_exercices():
    rng = np.random.default_rng(0)
    cles = [f"q{i}" for i in range(300)]
    doublons = [(f"q{a}", f"q{b}") for a, b in rng.integers(0, 300, (60, 2)) if a != b]
    exercice = {c: f"ex{i // 4}" if i % 3 == 0 else "" for i, c in enumerate(cles)}
    groupes = C.groupes_questions(cles, doublons, exercice)
    plis = C.plis_groupes(groupes, 5, graine=1)
    pos = {c: i for i, c in enumerate(cles)}
    for a, b in doublons:
        assert plis[pos[a]] == plis[pos[b]]
    par_ex = {}
    for c, e in exercice.items():
        if e:
            par_ex.setdefault(e, set()).add(plis[pos[c]])
    assert all(len(s) == 1 for s in par_ex.values())
    # Les plis restent équilibrés et tous utilisés.
    tailles = np.bincount(plis, minlength=5)
    assert tailles.min() > 0 and tailles.max() - tailles.min() <= max(Counter(groupes).values())


def test_groupes_transitifs():
    g = C.groupes_questions(["a", "b", "c", "d"], [("a", "b"), ("b", "c")])
    assert g[0] == g[1] == g[2] != g[3]


# ---------------------------------------------------------------- métriques multi-étiquettes


def test_metriques_multilabel_jouet():
    Y = np.array([[1, 0, 0], [0, 1, 1], [0, 0, 1]], bool)
    Ycle = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 0]], bool)
    S = np.array([[0.9, 0.2, 0.1], [0.1, 0.3, 0.8], [0.2, 0.1, 0.7]])
    P = K.predire(S, 0.5)
    assert P.tolist() == [[True, False, False], [False, False, True], [False, False, True]]
    # vp = 3, |P| = 3, |Y| = 4 -> 6/7
    assert K.micro_f1(Y, P) == pytest.approx(6 / 7)
    # F1 par étiquette : 1, 0, 1
    assert K.macro_f1(Y, P) == pytest.approx(2 / 3)
    assert K.macro_f1(Y, P, np.array([0, 2])) == pytest.approx(1.0)
    # P@1 clé : q1 top=0 clé ; q2 top=2 non clé ; q3 sans clé ignorée -> 1/2
    assert K.precision_a_1(Ycle, S) == pytest.approx(0.5)
    assert K.rappel_a_3(Y, S) == pytest.approx(1.0)


def test_predire_donne_toujours_au_moins_une_etiquette():
    S = np.array([[0.01, 0.02], [0.0, 0.0]])
    assert K.predire(S, 0.9).sum(1).tolist() == [1, 1]


def test_lr_multilabel_apprend_un_probleme_separable():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, 5))
    Y = np.stack([X[:, 0] > 0, X[:, 1] + X[:, 2] > 0.5], 1)
    P = K.lr_multilabel(X[:150], Y[:150], X[150:], C_reg=10.0)
    assert P.shape == (50, 2) and ((P >= 0) & (P <= 1)).all()
    assert np.mean((P > 0.5) == Y[150:]) > 0.9


def test_knn_vote_reste_dans_la_famille():
    Xtr = np.array([[1, 0], [1, 0], [0, 1]], float)
    Ytr = np.array([[1, 0], [1, 0], [0, 1]], bool)
    fam_tr = np.array(["maths", "pc", "maths"])
    S = K.knn_scores(Xtr, Ytr, np.array([[1.0, 0.0]]), 2, fam_tr, np.array(["maths"]))
    assert S[0].tolist() == pytest.approx([1.0, 0.0])  # le voisin « pc » identique est exclu


def test_traits_latex():
    v = dict(zip(K.TRAITS_LATEX, K.traits_latex(r"$\int_0^1 \frac{\ln x}{x} dx$ en 3 m/s")))
    assert v["integrale"] > 0 and v["fraction"] > 0 and v["ln_log"] > 0 and v["u_vitesse"] > 0
    assert v["somme"] == 0 and v["vecteur"] == 0


# ---------------------------------------------------------------- métriques de regroupement


def test_metriques_paires_et_ponderation():
    lab = {"a": 0, "b": 0, "c": 1, "d": 2}
    gold = [{"a": "a", "b": "b", "meme": True, "poids": 1.0},   # VP
            {"a": "a", "b": "c", "meme": True, "poids": 10.0},  # FN (poids fort)
            {"a": "c", "b": "d", "meme": False, "poids": 1.0},  # VN
            {"a": "a", "b": "x", "meme": True, "poids": 1.0}]   # x absent = singleton -> FN
    m = T.metriques_paires(lab, gold)
    assert m["precision"] == pytest.approx(1.0)
    assert m["rappel"] == pytest.approx(1 / 3)
    assert m["rappel_pond"] == pytest.approx(1 / 12)


def test_bruit_hdbscan_devient_singletons():
    lab = T.bruit_en_singletons(np.array([0, -1, 0, -1, 1]))
    assert lab[1] != lab[3] and lab[0] == lab[2] and len(set(lab)) == 4


def test_lire_gold_vote_majoritaire(tmp_path):
    meta = {"p1": {"a": "u1", "b": "u2", "poids": 3.0, "strate": "haute"}}
    chemin = tmp_path / "gold.json"
    chemin.write_text('[{"id": "p1", "a": {"cle": "u1"}, "b": {"cle": "u2"}, "etiquette": ["meme", "meme", "differente"]},'
                      ' {"id": "p2", "a": {"cle": "u3"}, "b": {"cle": "u4"}, "etiquette": ["meme", "differente"]}]',
                      encoding="utf-8")
    gold, info = T.lire_gold(chemin, meta)
    assert len(gold) == 1 and gold[0]["meme"] and gold[0]["poids"] == 3.0  # égalité écartée
    assert info["accord_brut"] == pytest.approx(0.5)
