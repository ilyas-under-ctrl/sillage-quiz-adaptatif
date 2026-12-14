"""Chaîne d'extraction complète avec un modèle simulé (aucun appel réseau).

Ce qui est protégé : une tâche passe par transcription, rapprochement avec le
corrigé, réparation par le validateur et écriture ; les questions sortent au
statut « à valider » ; une réponse tronquée est redécoupée ; un chemin de sortie
inventé par le modèle est refusé ; l'évaluation retrouve la référence.
"""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import evaluer_extraction  # noqa: E402
import extraire  # noqa: E402
from fournisseurs import Appel  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "data" / "questions" / "ensa" / "ensa-2025-maths.json"
SORTIE = "data/questions/ensa/ensa-2025-maths.json"


def tache_test(nb_pages: int = 2) -> dict:
    pages = sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "data" / "pages").glob("ensa-2025-image-0*/p01.png"))
    if len(pages) < nb_pages:
        pytest.skip("pages rendues absentes (python pipeline/render_pages.py)")
    pages = pages[:nb_pages]
    return {"id": "test-ensa-2025", "concours": "ENSA", "annee": 2025, "pages": pages, "corriges": [],
            "sources": [{"image": p, "fichier": p.split("/")[2] + ".jpg", "page": 1} for p in pages],
            "sorties": [SORTIE], "notes": "test"}


class FauxModele:
    """Renvoie la référence, avec une question abîmée pour exercer la réparation."""

    nom, modele = "faux", "modele-test"

    def __init__(self, tronquer_lots_de_plus_de: int | None = None, sortie: str = SORTIE):
        self.reference = json.loads(REFERENCE.read_text(encoding="utf-8"))["questions"]
        self.tronquer = tronquer_lots_de_plus_de
        self.sortie = sortie
        self.appels: list[tuple[str, int]] = []

    def generer(self, consigne: str, images: list, demande: str) -> Appel:
        if demande.startswith("Ces questions ne passent pas"):
            self.appels.append(("reparation", len(images)))
            return Appel(json.dumps({"questions": [q for q in self.reference if q["id"].endswith("q05")]}))
        self.appels.append(("transcription", len(images)))
        if self.tronquer and len(images) > self.tronquer:
            return Appel('{"fichiers": [', tronque=True)
        lot = re.search(r"lot (\w+)/", demande).group(1)
        moitie = len(self.reference) // 2
        questions = copy.deepcopy(self.reference[:moitie] if lot in {"1", "1a"} else self.reference[moitie:])
        for q in questions:
            if q["id"].endswith("q05"):
                q["options"] = ["une seule"]  # invalide : un QCM a de 2 à 6 options
        return Appel(json.dumps({"fichiers": [{"sortie": self.sortie, "sujet": {"concours": "ENSA"},
                                               "questions": questions}]}))


@pytest.fixture
def travail(tmp_path, monkeypatch):
    monkeypatch.setattr(extraire, "TRAVAIL", tmp_path / "travail")
    monkeypatch.setattr(extraire, "PAGES_PAR_LOT", 1)
    return tmp_path


def test_chaine_complete_ecrit_des_questions_a_valider_et_retrouve_la_reference(travail):
    modele = FauxModele()
    bilan = extraire.Extracteur(modele).traiter(tache_test(), travail / "sortie")
    fichier = travail / "sortie" / "ensa" / "ensa-2025-maths.json"
    questions = json.loads(fichier.read_text(encoding="utf-8"))["questions"]
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))["questions"]
    assert bilan["rejets"] == 0
    assert len(questions) == len(reference)
    assert {q["statut"] for q in questions} == {"a_valider"}
    assert {q["annotateur"] for q in questions} == {"faux:modele-test"}
    assert ("reparation", 0) in modele.appels  # la question abîmée a été réparée
    resultat = evaluer_extraction.evaluer(travail / "sortie")
    assert resultat["couverture"] == 1.0 and resultat["accord_reponse"] == 1.0
    assert resultat["cer_enonce_median"] == 0.0


def test_le_cache_evite_de_repayer_un_appel(travail):
    tache = tache_test()
    extraire.Extracteur(FauxModele()).traiter(tache, travail / "sortie")
    second = FauxModele()
    extraire.Extracteur(second).traiter(tache, travail / "sortie2")
    assert second.appels == []


def test_reponse_tronquee_redecoupee_en_deux(travail, monkeypatch):
    monkeypatch.setattr(extraire, "PAGES_PAR_LOT", 2)
    modele = FauxModele(tronquer_lots_de_plus_de=1)
    extraire.Extracteur(modele).traiter(tache_test(2), travail / "sortie")
    tailles = [n for etape, n in modele.appels if etape == "transcription"]
    assert tailles == [2, 1, 1]
    assert (travail / "sortie" / "ensa" / "ensa-2025-maths.json").exists()


def test_chemin_de_sortie_invente_par_le_modele_refuse(travail):
    modele = FauxModele(sortie="../../backend/config/settings.json")
    extraire.Extracteur(modele).traiter(tache_test(), travail / "sortie")
    assert not list((travail / "sortie").rglob("*.json"))
    assert not (ROOT / "backend" / "config" / "settings.json").exists()


@pytest.mark.parametrize("sortie, attendu", [
    (SORTIE, SORTIE),
    ("ensa-2025-maths.json", SORTIE),            # nom seul : rattaché au fichier prévu
    ("data/questions/ensa/autre.json", None),
    (None, SORTIE),                               # une seule sortie prévue
])
def test_sortie_autorisee(sortie, attendu):
    assert extraire.sortie_autorisee(sortie, [SORTIE]) == attendu
