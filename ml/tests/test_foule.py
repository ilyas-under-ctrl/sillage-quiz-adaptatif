"""Tests de la foule synthétique : extraction, correction, reprise du journal.

    .venv-ml\\Scripts\\python.exe -m pytest ml/tests/test_foule.py -q
"""

import json

import pytest

from ml.foule import journal
from ml.foule.reponses import (
    corriger,
    correct_numerique,
    extraire_lettre,
    extraire_nombre,
    nombre_latex,
)


# ---------------------------------------------------------------- lettres
@pytest.mark.parametrize(
    "texte, attendu",
    [
        ("On élimine A et B.\nRéponse finale : C", "C"),
        ("Réponse finale : (B)", "B"),
        ("réponse finale: **D**", "D"),
        ("先排除A。\n答案：B", "B"),
        ("Donc $\\boxed{A}$.", "A"),
        ("Réponse finale : \\boxed{\\text{C}}", "C"),
        # La dernière ligne finale l'emporte sur une première hésitation.
        ("Réponse finale : A\nEn fait non.\nRéponse finale : D", "D"),
    ],
)
def test_extraire_lettre(texte, attendu):
    assert extraire_lettre(texte, 4) == attendu


def test_lettre_hors_options_ou_absente():
    assert extraire_lettre("Réponse finale : E", 4) is None
    assert extraire_lettre("Je pense que c'est la bonne.", 4) is None
    # Un mot qui commence par une lettre d'option n'est pas une réponse.
    assert extraire_lettre("Réponse finale : Aucune idée", 4) is None


# ---------------------------------------------------------------- nombres
@pytest.mark.parametrize(
    "fragment, attendu",
    [
        ("$$24$$", 24.0),
        ("\\boxed{-3,5}", -3.5),
        ("\\frac{3}{4}", 0.75),
        ("\\dfrac{-1}{2}", -0.5),
        ("-\\frac{1}{2}", -0.5),
        ("2\\frac{1}{3}", 2 + 1 / 3),
        ("7/8", 0.875),
        ("1{,}5 \\times 10^{-3}\\,\\text{m}", 1.5e-3),
        ("12,5 %", 0.125),
        ("12 000", 12000.0),
        ("pas de nombre", None),
    ],
)
def test_nombre_latex(fragment, attendu):
    valeur = nombre_latex(fragment.replace("{,}", ","))
    assert valeur == pytest.approx(attendu) if attendu is not None else valeur is None


def test_extraire_nombre_boxed_imbrique_et_ligne_finale():
    assert extraire_nombre("donc $\\boxed{\\frac{5}{2}}$") == pytest.approx(2.5)
    assert extraire_nombre("x = 3 puis 4\n答案：$$36$$") == 36.0
    assert extraire_nombre("aucune conclusion") is None


# -------------------------------------------------------------- correction
def test_tolerance_relative_comme_le_backend():
    assert correct_numerique(1.009, 1.0, 0.01)
    assert not correct_numerique(1.02, 1.0, 0.01)
    assert correct_numerique(-98.0, -100.0, 0.02)
    # Attendu nul : la tolérance relative ne donne aucune marge.
    assert correct_numerique(0.0, 0.0, 0.01) and not correct_numerique(0.001, 0.0, 0.01)
    # Sans tolérance (XES3G5M) : valeur exacte ; 0,33 ≠ 1/3.
    assert correct_numerique(1 / 3, 1 / 3) and not correct_numerique(0.33, 1 / 3)
    assert not correct_numerique(None, 1.0)


def test_corriger_qcm_et_numerique():
    qcm = {"format": "qcm", "options": ["a", "b", "c", "d"], "bonne_option": 2}
    assert corriger(qcm, "Réponse finale : C") == ("C", True)
    assert corriger(qcm, "Réponse finale : A") == ("A", False)
    assert corriger(qcm, "je ne sais pas") == (None, False)
    num = {"format": "numerique", "valeur": 0.75, "tolerance": None}
    assert corriger(num, "答案：\\frac{3}{4}")[1] is True
    assert corriger(num, "答案：0.7")[1] is False


# ------------------------------------------------------------------ reprise
def _ligne(id_, s, juste=True):
    return {"modele": "m", "banque": "b", "id": id_, "echantillon": s, "juste": juste}


def test_reprise_saute_les_lignes_presentes(tmp_path):
    chemin = tmp_path / "j.jsonl"
    items = [{"banque": "b", "id": "q1"}, {"banque": "b", "id": 7}]
    journal.ajouter(chemin, [_ligne("q1", 0), _ligne("q1", 1), _ligne("7", 0)])
    restants = journal.a_faire(items, "m", 3, journal.deja_faits(chemin))
    assert [(it["id"], s) for it, s in restants] == [("q1", 2), (7, 1), (7, 2)]
    # Un autre modèle n'est pas concerné par les lignes du premier.
    assert len(journal.a_faire(items, "autre", 3, journal.deja_faits(chemin))) == 6


def test_reprise_apres_ligne_tronquee(tmp_path):
    chemin = tmp_path / "j.jsonl"
    journal.ajouter(chemin, [_ligne("q1", 0)])
    with chemin.open("a", encoding="utf-8") as f:  # arrêt brutal en pleine écriture
        f.write(json.dumps(_ligne("q1", 1))[:20])
    assert journal.deja_faits(chemin) == {("m", "b", "q1", 0)}
    journal.ajouter(chemin, [_ligne("q1", 1)])
    # La ligne ajoutée après la coupure reste lisible.
    assert journal.deja_faits(chemin) == {("m", "b", "q1", 0), ("m", "b", "q1", 1)}
