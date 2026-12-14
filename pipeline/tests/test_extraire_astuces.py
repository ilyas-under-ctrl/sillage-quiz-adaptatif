"""Astuces par exercice : seules les questions en accord sont traitées (tous types), la requête
porte la bonne réponse et la correction vérifiée, une réponse hors règles (rôle inconnu, plus
de 3 astuces « cle », nom vide ou nommé d'après le chapitre) est écartée, et le bilan agrège
les noms pour le regroupement."""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extraire_astuces as ea  # noqa: E402
import rediger_solutions as rs  # noqa: E402

QCM = {"id": "t-q1", "concours": "ENSA", "annee": 2015, "matiere": "mathematiques", "chapitre": "M01",
       "type": "qcm", "enonce": "Calculer $\\lim_{x\\to 0}\\frac{\\sqrt{1+x}-1}{x}$.",
       "options": ["$0$", "$\\frac12$", "$1$", "$2$"], "bonne_reponse": 1,
       "solution_verifiee": "On multiplie par l'expression conjuguée. CORRECTION-VERIFIEE"}
COURTE = {"id": "t-q2", "concours": "ENSAM", "annee": 2019, "matiere": "physique", "chapitre": "P05",
          "type": "reponse_courte", "enonce": "Donner la vitesse au sol.", "reponse": "$20$", "unite": "m/s",
          "solution_verifiee": "Conservation de l'énergie mécanique."}
CHAPITRES = {"M01": "Limites et continuité", "P05": "Mécanique (lois de Newton)"}


def astuce(nom="Expression conjuguée", role="cle"):
    return {"nom": nom, "description": "Multiplier par le conjugué pour lever une indétermination.",
            "role": role, "etape": "lever la forme 0/0"}


def reponse(*astuces):
    return {"type_exercice": "Limite en un point, forme indéterminée 0/0",
            "astuces": list(astuces) or [astuce(), astuce("Simplification de fraction", "routine")],
            "prerequis": ["Limites usuelles"], "piege": "Conclure trop vite à 0."}


# ================================================================= sélection
def test_selection_en_accord_tous_types(tmp_path, monkeypatch):
    dossier = tmp_path / "questions"
    dossier.mkdir()
    base = {k: v for k, v in QCM.items() if k != "solution_verifiee"}
    courte = {k: v for k, v in COURTE.items() if k != "solution_verifiee"}
    qs = [dict(base, id="qcm-accord"), dict(courte, id="courte-accord"), dict(base, id="desaccord"),
          dict(base, id="copie"), dict(base, id="dependante", depend_de="qcm-accord"),
          dict(base, id="rejetee", statut="rejete"), dict(base, id="sans-solution")]
    (dossier / "s.json").write_text(json.dumps({"questions": qs}), encoding="utf-8")
    analyse = tmp_path / "analyse.json"
    analyse.write_text(json.dumps({"doublons": [{"a": "qcm-accord", "b": "copie"}]}), encoding="utf-8")
    accord = {"verification": "accord", "solution": "Correction."}
    solutions = {k: accord for k in ("qcm-accord", "courte-accord", "copie", "dependante", "rejetee")}
    solutions["desaccord"] = dict(accord, verification="desaccord")
    solutions["sans-solution"] = dict(accord, solution=" ")
    chemin = tmp_path / "solutions.json"
    chemin.write_text(json.dumps({"solutions": solutions}), encoding="utf-8")
    monkeypatch.setattr(rs, "QUESTIONS", dossier)
    monkeypatch.setattr(rs, "ANALYSE", analyse)
    monkeypatch.setattr(ea, "SOLUTIONS", chemin)
    retenues = ea.charger_questions()
    assert [q["id"] for q in retenues] == ["qcm-accord", "courte-accord"]
    assert all(q["solution_verifiee"] == "Correction." for q in retenues)


# ================================================================= requête
def test_requete_porte_la_bonne_reponse_et_la_correction():
    texte = json.dumps(ea.parametres(QCM), ensure_ascii=False)
    assert "Bonne réponse : B : $\\\\frac12$" in texte and "CORRECTION-VERIFIEE" in texte
    assert "D : $2$" in texte
    courte = json.dumps(ea.parametres(COURTE, "claude-sonnet-5-5"), ensure_ascii=False)
    assert "Bonne réponse : $20$ (m/s)" in courte and "Propositions" not in courte
    assert ea.parametres(QCM)["thinking"] == {"type": "disabled"}
    assert ea.parametres(QCM, "claude-sonnet-5-5")["thinking"] == {"type": "between_tools"}
    assert ea.parametres(QCM)["output_config"] == {"effort": "low"}


def test_cache_par_modele_et_version(monkeypatch):
    haiku = ea.fichier_cache(QCM, "claude-haiku-5-5")
    assert haiku.name.startswith("t-q1-haiku-5-5-v1-") and haiku != ea.fichier_cache(QCM, "claude-sonnet-5-5")
    monkeypatch.setattr(ea, "VERSION", "v2")
    assert ea.fichier_cache(QCM, "claude-haiku-5-5") != haiku


# ================================================================= validation
def test_reponse_valide_normalisee():
    r = reponse(astuce(), astuce("  Simplification   de fraction ", "routine"), astuce("expression conjuguée."))
    resultat, problemes = ea.valider(QCM, r, CHAPITRES)
    assert problemes == []
    assert [a["nom"] for a in resultat["astuces"]] == ["Expression conjuguée", "Simplification de fraction"]  # doublon ôté
    assert resultat["prerequis"] == ["Limites usuelles"] and resultat["piege"] == "Conclure trop vite à 0."


def test_roles_nombre_de_cles_et_noms():
    assert ea.valider(QCM, reponse(astuce(role="astuce")), CHAPITRES)[1] == [
        "astuce 1 (Expression conjuguée) : rôle inconnu « astuce »", "aucune astuce « cle »"]
    quatre = [astuce(f"Technique {n}") for n in "ABCD"]
    assert ea.valider(QCM, reponse(*quatre), CHAPITRES)[1] == ["4 astuces « cle » (au plus 3)"]
    assert ea.valider(QCM, reponse(*quatre[:3]), CHAPITRES)[1] == []
    assert ea.valider(QCM, reponse(astuce(), astuce(" ", "routine")), CHAPITRES)[1] == ["astuce 2 : nom vide"]
    assert "aucune astuce" in ea.valider(QCM, {**reponse(), "astuces": []}, CHAPITRES)[1]
    assert ea.valider(QCM, {**reponse(), "type_exercice": ""}, CHAPITRES)[1] == ["type_exercice vide"]


def test_astuce_nommee_d_apres_le_chapitre_refusee():
    assert ea.valider(QCM, reponse(astuce("Limites et continuité")), CHAPITRES)[1] == [
        "astuce 1 : nommée d'après le chapitre (« Limites et continuité »)"]
    # Le nom du chapitre sans sa parenthèse est refusé aussi ; un autre nom passe.
    assert ea.valider(COURTE, reponse(astuce("mécanique")), CHAPITRES)[1] == [
        "astuce 1 : nommée d'après le chapitre (« mécanique »)"]
    assert ea.valider(COURTE, reponse(astuce("Conservation de l'énergie mécanique")), CHAPITRES)[1] == []


# ================================================================= lecture tolérante
def test_lecture_tolerante():
    texte = ('Analyse : $\\frac{1}{2}$.\n```json\n{"type_exercice": "Limite", "astuces": [{"nom": "Expression '
             'conjuguée", "description": "On a \\frac{1}{2} et \\theta \\neq 0.", "role": "cle", "etape": "e"}], '
             '"prerequis": [], "piege": ""}\n```')
    d = ea.lire_reponse(texte)
    assert d["astuces"][0]["description"] == "On a \\frac{1}{2} et \\theta \\neq 0."
    try:
        ea.lire_reponse('{"type_exercice": "x"}')
    except ValueError:
        return
    raise AssertionError("une réponse sans liste « astuces » doit être refusée")


# ================================================================= bilan
def test_bilan_agrege_les_noms(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ea, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(ea, "SORTIE", tmp_path / "astuces" / "astuces.json")
    monkeypatch.setattr(ea, "NOMS", tmp_path / "astuces" / "noms.csv")
    monkeypatch.setattr(ea, "ROOT", tmp_path)
    monkeypatch.setattr(ea, "chapitres", lambda: CHAPITRES)
    q3 = dict(QCM, id="t-q3")
    invalide = dict(QCM, id="t-q4")
    reponses = {
        "t-q1": reponse(),
        "t-q3": reponse(astuce("expression  conjuguée"), astuce("Simplification de fraction", "routine")),
        "t-q2": reponse(astuce("Conservation de l'énergie mécanique")),
        "t-q4": reponse(astuce(role="inconnu")),
    }
    for q in (QCM, q3, COURTE, invalide):
        chemin = ea.fichier_cache(q, "claude-haiku-5-5")
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps({**reponses[q["id"]], "_jetons_sortie": 400}), encoding="utf-8")
    ea.bilan([QCM, q3, COURTE, invalide], "claude-haiku-5-5")
    ecrit = json.loads(ea.SORTIE.read_text(encoding="utf-8"))
    assert set(ecrit) == {"t-q1", "t-q3", "t-q2"} and "_jetons_sortie" not in json.dumps(ecrit)
    with ea.NOMS.open(encoding="utf-8") as f:
        lignes = list(csv.DictReader(f))
    assert list(lignes[0]) == ["nom", "description", "role", "matiere", "chapitre", "count"]
    # « Expression conjuguée » et « expression  conjuguée » : un seul nom, compté 2 fois, forme la plus citée.
    premiere = lignes[0]
    assert (premiere["nom"], premiere["role"], premiere["matiere"], premiere["chapitre"], premiere["count"]) == (
        "Expression conjuguée", "cle", "mathematiques", "M01", "2")
    assert len(lignes) == 3
    sortie = capsys.readouterr().out
    assert "3 nom(s) distinct(s)" in sortie and "invalide t-q4" in sortie and "30 noms les plus cités" in sortie


def test_estimation_sonnet_plus_chere():
    assert 0 < ea.estimation([QCM, COURTE], "claude-haiku-5-5") < ea.estimation([QCM, COURTE], "claude-sonnet-5-5")
