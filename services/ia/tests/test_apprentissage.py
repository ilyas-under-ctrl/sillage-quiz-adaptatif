"""Tests des élèves virtuels qui apprennent et du protocole pré-test / post-test."""

import numpy as np
import pytest

from simulation.apprentissage import (
    GUESS,
    MODELS,
    POLICY_NAMES,
    VARIANT_POLICY_NAMES,
    BKTStudent,
    DriftStudent,
    PFAStudent,
    curriculum_sequence,
    hake,
    make_bank,
    make_policies,
    reference_theta,
    simulate_cat,
    simulate_student,
)
from simulation.run_apprentissage import run_protocol_chunk


@pytest.fixture(scope="module")
def bank():
    return make_bank(np.random.default_rng(11))


# --- Banque et formes


def test_bank_has_disjoint_balanced_forms_excluded_from_practice(bank):
    assert len(bank.b) == 140 and len(np.unique(bank.chapter)) == 13
    assert len(bank.form_a) == len(bank.form_b) == 20
    assert not set(bank.form_a) & set(bank.form_b)
    assert not (set(bank.form_a) | set(bank.form_b)) & set(bank.practice.tolist())
    assert len(bank.practice) == 100
    for form in (bank.form_a, bank.form_b):
        counts = np.bincount(bank.chapter[form], minlength=13)
        assert counts.min() >= 1 and counts.max() <= 2
    assert abs(bank.b[bank.form_a].mean() - bank.b[bank.form_b].mean()) < 0.3


def test_annotation_noise_is_nested_and_zero_at_sigma_zero(bank):
    np.testing.assert_allclose(bank.annotated(0.0).b, bank.b)
    np.testing.assert_allclose(bank.annotated(1.0).b - bank.b, 2 * (bank.annotated(0.5).b - bank.b))
    assert np.all(bank.practice_bank(0.5).c == GUESS)


# --- Modèles d'apprentissage : monotonie


def test_drift_ability_never_decreases_and_peaks_at_moderate_difficulty():
    gains = {}
    for b in (-4.0, 0.0, 4.0):
        student = DriftStudent(np.zeros(13), eta=0.2, lam=0.5)
        student.answer(b, 3, u=0.0, u_learn=1.0)  # u = 0 : réponse juste
        gains[b] = student.theta[3]
        assert np.all(student.theta >= 0)
        assert np.count_nonzero(student.theta) == 1  # seul le chapitre travaillé bouge
    assert gains[0.0] > gains[-4.0] and gains[0.0] > gains[4.0]


def test_drift_success_only_ignores_failures_and_feedback_learns_less_from_them():
    only_success = DriftStudent(np.zeros(13), eta=0.2, lam=0.0)
    only_success.answer(0.0, 0, u=0.999, u_learn=1.0)  # u proche de 1 : réponse fausse
    assert only_success.theta[0] == 0.0
    fail, win = DriftStudent(np.zeros(13), 0.2, 0.5), DriftStudent(np.zeros(13), 0.2, 0.5)
    fail.answer(0.0, 0, u=0.999, u_learn=1.0)
    win.answer(0.0, 0, u=0.0, u_learn=1.0)
    assert 0.0 < fail.theta[0] < win.theta[0]


def test_success_probability_decreases_with_difficulty_for_every_model():
    rng = np.random.default_rng(0)
    b = np.linspace(-3, 3, 30)
    for name, model in MODELS.items():
        student = model.draw(rng, True)
        p = student.p_correct(b, np.full(30, 2))
        assert np.all(np.diff(p) < 0), name
        assert np.all((p > GUESS) & (p < 1)), name


def test_bkt_mastery_is_absorbing_and_raises_success():
    student = BKTStudent(np.zeros(13, dtype=bool), tau=0.0, gap=3.0, learn=0.3)
    before = student.p_correct(np.array([0.0]), np.array([5]))[0]
    student.answer(0.0, 5, u=0.999, u_learn=0.1)  # aléa < learn : le chapitre est appris
    assert student.known[5] and student.known.sum() == 1
    assert student.p_correct(np.array([0.0]), np.array([5]))[0] > before
    for u_learn in np.linspace(0, 1, 20):
        student.answer(0.0, 5, u=0.0, u_learn=u_learn)
        assert student.known[5]


def test_bkt_without_learning_never_changes_state():
    student = BKTStudent(np.zeros(13, dtype=bool), tau=0.0, gap=3.0, learn=0.0)
    for _ in range(50):
        student.answer(0.0, 1, u=0.5, u_learn=0.0)
    assert not student.known.any()


def test_pfa_success_teaches_more_than_failure_and_both_help():
    p0 = PFAStudent(np.zeros(13), gamma=0.15, rho=0.05).p_correct(np.array([0.0]), np.array([0]))[0]
    win, fail = PFAStudent(np.zeros(13), 0.15, 0.05), PFAStudent(np.zeros(13), 0.15, 0.05)
    win.answer(0.0, 0, u=0.0, u_learn=1.0)
    fail.answer(0.0, 0, u=0.999, u_learn=1.0)
    p_win = win.p_correct(np.array([0.0]), np.array([0]))[0]
    p_fail = fail.p_correct(np.array([0.0]), np.array([0]))[0]
    assert p_win > p_fail > p0


def test_learning_flag_false_gives_a_static_twin(bank):
    for name in ("derive_succes", "derive_feedback", "bkt", "pfa"):
        student = MODELS[name].draw(np.random.default_rng(5), False)
        before = student.p_correct(bank.b, bank.chapter).copy()
        for item in bank.practice[:30]:
            student.answer(float(bank.b[item]), int(bank.chapter[item]), 0.3, 0.0)
        np.testing.assert_allclose(student.p_correct(bank.b, bank.chapter), before, err_msg=name)


# --- Protocole et politiques


@pytest.mark.parametrize("policy_name", VARIANT_POLICY_NAMES)
def test_policy_never_repeats_an_item_and_never_uses_a_form(bank, policy_name):
    policy = make_policies()[policy_name]
    result = simulate_student(MODELS["derive_feedback"], policy, bank, 0.5, index=3, seed=1, checkpoints=(0, 60))
    items = result.practice_items
    assert len(items) == 60 and len(set(items)) == 60
    assert not set(items) & (set(bank.form_a.tolist()) | set(bank.form_b.tolist()))


def test_curriculum_can_exhaust_the_practice_bank_without_repeats(bank):
    practice = bank.practice_bank(0.5)
    sequence = curriculum_sequence(practice, len(practice))
    assert sorted(sequence) == list(range(len(practice)))
    short = curriculum_sequence(practice, 40)
    chapters = practice.chapter[short]
    assert np.all(np.diff(chapters) >= 0)  # chapitre par chapitre
    for k in np.unique(chapters):
        assert np.all(np.diff(practice.b[short][chapters == k]) >= 0)  # facile puis difficile
    assert len(np.unique(chapters)) == 13


def test_same_seed_reproduces_and_other_seed_differs(bank):
    policy = make_policies()["entrainement"]
    a = simulate_student(MODELS["bkt"], policy, bank, 0.5, index=7, seed=42, checkpoints=(0, 20))
    b = simulate_student(MODELS["bkt"], policy, bank, 0.5, index=7, seed=42, checkpoints=(0, 20))
    c = simulate_student(MODELS["bkt"], policy, bank, 0.5, index=7, seed=43, checkpoints=(0, 20))
    assert (a.practice_items, a.pre_obs, a.post_obs, a.post_exp) == (b.practice_items, b.pre_obs, b.post_obs, b.post_exp)
    assert a.success_rate[20] == b.success_rate[20]
    assert a.practice_items != c.practice_items or a.post_obs != c.post_obs


def test_pretest_is_identical_across_policies(bank):
    results = [
        simulate_student(MODELS["pfa"], make_policies()[p], bank, 0.5, index=4, seed=9, checkpoints=(0, 20))
        for p in POLICY_NAMES
    ]
    assert len({(r.pre_obs, r.pre_exp, r.post_exp[0]) for r in results}) == 1


def test_static_student_has_no_expected_gain(bank):
    result = simulate_student(MODELS["statique"], make_policies()["aleatoire"], bank, 0.5, 2, 3, (0, 20, 40))
    assert result.post_exp[0] == result.post_exp[20] == result.post_exp[40]


def test_results_do_not_depend_on_chunking():
    key = ("derive_succes", "staircase", 0.5, 0.7, 20)
    _, _, _, whole = run_protocol_chunk((key, 0, 6, 5, 3))
    _, _, _, first = run_protocol_chunk((key, 0, 2, 5, 3))
    _, _, _, rest = run_protocol_chunk((key, 2, 6, 5, 3))
    for field in whole:
        np.testing.assert_array_equal(whole[field], np.concatenate([first[field], rest[field]]))


# --- Indicateurs


def test_hake_is_normalised_on_group_means():
    assert hake(np.array([50.0, 50.0]), np.array([75.0, 75.0])) == pytest.approx(0.5)
    assert hake(np.array([60.0]), np.array([60.0])) == 0.0


def test_reference_theta_recovers_a_flat_drift_profile(bank):
    student = DriftStudent(np.full(13, 0.8), eta=0.0, lam=0.0)
    assert reference_theta(student, bank) == pytest.approx(0.8, abs=1e-3)


def test_cat_session_stops_at_standard_error_threshold(bank):
    result = simulate_cat(MODELS["derive_feedback"], bank, 0.5, index=1, seed=2, learning=True)
    assert result.n_items <= 40
    assert (result.sd <= 0.5) == result.reached
