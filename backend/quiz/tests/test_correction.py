"""Correction des réponses : analyseur numérique restreint, QCM, réponses courtes, barème.

Ces tests protègent deux promesses faites au candidat : sa saisie n'est jamais
exécutée comme du code, et une réponse juste écrite à la française (« 3,2.10^-3 »,
« \\frac{1}{2} ») est comptée juste.
"""

import math

import pytest

from banque.models import Question
from quiz.correction import LONGUEUR_MAX, SaisieInvalide, corriger, evaluer, points_bareme


# ------------------------------------------------------------------ analyseur
@pytest.mark.parametrize("saisie, attendu", [
    ("3,2.10^-3", 3.2e-3),
    ("1/3", 1 / 3),
    ("2*sqrt(2)", 2 * math.sqrt(2)),
    ("\\frac{1}{2}", 0.5),
    ("$\\frac{\\sqrt{2}}{2}$", math.sqrt(2) / 2),
    ("2\\times 10^{3}", 2000.0),
    ("−4", -4.0),                       # signe moins typographique
    ("\\pi/2", math.pi / 2),
    ("2*π", 2 * math.pi),
    ("e^2", math.e ** 2),
    ("ln(e)", 1.0),
    ("1,5", 1.5),
    ("10^100", 1e100),                  # exposant à la limite autorisée
])
def test_saisies_francaises_et_latex_sont_evaluees(saisie, attendu):
    assert evaluer(saisie) == pytest.approx(attendu)


@pytest.mark.parametrize("saisie", [
    "__import__('os')",
    "__import__('os').system('echo pwned')",
    "(1).__class__",
    "().__class__.__bases__[0].__subclasses__()",
    "math.pi",
    "x",
    "a+1",
    "pow(2,3)",
    "open('f')",
    "eval('1')",
    "sqrt(x=4)",                        # mot-clé refusé
    "sqrt(4)(2)",
    "[1,2]",
    "(1,2)[0]",
    "lambda: 1",
    "1j",                               # nombre complexe
    "'texte'",
])
def test_code_et_noms_non_autorises_sont_refuses(saisie):
    assert len(saisie) <= LONGUEUR_MAX  # refusé pour son contenu, pas pour sa longueur
    with pytest.raises(SaisieInvalide):
        evaluer(saisie)


def test_la_saisie_n_est_jamais_executee(monkeypatch, tmp_path):
    """Une saisie qui créerait un fichier si elle était évaluée ne laisse aucune trace."""
    monkeypatch.chdir(tmp_path)
    saisie = "__import__('pathlib').Path('pirate').touch()"
    with pytest.raises(SaisieInvalide):
        evaluer(saisie)
    assert not (tmp_path / "pirate").exists()


@pytest.mark.parametrize("saisie", ["9^9^9", "2^1000", "10^(-101)", "(10^100)^100", "exp(exp(exp(10)))",
                                    "1e999", "1e308*10"])
def test_exposants_et_valeurs_demesurees_sont_refuses_sans_bloquer(saisie):
    with pytest.raises(SaisieInvalide):
        evaluer(saisie)


@pytest.mark.parametrize("saisie", ["1/0", "sqrt(-1)", "ln(0)", "", "   "])
def test_calculs_impossibles_sont_une_saisie_invalide(saisie):
    with pytest.raises(SaisieInvalide):
        evaluer(saisie)


def test_saisie_trop_longue_refusee_a_81_caracteres_acceptee_a_80():
    controle = "1+" * 39 + "11"      # 80 caractères, arithmétique valide
    assert len(controle) == LONGUEUR_MAX
    assert evaluer(controle) == pytest.approx(39 + 11)
    with pytest.raises(SaisieInvalide):
        evaluer(controle + "1")


@pytest.mark.parametrize("saisie", ["True", "False+2"])
def test_booleens_python_refuses(saisie):
    with pytest.raises(SaisieInvalide):
        evaluer(saisie)


def test_puissance_fractionnaire_d_un_negatif_est_une_saisie_invalide():
    with pytest.raises(SaisieInvalide):
        evaluer("(-8)^(1/3)")


# ------------------------------------------------------------------ correction
def qcm(bonne=2) -> Question:
    return Question(type=Question.Type.QCM, options=["a", "b", "c", "d"], bonne_reponse=bonne)


def courte(reponse="", numerique=None, tolerance=0.01) -> Question:
    return Question(type=Question.Type.REPONSE_COURTE, options=[], reponse=reponse,
                    reponse_numerique=numerique, tolerance=tolerance)


def test_qcm_bonne_et_mauvaise_option():
    assert corriger(qcm(2), "2").correcte is True
    assert corriger(qcm(2), " 2 ").correcte is True
    assert corriger(qcm(2), "0").correcte is False


@pytest.mark.parametrize("saisie", ["4", "-1", "b", "1.0"])
def test_qcm_option_inexistante_ou_illisible_refusee(saisie):
    with pytest.raises(SaisieInvalide):
        corriger(qcm(), saisie)


@pytest.mark.parametrize("saisie", [None, "", "   "])
def test_je_ne_sais_pas_vaut_zero(saisie):
    for question in (qcm(), courte(numerique=1.0), courte(reponse="]0,1[")):
        r = corriger(question, saisie)
        assert r.correcte is None and r.auto_evaluation is False
        assert points_bareme(r.correcte) == 0


def test_reponse_numerique_dans_la_tolerance_relative():
    q = courte(reponse="3,2.10^{-3}", numerique=3.2e-3, tolerance=0.01)
    assert corriger(q, "3,2.10^-3").correcte is True
    assert corriger(q, "0.00322").correcte is True       # +0,6 %
    assert corriger(q, "0.0033").correcte is False       # +3 %
    assert corriger(q, "3.2").correcte is False


def test_reponse_numerique_nulle_comparee_en_absolu():
    q = courte(reponse="0", numerique=0.0)
    assert corriger(q, "0").correcte is True
    assert corriger(q, "1-1").correcte is True
    assert corriger(q, "0.001").correcte is False


def test_reponse_numerique_illisible_refusee_et_non_comptee():
    with pytest.raises(SaisieInvalide):
        corriger(courte(numerique=1.0), "__import__('os')")


def test_reponse_symbolique_identique_juste_sinon_auto_evaluation():
    q = courte(reponse="]0, +\\infty[")
    assert corriger(q, "]0,+\\infty[").correcte is True
    attente = corriger(q, "x>0")
    assert attente.correcte is None and attente.auto_evaluation is True
    assert corriger(q, "x>0", auto_evaluation=True).correcte is True
    assert corriger(q, "x>0", auto_evaluation=False).correcte is False


def test_bareme_officiel():
    assert points_bareme(True) == 2
    assert points_bareme(False) == -1
    assert points_bareme(None) == 0
