"""Tests du classifieur de chapitre : plis groupés (les doublons ne sont jamais séparés), métriques
sur données jouets, application d'un fichier de corrections, un pas d'entraînement d'un modèle
minuscule. Aucun modèle n'est téléchargé, rien ne tourne sur GPU.

    .venv-ml\\Scripts\\python.exe -m pytest ml/tests/test_chapitres.py -q
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from ml.chapitres import donnees as D
from ml.chapitres import metriques as M
from ml.chapitres import modeles as K
from ml.chapitres import reentrainer as R

# ---------------------------------------------------------------- plis groupés


def _question(cle, chapitre, matiere="physique", groupe=None, enonce="x"):
    return {"id": cle, "chapitre": chapitre, "matiere": matiere, "groupe": groupe, "enonce": enonce,
            "options": [], "contexte": None}


def test_doublons_et_exercices_jamais_separes_jouet():
    qs = [_question(f"s{i // 20}-q{i:02d}", f"P0{1 + i % 3}", groupe=("ex1" if i % 7 == 0 else None))
          for i in range(120)]
    paires = [("s0-q01", "s3-q61"), ("s1-q22", "s5-q101"), ("s0-q02", "s2-q44"), ("s2-q44", "s4-q83")]
    g = D.groupes(qs, paires)
    y = np.array([int(q["chapitre"][2]) for q in qs])
    p = D.plis(y, g)
    pos = {q["id"]: i for i, q in enumerate(qs)}
    for a, b in paires:
        assert p[pos[a]] == p[pos[b]]
    # chaîne de doublons : transitivité (s0-q02 ~ s2-q44 ~ s4-q83)
    assert p[pos["s0-q02"]] == p[pos["s4-q83"]]
    # même `groupe` dans un même sujet : même pli ; même nom de groupe dans deux sujets : indépendants
    for s in range(6):
        membres = [i for i, q in enumerate(qs) if q["groupe"] and q["id"].startswith(f"s{s}-")]
        assert len({p[i] for i in membres}) <= 1
    assert sorted(set(p)) == [0, 1, 2, 3, 4]


def test_doublons_jamais_separes_donnees_reelles():
    jeu = D.Jeu()
    pos = {c: i for i, c in enumerate(jeu.cles)}
    paires = D.doublons()
    assert paires, "analyse.json devrait contenir des doublons"
    for a, b in paires:
        assert jeu.plis[pos[a]] == jeu.plis[pos[b]], (a, b)
    for g in np.unique(jeu.groupes):
        assert len(set(jeu.plis[jeu.groupes == g])) == 1


def test_validation_interne_dans_l_entrainement():
    jeu = D.Jeu()
    tr = np.flatnonzero(jeu.plis != 0)
    itr, iva = D.separation_interne(tr, jeu.y, jeu.groupes)
    assert set(itr) | set(iva) == set(tr) and not set(itr) & set(iva)
    assert not set(jeu.groupes[itr]) & set(jeu.groupes[iva])


# ---------------------------------------------------------------- métriques


def test_metriques_jouet():
    y = np.array([0, 1, 2, 2])
    P = np.array([[.7, .2, .1], [.6, .3, .1], [.1, .2, .7], [.2, .5, .3]])
    assert M.exactitude(y, P) == 0.5
    assert M.top_k(y, P, 2) == 1.0
    pred = P.argmax(1)  # [0, 0, 2, 1]
    # F1 : classe 0 = 2/3, classe 1 = 0, classe 2 = 2/3
    assert M.macro_f1(y, pred) == pytest.approx((2 / 3 + 0 + 2 / 3) / 3)
    assert M.confusions(y, pred, ["a", "b", "c"], 5)[0]["erreurs"] == 1


def test_masque_matiere_renormalise():
    P = np.array([[.5, .3, .2]])
    Q = M.masquer(P, np.array([[False, True, True]]))
    assert Q[0, 0] == 0 and Q.sum() == pytest.approx(1) and Q[0, 1] == pytest.approx(.6)


def test_ece_nulle_si_calibre_et_haute_sinon():
    y = np.array([0] * 8 + [1] * 2)
    P = np.tile([0.8, 0.2], (10, 1))  # confiance 0,8, exactitude 0,8
    assert M.ece(y, P)[0] == pytest.approx(0.0)
    P2 = np.tile([0.99, 0.01], (10, 1))
    assert M.ece(y, P2)[0] == pytest.approx(0.19)


def test_mcnemar():
    a = np.array([True] * 10 + [False] * 2)
    b = np.array([False] * 10 + [True] * 2)
    r = M.mcnemar(a, b)
    assert (r["a_seul_juste"], r["b_seul_juste"]) == (10, 2) and r["p_valeur"] < 0.05


def test_voisins_restent_dans_la_matiere():
    X = np.array([[1, 0], [0.99, 0.1], [0, 1.0]], np.float32)
    E = K.entrees(["a", "b", "c"], ["physique", "chimie", "chimie"], e5=X)
    m = K.Voisins(k=1).fit(E[np.array([1, 2])], np.array([30, 31]))
    P = m.predict_proba(K.entrees(["q"], ["chimie"], e5=np.array([[1, 0]], np.float32)))
    assert P.argmax() == 30


# ---------------------------------------------------------------- corrections


def _ecrire(chemin, lignes):
    chemin.write_text("\n".join(json.dumps(l) for l in lignes) + "\n", encoding="utf-8")


def test_fichier_de_corrections_change_les_etiquettes(tmp_path):
    codes = D.chapitres_referentiel()
    f = tmp_path / "corrections.jsonl"
    _ecrire(f, [
        {"cle": "q1", "champ": "chapitre", "avant": "P09", "apres": "P12", "date": "2026-12-01T10:00:00", "validateur": "a"},
        {"cle": "q1", "champ": "chapitre", "avant": "P12", "apres": "P11", "date": "2026-12-02T10:00:00", "validateur": "b"},
        {"cle": "q2", "champ": "difficulte", "avant": 1, "apres": 3, "date": "2026-12-01", "validateur": "a"},
        {"cle": "q3", "champ": "chapitre", "avant": "M01", "apres": "X99", "date": "2026-12-01", "validateur": "a"},
        {"cle": "q4", "champ": "chapitre", "avant": "C05", "apres": "C01", "date": "2026-12-01", "validateur": "a"},
    ])
    corrections, alertes = R.lire_corrections(f, codes)
    assert set(corrections) == {"q1", "q4"}
    assert any("X99" in a for a in alertes)
    nouvelles, _ = R.appliquer({"q1": "P09", "q2": "M02", "q3": "M01", "q4": "C05"}, corrections)
    assert nouvelles == {"q1": "P11", "q2": "M02", "q3": "M01", "q4": "C01"}  # la plus récente gagne
    # appliquées à un vrai jeu : l'étiquette change, C01 (aucune question) est représentable
    qs = [_question("q1", "P09"), _question("q4", "C05", "chimie")]
    jeu = D.Jeu(qs, nouvelles)
    assert [jeu.codes[i] for i in jeu.y] == ["P11", "C01"]


def test_reentrainer_sans_fichier_ne_plante_pas(tmp_path, capsys):
    r = R.reentrainer(tmp_path / "absent.jsonl", nom="majoritaire", hyper={}, ecrire=False)
    assert "n'existe pas" in capsys.readouterr().out
    assert r["corrections_lues"] == 0 and r["etiquettes_modifiees"] == 0 and r["avant"] == r["apres"]


def test_reentrainer_avec_corrections_avant_apres(tmp_path):
    """Les corrections changent les étiquettes d'entraînement et de test ; avant et après sont notés
    sur les mêmes questions de test, avec les étiquettes corrigées."""
    jeu = D.Jeu()
    test = {c for c, t in zip(jeu.cles, R.separation_fixe(jeu)) if t}
    cles = [c for c in jeu.cles if c not in test][:3] + [c for c in jeu.cles if c in test][:1]
    f = tmp_path / "corrections.jsonl"
    _ecrire(f, [{"cle": c, "champ": "chapitre", "avant": None, "apres": "C01", "date": "2026-12-14",
                 "validateur": "test"} for c in cles])
    r = R.reentrainer(f, nom="majoritaire", hyper={}, ecrire=False)
    assert r["corrections_lues"] == 4 and r["etiquettes_modifiees"] == 4


# ---------------------------------------------------------------- entraînement


def test_regression_tfidf_s_entraine():
    textes = ["condensateur capacité charge RC"] * 5 + ["intégrale primitive calcul"] * 5
    y = np.array([20] * 5 + [6] * 5)  # P05 (index 20) et M07 (index 6)
    E = K.entrees(textes, ["physique"] * 5 + ["mathematiques"] * 5)
    m = K.Regression(blocs=("tfidf", "latex"), C=10.0).fit(E, y)
    P = m.predict_proba(E)
    assert P.shape == (10, K.N_CLASSES) and (P.argmax(1) == y).all()


def test_encodeur_minuscule_un_pas(tmp_path):
    """Un XLM-R minuscule (configuration aléatoire, en mémoire) passe dans la vraie boucle
    d'affinage : une époque, CPU, et renvoie des probabilités (n, 37)."""
    torch = pytest.importorskip("torch")
    from tokenizers import Tokenizer, models, pre_tokenizers
    from transformers import PreTrainedTokenizerFast, XLMRobertaConfig, XLMRobertaModel

    from ml.chapitres import modal_affinage as A

    mots = ["<s>", "<pad>", "</s>", "<unk>", "passage:", "condensateur", "intégrale", "charge", "limite", "onde"]
    tk = Tokenizer(models.WordLevel({m: i for i, m in enumerate(mots)}, unk_token="<unk>"))
    tk.pre_tokenizer = pre_tokenizers.Whitespace()
    tok = PreTrainedTokenizerFast(tokenizer_object=tk, bos_token="<s>", eos_token="</s>", pad_token="<pad>",
                                  unk_token="<unk>")
    tok.save_pretrained(tmp_path)
    cfg = XLMRobertaConfig(vocab_size=len(mots), hidden_size=16, num_hidden_layers=1, num_attention_heads=2,
                           intermediate_size=32, max_position_embeddings=64, pad_token_id=1)
    torch.manual_seed(0)
    XLMRobertaModel(cfg).save_pretrained(tmp_path)
    textes = ["condensateur charge", "intégrale limite", "onde charge", "limite intégrale"]
    y = np.array([20, 6, 16, 6])
    res = A._entrainer(textes, y, textes[:2], y[:2], np.ones((2, 37), bool), textes, 37, epoques=1, patience=1,
                       lot=2, max_len=16, modele=str(tmp_path), appareil="cpu")
    assert res["probas_te"].shape == (4, 37)
    assert np.allclose(res["probas_te"].sum(1), 1, atol=1e-5)
    assert res["histoire"][0]["perte"] > 0
