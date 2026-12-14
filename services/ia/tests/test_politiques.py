"""Variante de la politique d'entraînement (app/politiques.py) et banque de forme réelle.

Ce qui est protégé : la variante ne repose jamais une question, ne sort pas des
trois chapitres les plus faibles, vise la probabilité cible, passe au chapitre
faible suivant quand un chapitre est épuisé ; la banque de forme réelle a des
formes A/B disjointes qui couvrent chaque chapitre ; la banque synthétique
historique n'a pas changé (mêmes tirages que les résultats publiés).
"""

import numpy as np
import pytest

from app.politiques import select_training_multi
from irt_engine import ItemBank, chapter_mastery, probability
from simulation.apprentissage import (
    MODELS,
    VARIANT_POLICY_NAMES,
    chapter_sizes_from_questions,
    make_bank,
    make_policies,
    simulate_student,
)


def bank_of(b, chapter):
    n = len(b)
    return ItemBank(a=np.ones(n), b=np.asarray(b, float), c=np.full(n, 0.25), chapter=np.asarray(chapter))


def five_chapters():
    """Cinq chapitres de quatre questions ; les réponses rendent 0 < 1 < 2 < 3 < 4 en maîtrise."""
    b = np.tile([-2.0, -0.85, 0.0, 1.5], 5)
    chapter = np.repeat(np.arange(5), 4)
    asked = [3, 7, 11, 15, 19]  # la plus difficile de chaque chapitre
    responses = [0.0, 0.0, 1.0, 1.0, 1.0]
    return bank_of(b, chapter), asked, responses


def test_variant_stays_in_the_three_weakest_chapters_and_never_repeats():
    bank, asked, responses = five_chapters()
    mastery = chapter_mastery(bank, asked, responses, 0.0)
    weakest = set(sorted(mastery, key=lambda k: (mastery[k], k))[:3])
    for seed in range(30):
        item = select_training_multi(bank, asked, responses, 0.0, np.random.default_rng(seed))
        assert item not in asked
        assert int(bank.chapter[item]) in weakest


def test_variant_picks_the_question_closest_to_the_target_across_chapters():
    bank, asked, responses = five_chapters()
    mastery = chapter_mastery(bank, asked, responses, 0.0)
    item = select_training_multi(bank, asked, responses, 0.0, np.random.default_rng(0), top_k=1)
    pool = [i for i in range(len(bank)) if i not in asked and mastery[int(bank.chapter[i])] <= sorted(mastery.values())[2]]
    gaps = {i: abs(float(probability(mastery[int(bank.chapter[i])], 1.0, bank.b[i], 0.25)) - 0.7) for i in pool}
    assert gaps[item] == pytest.approx(min(gaps.values()))


def test_variant_falls_back_to_the_next_weakest_chapter_when_one_is_exhausted():
    # Chapitre 0 (le plus faible) épuisé : la variante prend dans 1, 2, 3, jamais dans 4.
    b = [0.0, 0.0, -1.0, -1.0, -1.0, -1.0, -1.0]
    chapter = [0, 0, 1, 2, 3, 4, 4]
    bank = bank_of(b, chapter)
    asked, responses = [0, 1], [0.0, 0.0]
    seen = {int(bank.chapter[select_training_multi(bank, asked, responses, 0.0, np.random.default_rng(s))])
            for s in range(40)}
    assert seen <= {1, 2, 3} and seen
    # Jusqu'à épuisement complet, sans répétition.
    order: list[int] = []
    rng = np.random.default_rng(1)
    for _ in range(len(bank)):
        order.append(select_training_multi(bank, order, [1.0] * len(order), 0.0, rng))
    assert sorted(order) == list(range(len(bank)))
    with pytest.raises(ValueError):
        select_training_multi(bank, order, [1.0] * len(order), 0.0, rng)


def test_variant_uses_weakest_chapter_too_when_it_holds_the_best_question():
    # Témoin : le chapitre le plus faible n'est pas exclu ; avec top_k = 1 la meilleure question y est.
    bank = bank_of([-0.85, 3.0, 3.0, 3.0], chapter=[0, 1, 2, 3])
    assert select_training_multi(bank, [], [], 0.0, np.random.default_rng(0), top_k=1) == 0


def test_real_shaped_bank_has_disjoint_forms_covering_every_chapter():
    sizes = chapter_sizes_from_questions("mathematiques")
    assert len(sizes) >= 13 and min(sizes.values()) >= 2
    bank = make_bank(np.random.default_rng([2026, 7778, 0]), sizes=list(sizes.values()))
    assert len(bank.b) == sum(sizes.values()) and bank.n_chapters == len(sizes)
    assert len(bank.form_a) == len(bank.form_b) == 20
    assert not set(bank.form_a) & set(bank.form_b)
    assert not (set(bank.form_a) | set(bank.form_b)) & set(bank.practice.tolist())
    for form in (bank.form_a, bank.form_b):
        counts = np.bincount(bank.chapter[form], minlength=len(sizes))
        assert counts.min() >= 1 and counts.max() <= 2
        assert np.all(np.array(list(sizes.values()))[counts == 2] >= 8)  # pas de doublon d'arrondi


def test_small_chapters_never_get_two_form_slots():
    with pytest.raises(ValueError):
        make_bank(np.random.default_rng(0), sizes=[1] + [10] * 19)
    bank = make_bank(np.random.default_rng(0), sizes=[3, 4, 5] + [9] * 14)
    for form in (bank.form_a, bank.form_b):
        assert np.all(np.bincount(bank.chapter[form], minlength=17)[:3] == 1)


def test_default_synthetic_bank_is_unchanged():
    """Mêmes tirages qu'avant l'ajout de sizes : la matrice historique reste reproductible."""
    rng = np.random.default_rng([2026, 7777, 0])
    bank = make_bank(np.random.default_rng([2026, 7777, 0]))
    sizes = np.full(13, 140 // 13)
    sizes[: 140 % 13] += 1
    chapter = np.repeat(np.arange(13), sizes)
    offsets = rng.normal(0.0, 0.4, size=13)
    b = 0.5 + offsets[chapter] + rng.normal(0.0, 0.9, size=140)
    np.testing.assert_array_equal(bank.b, b)
    np.testing.assert_array_equal(bank.z, rng.normal(0.0, 1.0, size=140))
    per_form = np.ones(13, dtype=int)
    per_form[rng.permutation(13)[:7]] += 1
    np.testing.assert_array_equal(np.bincount(bank.chapter[bank.form_a], minlength=13), per_form)


def test_every_policy_runs_on_the_real_shaped_bank_without_repeats():
    sizes = list(chapter_sizes_from_questions("mathematiques").values())
    bank = make_bank(np.random.default_rng([2026, 7778, 1]), sizes=sizes)
    for name in VARIANT_POLICY_NAMES:
        for model in ("bkt", "derive_feedback"):
            r = simulate_student(MODELS[model], make_policies()[name], bank, 0.5, index=5, seed=3, checkpoints=(0, 30))
            assert len(r.practice_items) == len(set(r.practice_items)) == 30, name
            assert not set(r.practice_items) & (set(bank.form_a.tolist()) | set(bank.form_b.tolist()))
