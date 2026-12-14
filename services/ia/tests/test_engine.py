"""Tests unitaires du moteur et test de convergence par candidats virtuels."""

import numpy as np
import pytest

from irt_engine import (
    ItemBank,
    calibrate_rasch,
    chapter_mastery,
    estimate_eap,
    fisher_information,
    probability,
    select_max_information,
    select_random,
    select_staircase,
    select_training,
)


def bank_of(b, a=1.0, c=0.0, chapter=None) -> ItemBank:
    b = np.asarray(b, float)
    return ItemBank(
        a=np.full(b.shape, a),
        b=b,
        c=np.full(b.shape, c),
        chapter=np.zeros(b.shape, int) if chapter is None else np.asarray(chapter),
    )


def test_probability_is_half_at_difficulty_without_guessing():
    assert probability(1.0, 1.0, 1.0, 0.0) == pytest.approx(0.5)


def test_probability_tends_to_guessing_floor():
    assert probability(-30.0, 1.0, 0.0, 0.25) == pytest.approx(0.25)


def test_probability_increases_with_theta():
    values = probability(np.linspace(-3, 3, 20), 1.2, 0.3, 0.25)
    assert np.all(np.diff(values) > 0)


def test_information_matches_numerical_definition():
    theta, a, b, c, h = 0.4, 1.3, 0.1, 0.25, 1e-5
    p = probability(theta, a, b, c)
    slope = (probability(theta + h, a, b, c) - probability(theta - h, a, b, c)) / (2 * h)
    assert fisher_information(theta, a, b, c) == pytest.approx(slope**2 / (p * (1 - p)), rel=1e-6)


def test_rasch_information_peaks_at_difficulty():
    thetas = np.linspace(-3, 3, 601)
    assert thetas[np.argmax(fisher_information(thetas, 1.0, 0.7, 0.0))] == pytest.approx(0.7, abs=0.02)


def test_bank_rejects_invalid_parameters():
    with pytest.raises(ValueError):
        ItemBank(a=np.array([0.0]), b=np.zeros(1), c=np.zeros(1), chapter=np.zeros(1, int))
    with pytest.raises(ValueError):
        ItemBank(a=np.ones(2), b=np.zeros(1), c=np.zeros(1), chapter=np.zeros(1, int))


def test_eap_without_answers_returns_prior():
    estimate = estimate_eap(bank_of([0.0]), [], [])
    assert estimate.theta == pytest.approx(0.0, abs=1e-6)
    assert estimate.sd == pytest.approx(1.0, abs=0.02)


def test_eap_is_defined_when_all_answers_correct():
    estimate = estimate_eap(bank_of(np.zeros(10)), range(10), np.ones(10))
    assert 0.5 < estimate.theta < 4.0


def test_eap_moves_in_the_direction_of_answers():
    bank = bank_of(np.zeros(5))
    assert estimate_eap(bank, range(5), np.ones(5)).theta > 0 > estimate_eap(bank, range(5), np.zeros(5)).theta


def test_eap_ignores_unanswered_questions():
    bank = bank_of(np.zeros(3))
    with_blank = estimate_eap(bank, [0, 1, 2], [1.0, np.nan, 0.0])
    without = estimate_eap(bank, [0, 2], [1.0, 0.0])
    assert with_blank == without


def test_uncertainty_shrinks_with_answers():
    bank = bank_of(np.zeros(20))
    responses = np.tile([1.0, 0.0], 10)
    assert estimate_eap(bank, range(20), responses).sd < estimate_eap(bank, range(2), responses[:2]).sd


def test_max_information_picks_closest_difficulty_under_rasch():
    bank = bank_of([-2.0, 0.0, 2.0])
    assert select_max_information(bank, [], 0.1, np.random.default_rng(0)) == 1


def test_selection_never_repeats_a_question():
    bank = bank_of(np.linspace(-2, 2, 6))
    rng = np.random.default_rng(1)
    asked: list[int] = []
    for _ in range(6):
        asked.append(select_max_information(bank, asked, 0.0, rng, top_k=2))
    assert sorted(asked) == list(range(6))


def test_selection_fails_on_empty_bank():
    with pytest.raises(ValueError):
        select_random(bank_of([0.0]), [0], np.random.default_rng(0))


def test_chapter_balancing_serves_lagging_chapter():
    bank = bank_of([0.0, 0.0, 3.0], chapter=[0, 0, 1])
    item = select_max_information(bank, [0], 0.0, np.random.default_rng(0), chapter_targets={0: 0.5, 1: 0.5})
    assert item == 2


def test_staircase_moves_up_then_down():
    bank = bank_of(np.linspace(-2, 2, 50))
    rng = np.random.default_rng(0)
    hard = select_staircase(bank, [0], [1.0], rng)
    easy = select_staircase(bank, [0], [0.0], rng)
    assert bank.b[hard] > bank.b[easy]


def test_staircase_ignores_blanks():
    bank = bank_of(np.linspace(-2, 2, 50))
    item = select_staircase(bank, [0, 1], [np.nan, np.nan], np.random.default_rng(0))
    assert abs(bank.b[item]) <= 0.5


def test_chapter_mastery_defaults_to_global_level():
    bank = bank_of([0.0, 0.0], chapter=[0, 1])
    assert chapter_mastery(bank, [], [], 0.8)[1] == pytest.approx(0.8, abs=0.02)


def test_training_targets_weakest_chapter_and_probability():
    bank = bank_of([-3.0, -0.85, 0.0, 0.0, 0.0], chapter=[0, 0, 1, 1, 1])
    asked = [2, 3]
    responses = [1.0, 1.0]
    item = select_training(bank, asked, responses, 0.0, np.random.default_rng(0), top_k=1)
    # Chapitre 0 plus faible ; P(theta=0, b=-0.85) vaut environ 0,70.
    assert item == 1


def test_calibration_without_data_returns_expert_value_with_zero_confidence():
    result = calibrate_rasch(np.full((3, 2), np.nan), c=0.25, b_prior_mean=[0.5, -1.0])
    assert result.b == pytest.approx([0.5, -1.0], abs=1e-6)
    assert result.confidence == pytest.approx([0.0, 0.0], abs=1e-6)


def test_calibration_recovers_difficulties():
    rng = np.random.default_rng(3)
    b_true = rng.normal(0, 1, 30)
    theta = rng.normal(0, 1, 3000)
    p = probability(theta[:, None], 1.0, b_true[None, :], 0.25)
    x = (rng.random(p.shape) < p).astype(float)
    result = calibrate_rasch(x, c=0.25)
    assert np.corrcoef(result.b, b_true)[0, 1] > 0.97
    assert np.sqrt(np.mean((result.b - b_true) ** 2)) < 0.2
    assert np.all(result.confidence > 0.8)


def test_calibration_handles_sparse_data_and_confidence_grows():
    rng = np.random.default_rng(4)
    b_true = rng.normal(0, 1, 20)
    theta = rng.normal(0, 1, 2000)
    p = probability(theta[:, None], 1.0, b_true[None, :], 0.25)
    x = (rng.random(p.shape) < p).astype(float)
    x[rng.random(x.shape) < 0.5] = np.nan
    x[100:, 0] = np.nan
    result = calibrate_rasch(x, c=0.25)
    assert np.isfinite(result.b).all()
    assert result.confidence[0] < result.confidence[1:].min()


def test_virtual_candidates_converge_to_true_level():
    rng = np.random.default_rng(7)
    b = rng.normal(0, 1, 200)
    bank = bank_of(b, c=0.25)
    thetas = np.array([-1.5, 0.0, 1.5])
    errors = []
    for theta_true in thetas:
        for _ in range(60):
            asked: list[int] = []
            responses: list[float] = []
            theta = 0.0
            for _ in range(30):
                item = select_max_information(bank, asked, theta, rng)
                asked.append(item)
                responses.append(float(rng.random() < probability(theta_true, 1.0, b[item], 0.25)))
                theta = estimate_eap(bank, asked, responses).theta
            errors.append(theta - theta_true)
    assert np.sqrt(np.mean(np.square(errors))) < 0.6
