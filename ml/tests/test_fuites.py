"""Tests du détecteur de fuites : découpage sans question partagée (ni doublon, ni exercice commun)
entre entraînement et DEV/TEST, référence à règles sur exemples jouets, métriques et bootstrap
sur données jouets, un pas d'entraînement d'un cross-encodeur minuscule (aléatoire, CPU, sans
téléchargement).

Lancer depuis la racine : .venv-ml\\Scripts\\python.exe -m pytest ml/tests/test_fuites.py -q
"""

from __future__ import annotations

import numpy as np
import pytest

from ml.fuites import donnees as D
from ml.fuites import metriques as M
from ml.fuites import regle as R


def ex(retour, options=("$x=4$", "$x=7$", "$x=2$"), bonne=0, option=1, fuite=False, cle="q"):
    return D.Exemple(cle, option, "or", "Résoudre $2x+3=11$", "", list(options), bonne, retour, fuite)


# ---------------------------------------------------------------- découpage


def test_groupes_reunissent_doublons_et_exercices():
    cles = ["a", "b", "c", "d", "e"]
    g = D.groupes(cles, [("a", "b")], {"a": None, "b": None, "c": "ex1", "d": "ex1", "e": None})
    assert g["a"] == g["b"] and g["c"] == g["d"]
    assert len({g["a"], g["c"], g["e"]}) == 3


def test_decouper_retire_tout_groupe_touchant_dev_ou_test():
    groupe = {"a": 0, "b": 0, "c": 1, "d": 2, "e": 3, "f": 4, "g": 5}
    argent = [ex("r", cle=c) for c in "abcdefg" for _ in range(2)]
    dev = [ex("r", cle="a")]          # b est un doublon de a : il doit partir aussi
    test = [ex("r", cle="c")]
    dec = D.decouper(argent, dev, test, groupe, part_val=0.3)
    vus = {x.cle for x in dec.train + dec.val}
    assert not vus & {"a", "b", "c"}
    assert {x.cle for x in dec.train}.isdisjoint({x.cle for x in dec.val})
    assert vus == {"d", "e", "f", "g"} and dec.val


def test_vraies_decoupes_sans_question_partagee():
    dec = D.charger()
    or_ = {x.cle for x in dec.dev + dec.test}
    groupes_or = {dec.groupe[c] for c in or_}
    for x in dec.train + dec.val:
        assert x.cle not in or_
        assert dec.groupe[x.cle] not in groupes_or
    assert {dec.groupe[x.cle] for x in dec.train}.isdisjoint({dec.groupe[x.cle] for x in dec.val})
    assert {x.cle for x in dec.dev}.isdisjoint({x.cle for x in dec.test})
    assert len(dec.dev) == 144 and len(dec.test) == 144
    assert all(x.source in ("v1", "v2") for x in dec.train + dec.val)


# ---------------------------------------------------------------- règle


def test_regle_detecte_la_valeur_de_la_bonne_option():
    assert R.contient_bonne(ex("Tu as ajouté 3 : $2x=8$, donc $x = 4$."), min_long=1)


def test_regle_ignore_la_valeur_fausse_et_les_chiffres_colles():
    assert not R.contient_bonne(ex("Tu as trouvé $x=7$ : tu as ajouté 3 au lieu de le retrancher."), min_long=1)
    # « 4 » de la bonne option ne doit pas correspondre dans « 14 » ni dans « x=41 »
    assert not R.contient_bonne(ex("Isole $2x$ : tu obtiens 14 si tu te trompes, ou $x=41$."), min_long=1)


def test_regle_normalise_le_latex():
    x = ex(r"On trouve $\dfrac{1}{2}$ à la fin.", options=(r"$\frac12$", r"$\frac{1}{2}$", "$2$"), bonne=1, option=2)
    assert R.normaliser(r"$\dfrac{1}{2}\,\mathrm{m}$") == r"\frac{1}{2}m"
    assert R.contient_bonne(x, min_long=1)


def test_regle_ne_compte_pas_la_bonne_option_dans_la_recopie_de_la_choisie():
    x = ex(r"Ta réponse $f'(0)+1$ ajoute une constante.", options=("$f'(0)$", "$f'(0)+1$"), bonne=0, option=1)
    assert not R.contient_bonne(x, min_long=1)


def test_regle_longueur_minimale():
    x = ex("Il reste $0$ à la fin.", options=("$0$", "$1$"), bonne=0, option=1)
    assert R.contient_bonne(x, min_long=1) and not R.contient_bonne(x, min_long=2)


# ---------------------------------------------------------------- métriques


def test_metriques_jouet():
    y = [True, True, True, False, False, False]
    p = [True, True, False, True, False, False]
    m = M.metriques(y, p)
    assert (m["vp"], m["fp"], m["fn"], m["vn"]) == (2, 1, 1, 2)
    assert m["precision"] == pytest.approx(2 / 3) and m["rappel"] == pytest.approx(2 / 3)
    assert m["f1"] == pytest.approx(2 / 3)
    assert m["kappa"] == pytest.approx(1 / 3)  # accord 4/6, hasard 1/2


def test_kappa_parfait_et_hasard():
    y = [True, False] * 5
    assert M.kappa(y, y) == pytest.approx(1.0)
    assert M.kappa(y, [True] * 10) == pytest.approx(0.0)


def test_bootstrap_tire_les_questions_entieres():
    questions = ["a", "a", "b", "b", "b", "c"]
    for idx in M.tirages_questions(questions, n=50):
        tires = [questions[i] for i in idx]
        for q in set(tires):  # une question tirée l'est avec tous ses retours
            assert tires.count(q) % questions.count(q) == 0


def test_intervalle_contient_la_valeur():
    rng = np.random.default_rng(0)
    y = rng.random(200) < 0.4
    p = np.where(rng.random(200) < 0.8, y, ~y)
    q = [f"q{i // 3}" for i in range(200)]
    r = M.intervalles(y, p, M.tirages_questions(q, n=200))
    for k in ("precision", "rappel", "f1", "kappa"):
        assert r[k]["bas"] <= r[k]["valeur"] <= r[k]["haut"]


def test_seuil_compromis_et_ap():
    y = [False, False, True, True]
    s = [0.1, 0.4, 0.35, 0.8]
    assert M.seuil_f1(y, s) == pytest.approx(0.35)
    c = M.compromis(y, s, cible=0.8)
    assert c["rappel_max_a_precision_cible"]["rappel"] == pytest.approx(0.5)
    assert c["precision_max_a_rappel_cible"]["precision"] == pytest.approx(2 / 3)
    assert M.auc_pr(y, s) == pytest.approx((1 + 2 / 3) / 2)


# ---------------------------------------------------------------- un pas d'entraînement


def test_cross_encodeur_minuscule_un_pas():
    torch = pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    tokenizers = pytest.importorskip("tokenizers")
    from ml.fuites import croise as X

    vocab = {"[PAD]": 0, "[UNK]": 1, "[CLS]": 2, "[SEP]": 3}
    tk = tokenizers.Tokenizer(tokenizers.models.WordLevel(vocab, unk_token="[UNK]"))
    tk.pre_tokenizer = tokenizers.pre_tokenizers.Whitespace()
    tk.post_processor = tokenizers.processors.TemplateProcessing(
        single="[CLS] $A [SEP]", pair="[CLS] $A [SEP] $B [SEP]", special_tokens=[("[CLS]", 2), ("[SEP]", 3)])
    tok = transformers.PreTrainedTokenizerFast(tokenizer_object=tk, pad_token="[PAD]", unk_token="[UNK]",
                                               cls_token="[CLS]", sep_token="[SEP]")
    config = transformers.BertConfig(vocab_size=len(vocab), hidden_size=16, num_hidden_layers=1, num_attention_heads=2,
                                     intermediate_size=32, max_position_embeddings=64, num_labels=1)
    torch.manual_seed(0)
    modele = transformers.BertForSequenceClassification(config)
    train = [ex("Tu as ajouté 3.", fuite=False), ex("Donc x = 4.", fuite=True)]
    avant = {n: p.detach().clone() for n, p in modele.named_parameters()}
    info = X.entrainer(modele, tok, train, None, "cpu", epoques=1, lot=2, accumulation=1, max_len=32, pas_max=1,
                       journal=lambda *_: None)
    assert info["pas"] == 1 and np.isfinite(info["perte"])
    apres = dict(modele.named_parameters())
    assert torch.equal(avant["bert.embeddings.word_embeddings.weight"], apres["bert.embeddings.word_embeddings.weight"])
    assert not torch.equal(avant["classifier.weight"], apres["classifier.weight"])
    p = X.probas(modele, tok, train, "cpu", max_len=32)
    assert p.shape == (2,) and np.all((p >= 0) & (p <= 1))
