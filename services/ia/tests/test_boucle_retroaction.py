"""Briques de la preuve de la boucle de rétroaction (simulation/boucle_retroaction.py).

Ce qui est protégé : la priorité recopiée suit Question.priorite_validation ;
le taux de clés fausses injectées vaut 8 % quelle que soit la force du lien ;
une clé fausse produit une discrimination négative ; des réponses accumulées
rapprochent les difficultés calibrées des vraies ; une politique qui reçoit les
difficultés vraies (z remplacé) les voit bien.
"""

from dataclasses import replace

import numpy as np
import pytest

from simulation import boucle_retroaction as br
from simulation.apprentissage import make_bank


def test_priority_matches_the_api_formula():
    conf = np.array([0.95, 0.95, 0.95, np.nan, 0.6])
    flag = np.array([False, True, False, False, False])
    mismatch = np.array([False, False, True, False, False])
    modele = np.array([False, True, True, False, False])
    verif = np.array([False, False, False, False, True])
    score = br.priorite_validation(conf, flag, mismatch, modele, verif)
    np.testing.assert_allclose(score, [0.95, 0.95 - 1.0 - 0.1, 0.95 - 0.3 - 0.1, 0.5, 0.6 - 0.8])
    assert np.argsort(score)[:2].tolist() == [4, 1]  # les deux désaccords passent en premier


@pytest.mark.parametrize("strength", br.STRENGTHS)
def test_injected_error_rate_is_eight_percent_and_follows_the_signals(strength):
    cov = br.real_covariates()
    rates = [br.inject_errors(cov, strength, np.random.default_rng(k)).mean() for k in range(10)]
    assert np.mean(rates) == pytest.approx(br.ERROR_RATE, abs=0.01)
    wrong = np.concatenate([br.inject_errors(cov, strength, np.random.default_rng(k)) for k in range(10)])
    low_conf = np.tile(np.nan_to_num(cov["conf"], nan=0.5) < 0.7, 10)
    if strength == 0:
        assert abs(wrong[low_conf].mean() - wrong[~low_conf].mean()) < 0.04
    else:
        assert wrong[low_conf].mean() > 2 * wrong[~low_conf].mean()


def test_wrong_key_gives_negative_discrimination_and_right_key_positive():
    cov = br.real_covariates()
    wrong = np.zeros(cov["conf"].size, dtype=bool)
    wrong[::10] = True
    items, x, _ = br.simulate_responses(cov, wrong, 60, np.random.default_rng(0))
    r = br.point_biserial(cov, items, x)
    assert r[wrong].mean() < 0 < r[~wrong].mean()
    order = br.review_orders(np.zeros(wrong.size), r, np.random.default_rng(1))["inadequation"]
    assert wrong[order[: wrong.sum()]].mean() > 0.6  # témoin : l'aléatoire ferait 0,1


def test_more_responses_bring_calibrated_difficulties_closer(monkeypatch):
    monkeypatch.setattr(br, "STAGES", (0, 300))
    monkeypatch.setattr(br, "FRESH_TAKERS", 20)
    out = br.calibration_loop((1.0, 0))
    before, after = out["stages"]
    assert after["rmse_b"] < before["rmse_b"] - 0.1
    assert after["reponses_par_question"] == pytest.approx(300 * br.SESSION_LENGTH / 140)


def test_replacing_z_feeds_the_estimated_difficulties_to_the_engine():
    bank = make_bank(np.random.default_rng(3))
    b_hat = bank.b + 0.3
    np.testing.assert_allclose(replace(bank, z=b_hat - bank.b).annotated(1.0).b, b_hat)
