"""Corrections à l'aveugle : la réponse stockée n'entre jamais dans la requête, et la
comparaison classe correctement accord / désaccord / incertain."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import rediger_solutions as rs  # noqa: E402

QCM = {"id": "t-q1", "concours": "ENSA", "annee": 2023, "matiere": "mathematiques", "type": "qcm",
       "enonce": "Calculer $1+1$.", "options": ["$1$", "$2$", "$3$", "$4$"], "bonne_reponse": 1,
       "explication": "SECRET-EXPLICATION", "reponse_corrige": "SECRET-CORRIGE"}
COURTE = {"id": "t-q2", "concours": "ENSAM", "annee": 2019, "matiere": "physique", "type": "reponse_courte",
          "enonce": "Donner $g$.", "reponse": "$\\frac{1}{2}$", "reponse_numerique": 0.5, "tolerance": 0.02,
          "unite": "m"}


def test_la_requete_ne_contient_pas_la_reponse():
    texte = json.dumps(rs.parametres(QCM), ensure_ascii=False)
    assert "SECRET" not in texte
    assert "bonne_reponse" not in texte
    texte = json.dumps(rs.parametres(COURTE), ensure_ascii=False)
    assert "frac{1}{2}" not in texte and "0.5" not in texte
    assert "Unité attendue : m" in texte  # l'unité aide sans donner la réponse


def test_qcm_accord_desaccord_incertain():
    assert rs.comparer(QCM, {"option": 1, "confiance": 0.9})[0] == "accord"
    verif, raison, _ = rs.comparer(QCM, {"option": 2, "confiance": 0.9})
    assert verif == "desaccord" and "C au lieu de B" in raison
    assert rs.comparer(QCM, {"option": 1, "confiance": 0.3})[0] == "incertain"
    assert rs.comparer(QCM, {"option": None, "confiance": 0.9})[0] == "incertain"
    assert rs.comparer(QCM, {"option": 7, "confiance": 0.9})[0] == "incertain"


def test_reponse_courte_par_calcul_formel_et_numerique():
    assert rs.comparer(COURTE, {"reponse": "0.5", "confiance": 0.9})[0] == "accord"
    assert rs.comparer(COURTE, {"reponse": "\\dfrac{2}{4}", "confiance": 0.9})[0] == "accord"
    assert rs.comparer(COURTE, {"reponse": "\\frac{1}{3}", "confiance": 0.9})[0] == "desaccord"
    # Réponse textuelle non analysable : repli sur la valeur numérique.
    assert rs.comparer(COURTE, {"reponse": "environ la moitié", "valeur_numerique": 0.505,
                                "confiance": 0.9})[0] == "accord"
    assert rs.comparer(COURTE, {"reponse": "environ", "valeur_numerique": 0.7, "confiance": 0.9})[0] == "desaccord"
    assert rs.comparer(COURTE, {"reponse": "texte libre", "confiance": 0.9})[0] == "incertain"


def test_selection_exclut_copies_et_dependantes(tmp_path, monkeypatch):
    dossier = tmp_path / "questions"
    dossier.mkdir()
    qs = [dict(QCM, id="a"), dict(QCM, id="b"), dict(QCM, id="c", depend_de="a")]
    (dossier / "s.json").write_text(json.dumps({"questions": qs}), encoding="utf-8")
    analyse = tmp_path / "analyse.json"
    analyse.write_text(json.dumps({"doublons": [{"a": "a", "b": "b", "similarite": 1.0}]}), encoding="utf-8")
    monkeypatch.setattr(rs, "QUESTIONS", dossier)
    monkeypatch.setattr(rs, "ANALYSE", analyse)
    assert [q["id"] for q in rs.charger_questions()] == ["a"]


def test_verdict_du_juge_pour_les_reponses_non_comparables(tmp_path, monkeypatch):
    monkeypatch.setattr(rs, "CACHE_JUGE", tmp_path)
    q = dict(COURTE, reponse="$]-\\infty,-1[$", reponse_numerique=None)
    r = {"reponse": "f(I)=\\left]-\\infty,-1\\right[", "confiance": 0.9}
    assert rs.comparer(q, r)[0] == "incertain"          # sans juge : non comparable
    rs.fichier_juge(q, r["reponse"]).write_text('{"verdict": "equivalentes"}', encoding="utf-8")
    verif, raison, _ = rs.comparer(q, r)
    assert verif == "accord" and "jugée équivalente" in raison
    rs.fichier_juge(q, r["reponse"]).write_text('{"verdict": "differentes"}', encoding="utf-8")
    verif, raison, _ = rs.comparer(q, r)
    assert verif == "incertain" and "à relire" in raison   # signal faible : pas de désaccord


def test_lecture_tolerante_des_antislashs_latex_non_doubles():
    # Texte libre avant le bloc JSON, antislashs LaTeX non doublés (\f, \s, \t, \n devant neq).
    texte = ("Correction : $\\frac12$.\n```json\n"
             '{"solution": "On a \\frac{1}{2}, \\sqrt{2} et \\theta \\neq 0.\\nFin", '
             '"option": 1, "reponse": "\\frac12", "confiance": 0.9}\n```')
    d = rs.lire_json_souple(texte)
    assert d["solution"] == "On a \\frac{1}{2}, \\sqrt{2} et \\theta \\neq 0.\nFin"
    assert d["reponse"] == "\\frac12" and d["option"] == 1
