"""Politique robuste au démarrage à froid et apprentissage en ligne des difficultés.

Ce qui est protégé : le classement des chapitres de la politique robuste ne dépend pas
des difficultés (contrôle : celui de la politique par défaut, si) ; sans réponse, il
retombe sur l'ordre des codes et tire au hasard parmi des questions indiscernables ;
le mélange passe au classement IRT quand les questions ont des réponses ; la difficulté
apprise en ligne baisse après une réussite, monte après un échec, à pas décroissant ;
la boucle d'élève de l'étude reproduit simulate_student ; l'API sert
« entrainement_robuste » sans changer la politique d'entraînement par défaut.
"""

from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import main, stockage
from app.politiques import (
    DifficulteEnLigne,
    classement_chapitres_robuste,
    mastery_with_prior,
    select_training_robuste,
)
from app.similarite import Index
from irt_engine import ItemBank
from simulation.apprentissage import MODELS, make_policies, simulate_student
from simulation.demarrage_froid import REGLAGES, simuler_eleve
from simulation.run_apprentissage import banks


def bank_of(b, chapter):
    n = len(b)
    return ItemBank(a=np.ones(n), b=np.asarray(b, float), c=np.full(n, 0.25), chapter=np.asarray(chapter))


CHAPITRES = np.repeat(np.arange(4), 5)
# chapitre 0 : 0/3 ; chapitre 1 : 1/3 ; chapitre 2 : 2/3 ; chapitre 3 : 3/3
POSEES = [0, 1, 2, 5, 6, 7, 10, 11, 12, 15, 16, 17]
REPONSES = [0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.0]


# ------------------------------------------------------------ classement sans b
def test_le_classement_robuste_ignore_les_difficultes():
    rng = np.random.default_rng(0)
    ordres, ordres_irt = set(), set()
    for _ in range(20):
        bank = bank_of(rng.normal(0, 3, 20), CHAPITRES)
        ordres.add(tuple(classement_chapitres_robuste(bank, POSEES, REPONSES, range(4))))
        m = mastery_with_prior(bank, POSEES, REPONSES, 0.0)
        ordres_irt.add(tuple(sorted(range(4), key=lambda k: (m[k], k))))
    assert ordres == {(0, 1, 2, 3)}                 # du plus faible au plus fort, quelles que soient les b
    assert len(ordres_irt) > 1                       # contrôle : le classement IRT, lui, suit les b


def test_le_taux_est_resserre_vers_le_taux_global():
    bank = bank_of(np.zeros(20), CHAPITRES)
    # chapitre 0 : un seul échec (0/1) ; chapitre 1 : 1/5 ; chapitre 2 : 5/5 ; taux global 6/11
    posees = [0, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]
    reponses = [0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
    brut = classement_chapitres_robuste(bank, posees, reponses, [0, 1, 2], force_prior=1e-9)
    resserre = classement_chapitres_robuste(bank, posees, reponses, [0, 1, 2], force_prior=4.0)
    assert brut[0] == 0                              # taux brut : 0/1 < 1/5
    assert resserre[0] == 1                          # un échec isolé pèse moins que quatre sur cinq
    assert classement_chapitres_robuste(bank, [5, 0], [np.nan, 1.0], [0, 1])[0] == 1  # « je ne sais pas » = échec


def test_sans_reponse_ordre_des_codes_et_tirage_uniforme_si_b_indiscernables():
    bank = bank_of(np.zeros(20), CHAPITRES)
    assert classement_chapitres_robuste(bank, [], [], [3, 1, 0, 2]) == [0, 1, 2, 3]
    choix = {select_training_robuste(bank, [], [], 0.0, np.random.default_rng(g)) for g in range(60)}
    assert choix <= set(range(15))                   # trois premiers chapitres
    assert len(choix) > 8                            # pas toujours les mêmes indices (égalités au hasard)


def test_le_melange_passe_au_classement_irt_quand_les_questions_ont_des_reponses():
    rng = np.random.default_rng(3)
    bank = bank_of(rng.normal(0, 3, 20), CHAPITRES)
    m = mastery_with_prior(bank, POSEES, REPONSES, 0.0)
    irt = sorted(range(4), key=lambda k: (m[k], k))
    assert irt != [0, 1, 2, 3]
    assert classement_chapitres_robuste(bank, POSEES, REPONSES, range(4), poids_irt=1.0, maitrise_irt=m) == irt
    for g in range(10):
        r = np.random.default_rng(g)
        sans = select_training_robuste(bank, POSEES, REPONSES, 0.0, r, n_chapters=1)
        assert bank.chapter[sans] == 0
        r = np.random.default_rng(g)
        avec = select_training_robuste(bank, POSEES, REPONSES, 0.0, r, n_chapters=1, n_reponses=np.full(20, 1e6))
        assert bank.chapter[avec] == irt[0]


def test_l_a_priori_de_chapitre_est_accepte_et_ne_repose_jamais_une_question():
    bank = bank_of(np.linspace(-2, 2, 20), CHAPITRES)
    prior = {3: (-3.0, 0.2)}                         # l'historique dit le chapitre 3 très faible
    for g in range(10):
        r = np.random.default_rng(g)
        k = select_training_robuste(bank, POSEES, REPONSES, 0.0, r, chapter_prior=prior)
        assert k not in POSEES
        k = select_training_robuste(bank, POSEES, REPONSES, 0.0, np.random.default_rng(g), n_chapters=1,
                                    chapter_prior=prior, n_reponses=np.full(20, 1e6))
        assert bank.chapter[k] == 3                  # via la partie IRT du mélange


# --------------------------------------------------------- difficulté en ligne
def test_la_difficulte_apprise_va_dans_le_bon_sens_a_pas_decroissant():
    d = DifficulteEnLigne(np.zeros(2), np.ones(2), np.full(2, 0.25), sd_prior=1.0)
    pas_reussite, pas_echec = [], []
    for _ in range(6):
        avant = d.b.copy()
        d.observer(0, 0.0, 1.0)
        d.observer(1, 0.0, 0.0)
        pas_reussite.append(d.b[0] - avant[0])
        pas_echec.append(d.b[1] - avant[1])
    assert all(p < 0 for p in pas_reussite) and all(p > 0 for p in pas_echec)
    assert all(abs(a) > abs(b) for a, b in zip(pas_reussite, pas_reussite[1:]))
    assert all(abs(a) > abs(b) for a, b in zip(pas_echec, pas_echec[1:]))
    assert d.ecart_type(0) < 1.0 and d.n.tolist() == [6, 6]
    avant = d.b.copy()
    d.observer(0, 0.0, np.nan)                       # une non-réponse n'apporte rien
    assert d.b[0] == avant[0] and d.n[0] == 6


def test_la_difficulte_apprise_part_de_l_annotation_ramenee_dans_l_echelle():
    serre = DifficulteEnLigne(np.array([0.7, -20.0]), np.ones(2), np.full(2, 0.25), sd_prior=1.0)
    assert serre.b[0] == pytest.approx(0.7, abs=0.05)
    assert -4.5 < serre.b[1] < -3.0
    # Réglage livré (sd = 2) : la grille bornée à ±5 resserre le départ vers 0 (limite documentée)
    d = DifficulteEnLigne(np.array([0.7, -20.0, 2.0]), np.ones(3), np.full(3, 0.25))
    assert 0.55 < d.b[0] < 0.7 and 1.6 < d.b[2] < 2.0 and -3.5 < d.b[1] < -2.5
    assert d.b[1] < d.b[0] < d.b[2]                  # l'ordre de l'annotation est conservé


# ------------------------------------------------------------ boucle de l'étude
def test_la_boucle_de_l_etude_reproduit_simulate_student():
    bank = banks(2026, 6)[2]
    for index, a in ((4, True), (11, False)):
        r = simulate_student(MODELS["pfa"], make_policies(0.7)["entrainement_multi"], bank, 3.0, index, 2026,
                             (0, 40), a)
        assert simuler_eleve("pfa", "multi", bank, 3.0, index, 2026, a, None, REGLAGES) == (r.pre_exp, r.post_exp[40])


# --------------------------------------------------------------------- API
@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(stockage, "CHEMIN", tmp_path / "ia.sqlite3")
    main._items.clear()
    monkeypatch.setattr(main, "_index", Index())
    monkeypatch.setattr(main, "_rng", np.random.default_rng(0))
    yield TestClient(main.app)
    main._items.clear()


def test_l_api_sert_entrainement_robuste_sans_changer_le_defaut(client):
    items = [{"cle": f"q{i}", "matiere": "mathematiques", "chapitre": f"M0{i % 4}", "a": 1.0, "b": b, "c": 0.25}
             for i, b in enumerate(np.linspace(-2, 2, 12))]
    client.post("/banque/synchroniser", json={"items": items})
    corps = {"session_ref": "s", "deja_posees": ["q0", "q4"], "reponses": [0.0, 0.0],
             "candidats": [it["cle"] for it in items],
             "a_priori": {"theta": 0.0, "se": 0.8, "chapitres": {"M01": {"theta": -1.0, "sd": 0.5}}}}
    choix = {}
    for politique in ("entrainement", "entrainement_multi", "entrainement_robuste"):
        main._rng = np.random.default_rng(1)
        r = client.post("/selection", json={"politique": politique, **corps})
        assert r.status_code == 200, r.text
        assert r.json()["politique"] == politique
        choix[politique] = r.json()["cle"]
    assert choix["entrainement"] == choix["entrainement_multi"]      # le défaut reste la variante trois chapitres
    assert choix["entrainement_robuste"] not in {"q0", "q4"}
    assert "entrainement_robuste" in main.POLITIQUES_A_PRIORI
