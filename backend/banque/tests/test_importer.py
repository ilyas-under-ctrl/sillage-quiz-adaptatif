"""Import de la banque (manage.py importer_questions) depuis un dossier temporaire.

Ce qui est protégé : relancer le pipeline ne duplique rien et n'écrase jamais
le travail d'un validateur humain (questions validées ou rejetées), ni la
difficulté calibrée sur de vraies réponses, ni les formes diagnostiques.
"""

import io
import json

import pytest
from django.conf import settings
from django.core.management import call_command

from banque.models import Chapitre, Matiere, Question

REFERENTIEL = {"matieres": {
    "mathematiques": [{"id": "M01", "nom": "Limites et continuité"}, {"id": "M09", "nom": "Nombres complexes"}],
    "physique": [{"id": "P01", "nom": "Ondes"}],
    "chimie": [{"id": "C01", "nom": "Cinétique", "ajout": True}],
}}


def question(cle, **champs):
    """Une question au format documenté dans data/outils/valider_questions.py."""
    q = {
        "id": cle, "concours": "ENSA", "matiere": "mathematiques", "chapitre": "M01", "annee": 2024,
        "filiere": "SM", "origine": "annale",
        "source": {"fichier": "ensa-2024-maths.pdf", "page": 2, "question_originale": "Q2"},
        "groupe": None, "contexte": None, "depend_de": None, "enonce": f"Énoncé de {cle}",
        "options": ["$0$", "$1$", "$2$", "$+\\infty$"], "bonne_reponse": 1, "explication": "Parce que.",
        "difficulte_estimee": 3, "forme": None, "statut": "a_valider", "annotateur": "pipeline", "notes": "",
    }
    q.update(champs)
    return q


@pytest.fixture
def dossier(db):
    """data/ temporaire : référentiel + deux sujets (dont un sous-dossier), comme data/questions/ensa/…"""
    ref = settings.DATA_DIR / "referentiel"
    ref.mkdir(parents=True)
    (ref / "chapitres.json").write_text(json.dumps(REFERENTIEL), encoding="utf-8")
    racine = settings.DATA_DIR / "questions"
    (racine / "ensa").mkdir(parents=True)
    (racine / "ensam").mkdir(parents=True)
    ecrire(racine / "ensa" / "ensa-2024-maths.json", [
        question("ensa-2024-maths-q01"),
        question("ensa-2024-maths-q02", chapitre="M09", difficulte_estimee=5),
        question("ensa-2024-maths-q03", type="reponse_courte", options=[], bonne_reponse=None,
                 reponse="\\frac{1}{2}", reponse_numerique=0.5, tolerance=0.02,
                 figure={"page": "data/pages/ensa-2024-maths/p02.png", "bbox": [0, 0, 1, 0.5],
                         "fichier": "ensa-2024/q03.png", "description": "Courbe"}),
    ])
    ecrire(racine / "ensam" / "ensam-2023-physique.json", [
        question("ensam-2023-physique-q01", concours="ENSAM", matiere="physique", chapitre="P01", annee=2023,
                 options=["a", "b"], bonne_reponse=0),
    ])
    return racine


def ecrire(chemin, questions):
    chemin.write_text(json.dumps({"sujet": {"fichier": chemin.stem}, "questions": questions}, ensure_ascii=False),
                      encoding="utf-8")


def importer(dossier) -> str:
    sortie = io.StringIO()
    call_command("importer_questions", dossier=str(dossier), stdout=sortie)
    return sortie.getvalue()


def modifier(dossier, cle, **champs):
    """Simule une nouvelle passe du pipeline qui réécrit une question dans son fichier."""
    for f in dossier.rglob("*.json"):
        data = json.loads(f.read_text(encoding="utf-8"))
        for q in data["questions"]:
            if q["id"] == cle:
                q.update(champs)
                f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                return
    raise KeyError(cle)


def test_premier_import_cree_referentiel_et_questions(dossier):
    sortie = importer(dossier)
    assert "4 question(s) créée(s), 0 mise(s) à jour, 0 déjà validée(s)" in sortie
    assert set(Matiere.objects.values_list("code", flat=True)) == {"mathematiques", "physique", "chimie",
                                                                    "physique-chimie"}
    assert Chapitre.objects.get(code="C01").ajout is True
    q1 = Question.objects.get(cle="ensa-2024-maths-q01")
    assert (q1.statut, q1.b, q1.c, q1.source_page) == ("a_valider", 0.0, 0.25, 2)
    assert Question.objects.get(cle="ensa-2024-maths-q02").b == 2.0           # difficulté 5 -> b = 2
    assert Question.objects.get(cle="ensam-2023-physique-q01").c == 0.5     # 1 / nombre d'options
    q3 = Question.objects.get(cle="ensa-2024-maths-q03")
    assert (q3.type, q3.c, q3.reponse_numerique, q3.tolerance) == ("reponse_courte", 0.0, 0.5, 0.02)
    assert q3.figure == "ensa-2024/q03.png" and q3.figure_bbox == [0, 0, 1, 0.5]


def test_reimport_est_idempotent(dossier):
    importer(dossier)
    avant = {q["cle"]: q for q in Question.objects.values()}
    sortie = importer(dossier)
    assert "0 question(s) créée(s), 4 mise(s) à jour" in sortie
    apres = {q["cle"]: q for q in Question.objects.values()}
    assert apres.keys() == avant.keys()
    for cle in avant:
        a, b = dict(avant[cle]), dict(apres[cle])
        a.pop("modifie_le"), b.pop("modifie_le")
        assert a == b


def test_reimport_met_a_jour_une_question_encore_a_valider(dossier):
    importer(dossier)
    modifier(dossier, "ensa-2024-maths-q01", enonce="Énoncé corrigé par le pipeline")
    importer(dossier)
    assert Question.objects.get(cle="ensa-2024-maths-q01").enonce == "Énoncé corrigé par le pipeline"


@pytest.mark.parametrize("statut", ["valide", "rejete"])
def test_reimport_n_ecrase_jamais_une_decision_humaine(dossier, statut):
    importer(dossier)
    Question.objects.filter(cle="ensa-2024-maths-q01").update(
        statut=statut, enonce="Énoncé relu par le validateur", bonne_reponse=2, chapitre_id="M09")
    modifier(dossier, "ensa-2024-maths-q01", enonce="Nouvelle extraction", bonne_reponse=0, statut="a_valider")
    modifier(dossier, "ensa-2024-maths-q02", enonce="Nouvelle extraction q02")      # contrôle : non protégée

    sortie = importer(dossier)

    assert "1 déjà validée(s)" in sortie
    q = Question.objects.get(cle="ensa-2024-maths-q01")
    assert (q.statut, q.enonce, q.bonne_reponse, q.chapitre_id) == (
        statut, "Énoncé relu par le validateur", 2, "M09")
    assert Question.objects.get(cle="ensa-2024-maths-q02").enonce == "Nouvelle extraction q02"


def test_reimport_garde_la_difficulte_calibree_et_la_forme(dossier):
    importer(dossier)
    Question.objects.filter(cle="ensa-2024-maths-q01").update(b=1.37, nb_reponses=12, forme="A")
    Question.objects.filter(cle="ensa-2024-maths-q02").update(b=1.37, nb_reponses=0)
    importer(dossier)
    q1 = Question.objects.get(cle="ensa-2024-maths-q01")
    assert q1.b == 1.37 and q1.forme == "A"                    # calibrée sur 12 réponses, forme décidée en base
    assert Question.objects.get(cle="ensa-2024-maths-q02").b == 2.0   # jamais répondue : reprend l'a priori


def test_suggestions_et_doublons_du_pipeline_sont_repris(dossier):
    (settings.DATA_DIR / "embeddings").mkdir()
    (settings.DATA_DIR / "embeddings" / "analyse.json").write_text(json.dumps({
        "suggestions": {"ensa-2024-maths-q01": {"chapitre": "M09", "confiance": 0.8}},
        "doublons": [{"a": "ensa-2024-maths-q01", "b": "ensa-2024-maths-q02"}],
    }), encoding="utf-8")
    importer(dossier)
    q1 = Question.objects.get(cle="ensa-2024-maths-q01")
    assert (q1.chapitre_suggere_id, q1.confiance_classement) == ("M09", 0.8)
    assert Question.objects.get(cle="ensa-2024-maths-q02").doublon_de == "ensa-2024-maths-q01"
    assert q1.doublon_de == ""


def test_suggestions_du_classifieur_entraine_remplacent_le_vote_des_voisins(dossier):
    (settings.DATA_DIR / "embeddings").mkdir()
    (settings.DATA_DIR / "embeddings" / "analyse.json").write_text(json.dumps({
        "suggestions": {"ensa-2024-maths-q01": {"chapitre": "M09", "confiance": 0.8},
                        "ensa-2024-maths-q02": {"chapitre": "M01", "confiance": 0.4}},
        "doublons": [{"a": "ensa-2024-maths-q01", "b": "ensa-2024-maths-q02"}],
    }), encoding="utf-8")
    (settings.DATA_DIR / "modeles" / "chapitres").mkdir(parents=True)
    (settings.DATA_DIR / "modeles" / "chapitres" / "suggestions.json").write_text(json.dumps({
        "version": "lr_e5-20261214T031009Z", "source": "hors_pli",
        "suggestions": {"ensa-2024-maths-q01": {"chapitre": "M01", "confiance": 0.62}},
    }), encoding="utf-8")
    importer(dossier)
    q1 = Question.objects.get(cle="ensa-2024-maths-q01")
    assert (q1.chapitre_suggere_id, q1.confiance_classement) == ("M01", 0.62)
    q2 = Question.objects.get(cle="ensa-2024-maths-q02")
    assert q2.doublon_de == "ensa-2024-maths-q01"                                  # toujours analyse.json
    assert (q2.chapitre_suggere_id, q2.confiance_classement) == ("M01", 0.4)       # absente de l'export : kNN


# ------------------------------------------------------------------ difficultés de départ (IRT_DIFFICULTES)
def test_difficultes_corrigees_recentrees_resserrees_par_matiere(dossier, monkeypatch):
    """corrigee : dans chaque matière, b de moyenne nulle et d'écart-type 0,5, ordre des notes gardé,
    a ≈ 0,88 ; une question calibrée garde sa b mesurée."""
    import math

    from banque.difficultes_depart import A_INCERTAIN, R

    importer(dossier)
    Question.objects.filter(cle="ensa-2024-maths-q03").update(b=1.37, nb_reponses=12, nb_reponses_calibrees=12)
    monkeypatch.setenv("IRT_DIFFICULTES", "corrigee")
    assert "difficultés de départ (corrigee) : 3 question(s)" in importer(dossier)
    maths = {q.cle: q for q in Question.objects.filter(matiere_id="mathematiques")}
    q1, q2, q3 = (maths[f"ensa-2024-maths-q0{i}"] for i in (1, 2, 3))
    assert q3.b == 1.37 and q3.a == 1.0                         # mesurée : intacte
    # notes 3, 5, 3 -> b 0, 2, 0 ; moyenne 2/3, écart-type sqrt(8/9)
    assert q1.b == pytest.approx(R * (0 - 2 / 3) / math.sqrt(8 / 9), abs=1e-6)
    assert q2.b == pytest.approx(R * (2 - 2 / 3) / math.sqrt(8 / 9), abs=1e-6)
    assert q2.b > q1.b and q1.a == q2.a == pytest.approx(A_INCERTAIN) == pytest.approx(0.879, abs=1e-3)
    physique = Question.objects.get(cle="ensam-2023-physique-q01")
    assert physique.b == 0.0                                    # seule de sa matière : la moyenne
    # Retour à la note d'origine : la table et a = 1 reviennent au prochain import.
    monkeypatch.setenv("IRT_DIFFICULTES", "note")
    importer(dossier)
    q1, q2 = (Question.objects.get(cle=f"ensa-2024-maths-q0{i}") for i in (1, 2))
    assert (q1.a, q1.b, q2.a, q2.b) == (1.0, 0.0, 1.0, 2.0)


def test_interrupteur_inconnu_garde_la_note(monkeypatch):
    from banque import difficultes_depart

    monkeypatch.setenv("IRT_DIFFICULTES", "nimporte")
    assert difficultes_depart.mode() == "note"
    monkeypatch.delenv("IRT_DIFFICULTES")
    assert difficultes_depart.mode() == "note"
