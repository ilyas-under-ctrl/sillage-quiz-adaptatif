"""Tests du traçage de connaissances : invariants des données, absence de fuite,
modèles (un pas d'entraînement, probabilités dans [0, 1]) et métriques.

Les tests sur les vrais jeux sont sautés si les données externes sont absentes.
Lancer depuis la racine : python -m pytest ml/tests/test_tracage.py -q
"""

from __future__ import annotations

import numpy as np
import pytest
import torch

from ml.tracage import donnees as D
from ml.tracage import metriques as M
from ml.tracage.modeles import NOMS, creer, source_texte

# ---------------------------------------------------------------- données synthétiques


def _jeu_jouet(n_eleves: int = 12, n_q: int = 30, n_kc: int = 5, k_max: int = 2, graine: int = 0) -> list[D.Seq]:
    rng = np.random.default_rng(graine)
    seqs = []
    for e in range(n_eleves):
        n = int(rng.integers(5, 40))
        q = rng.integers(0, n_q, n).astype(np.int32)
        c = np.full((n, k_max), -1, np.int16)
        c[:, 0] = q % n_kc
        c[q % 3 == 0, 1] = (q[q % 3 == 0] + 1) % n_kc
        r = rng.integers(0, 2, n).astype(np.int8)
        seqs.append(D.Seq(e, q, c, r, e % D.N_PLIS))
    return seqs


def test_vers_tenseurs_premiere_position_non_notee():
    seqs = _jeu_jouet()
    t = D.vers_tenseurs(seqs, 2, longueur=50)
    assert not t.evalue[:, 0].any()
    assert t.evalue.sum() == sum(len(s.q) - 1 for s in seqs)
    assert (t.r[t.evalue] >= 0).all() and (t.q[t.evalue] > 0).all()


def test_fenetres_notent_chaque_interaction_une_fois_avec_historique():
    seqs = _jeu_jouet(n_eleves=3)
    longue = D.Seq(99, np.arange(437, dtype=np.int32) % 30, np.zeros((437, 2), np.int16) - 1, np.ones(437, np.int8))
    longue.c[:, 0] = 1
    seqs.append(longue)
    t = D.fenetres(seqs, 2, longueur=200, pas=50)
    assert t.evalue.sum() == sum(len(s.q) - 1 for s in seqs)
    # chaque position notée après la première fenêtre a au moins 150 interactions d'historique
    lignes_longue = np.where(t.eleve == 99)[0]
    for i in lignes_longue[1:]:
        assert t.evalue[i, :150].sum() == 0


def test_retirer_questions_et_restreindre_evaluation():
    seqs = _jeu_jouet()
    exclues = np.array([0, 1, 2, 3])
    sans = D.retirer_questions(seqs, exclues)
    assert all(not np.isin(s.q, exclues).any() for s in sans)
    t = D.vers_tenseurs(seqs, 2, 50)
    seul = D.restreindre_evaluation(t, exclues)
    assert np.isin(t.q[seul.evalue] - 1, exclues).all()
    hors = D.restreindre_evaluation(t, exclues, inclure=False)
    assert not np.isin(t.q[hors.evalue] - 1, exclues).any()
    assert seul.evalue.sum() + hors.evalue.sum() == t.evalue.sum()


def test_separer_questions_disjoint():
    vf, tf = D.separer_questions(np.arange(1000), graine=3)
    assert len(vf) == 100 and len(tf) == 200
    assert len(np.intersect1d(vf, tf)) == 0


# ---------------------------------------------------------------- vrais jeux (si présents)

_xes = pytest.mark.skipif(not (D.DOSSIER_XES / "question_level").exists(), reason="XES3G5M absent")
_assist = pytest.mark.skipif(not D.FICHIER_ASSIST.exists(), reason="ASSISTments 2009 absent")


@pytest.fixture(scope="module")
def xes():
    return D.charger_xes3g5m()


@pytest.fixture(scope="module")
def assist():
    return D.charger_assist09()


@_xes
def test_xes_aucun_eleve_en_entrainement_et_test(xes):
    app = {s.eleve for s in xes.entrainement}
    test = {s.eleve for s in xes.test}
    assert not app & test
    for pli in range(D.N_PLIS):
        a, v = xes.plis(pli)
        assert not {s.eleve for s in a} & {s.eleve for s in v}
    assert all(len(s.q) <= D.LONGUEUR for s in xes.entrainement)
    assert all(((s.r == 0) | (s.r == 1)).all() for s in xes.test[:200])


@_assist
def test_assist_aucun_eleve_en_entrainement_et_test(assist):
    assert not {s.eleve for s in assist.entrainement} & {s.eleve for s in assist.test}
    for pli in range(D.N_PLIS):
        a, v = assist.plis(pli)
        assert not {s.eleve for s in a} & {s.eleve for s in v}
    assert all(3 <= len(s.q) <= D.LONGUEUR for s in assist.entrainement)
    assert len(assist.test) / (len(assist.test) + len({s.eleve for s in assist.entrainement})) == pytest.approx(0.2, abs=0.01)


@_xes
def test_froid_aucune_question_mise_de_cote_a_l_entrainement(xes):
    vues = np.unique(np.concatenate([s.q for s in xes.entrainement[:3000]]))
    vf, tf = D.separer_questions(vues, graine=0)
    app, _ = xes.plis(0)
    app = D.retirer_questions(app[:3000], np.concatenate([vf, tf]))
    toutes = np.concatenate([s.q for s in app])
    assert not np.isin(toutes, vf).any() and not np.isin(toutes, tf).any()


# ---------------------------------------------------------------- modèles


def _lot_jouet(n_q=30, n_kc=5, k_max=2):
    seqs = _jeu_jouet(n_q=n_q, n_kc=n_kc, k_max=k_max)
    t = D.vers_tenseurs(seqs, k_max, longueur=40)
    return (torch.from_numpy(t.q).long(), torch.from_numpy(t.c).long(), torch.from_numpy(t.r).long(),
            torch.from_numpy(t.evalue))


@pytest.mark.parametrize("nom", NOMS)
def test_un_pas_d_entrainement_et_probabilites(nom):
    torch.manual_seed(0)
    n_q, n_kc = 30, 5
    texte = np.random.default_rng(0).normal(size=(n_q, 16)).astype(np.float32) if source_texte(nom) else None
    m = creer(nom, n_q, n_kc, texte=texte, d=16)
    q, c, r, ev = _lot_jouet(n_q, n_kc)
    opt = torch.optim.Adam(m.parameters(), lr=1e-2)
    m.train()
    perte = torch.nn.functional.binary_cross_entropy_with_logits(m(q, c, r)[ev], r[ev].float())
    opt.zero_grad()
    perte.backward()
    opt.step()
    m.eval()
    with torch.no_grad():
        p = torch.sigmoid(m(q, c, r))
    assert p.shape == q.shape
    assert torch.isfinite(p).all() and (p >= 0).all() and (p <= 1).all()


@pytest.mark.parametrize("nom", ["pfa_item", "bkt", "dkt", "sakt", "akt", "simplekt"])
def test_pas_de_fuite_de_la_reponse_courante(nom):
    """Changer la réponse à la position t ne doit pas changer la prédiction en t (ni avant)."""
    torch.manual_seed(0)
    m = creer(nom, 30, 5, d=16).eval()
    q, c, r, _ = _lot_jouet()
    t = 7
    r2 = r.clone()
    r2[:, t] = 1 - r2[:, t].clamp(min=0)
    with torch.no_grad():
        a, b = m(q, c, r), m(q, c, r2)
    assert torch.allclose(a[:, : t + 1], b[:, : t + 1], atol=1e-5)


@pytest.mark.parametrize("nom", ["pfa_item", "bkt", "dkt", "sakt", "akt", "simplekt"])
def test_eleves_independants_dans_un_lot(nom):
    """La prédiction d'un élève ne dépend pas des autres séquences du lot."""
    torch.manual_seed(0)
    m = creer(nom, 30, 5, d=16).eval()
    q, c, r, _ = _lot_jouet()
    r2 = r.clone()
    r2[1:] = torch.where(r2[1:] >= 0, 1 - r2[1:], r2[1:])
    with torch.no_grad():
        assert torch.allclose(m(q, c, r)[0], m(q, c, r2)[0], atol=1e-5)
        assert torch.allclose(m(q, c, r)[0], m(q[:1], c[:1], r[:1])[0], atol=1e-5)


def test_bkt_stable_sur_longue_serie():
    """Une longue série de réussites puis d'échecs ne fait pas sortir P(L) de [0, 1] (bug float32 vu)."""
    m = creer("bkt", 30, 5)
    c = torch.zeros(1, 200, 2, dtype=torch.long)
    c[0, :, 0] = 3
    r = torch.cat([torch.ones(1, 100), torch.zeros(1, 100)], 1).long()
    with torch.no_grad():
        p = torch.sigmoid(m(torch.ones(1, 200, dtype=torch.long), c, r))
    assert torch.isfinite(p).all()
    assert p[0, 99] > 0.8 and p[0, 199] < 0.5


def test_question_inconnue_retombe_sur_les_competences():
    """Variante Rasch : une question jamais entraînée a μ_q = 0 (repli sur ses compétences)."""
    m = creer("akt", 30, 5, d=16)
    assert float(m.diff.mu.weight.abs().sum()) == 0.0


def test_imputation_par_voisins(monkeypatch):
    """La difficulté d'une question inconnue devient la moyenne de celles de ses plus proches voisines."""
    from ml.tracage import experiences as E

    textes = np.eye(6, dtype=np.float32)
    textes[3] = textes[0] * 0.9 + textes[1] * 0.1  # la question 3 ressemble surtout à 0
    monkeypatch.setattr(E, "plongements", lambda source, n=0: textes)
    m = creer("pfa_item", 6, 2)
    with torch.no_grad():
        m.diff.mu.weight[1:4, 0] = torch.tensor([1.0, 2.0, 3.0])  # questions 0, 1, 2
    assert E._imputer_voisins(m, np.array([3]), np.array([0, 1, 2]), k=2)
    assert float(m.diff.mu.weight[4, 0]) == pytest.approx(1.5)  # moyenne de 0 et 1
    assert not E._imputer_voisins(creer("dkt", 6, 2, d=8), np.array([3]), np.array([0, 1, 2]))


# ---------------------------------------------------------------- métriques


def test_metriques():
    y = np.array([0, 0, 1, 1])
    assert M.auc(y, np.array([0.1, 0.4, 0.35, 0.8])) == pytest.approx(0.75)
    assert M.exactitude(y, np.array([0.1, 0.6, 0.7, 0.8])) == pytest.approx(0.75)
    assert M.perte_log(np.array([1]), np.array([0.5])) == pytest.approx(np.log(2))
    assert M.ece(y, np.array([0.0, 0.0, 1.0, 1.0])) == pytest.approx(0.0)
    assert M.ece(np.array([1, 1]), np.array([0.5, 0.5])) == pytest.approx(0.5)
    assert np.isnan(M.auc(np.array([1, 1]), np.array([0.2, 0.3])))
