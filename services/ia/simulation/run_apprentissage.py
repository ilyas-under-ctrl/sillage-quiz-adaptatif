"""Compare les politiques d'entraînement sur des élèves virtuels qui apprennent.

Usage, depuis services/ia :
    python -m simulation.run_apprentissage --students 2000 --sens-students 1000

Produit, dans --out (results par défaut) :
- apprentissage_rem.csv      matrice d'évaluation robuste (politique x modèle x N) ;
- apprentissage_cible.csv    sensibilité à la probabilité cible de l'entraînement ;
- apprentissage_bruit.csv    sensibilité au bruit d'annotation des difficultés ;
- apprentissage_controle.csv contrôles (élèves sans apprentissage, N = 0) ;
- apprentissage_arret.csv    CAT de mesure avec arrêt à SE <= 0,5 quand le niveau bouge ;
et les figures docs/figures/simulation_*.png.

Avec --diagnostic, seul apprentissage_diagnostic.csv est produit : probabilité
de réussite prédite par le moteur et vraie pour les questions choisies par la
politique d'entraînement (pourquoi la cible n'est pas atteinte).

Chaque élève a ses propres graines : les résultats ne dépendent ni du nombre de
processus ni du découpage en lots. Les politiques sont comparées sur les mêmes
élèves (nombres aléatoires communs), d'où des écarts appariés précis.
"""

from __future__ import annotations

import argparse
import csv
import functools
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from irt_engine import chapter_mastery, estimate_eap, probability, select_training

from .apprentissage import (
    MODELS,
    POLICY_NAMES,
    STREAM_LEARN,
    STREAM_PARAMS,
    STREAM_POLICY,
    STREAM_PRE,
    STREAM_RESP,
    VARIANT_POLICY_NAMES,
    chapter_sizes_from_questions,
    make_bank,
    make_policies,
    simulate_cat,
    simulate_student,
    student_rng,
)

LEARNING_MODELS = ("derive_succes", "derive_feedback", "bkt", "pfa")
LENGTHS = (20, 40, 60)
TARGETS = (0.5, 0.6, 0.7, 0.8, 0.9)
NOISES = (0.0, 0.5, 1.0)
SIGMA_DEFAULT = 0.5
TARGET_DEFAULT = 0.7
SENS_LENGTHS = (20, 40)
CHUNK = 250


BANK_KINDS = ("synthetique", "reelle")


@functools.lru_cache(maxsize=4)
def banks(seed: int, n_banks: int, kind: str = "synthetique") -> tuple:
    """Banques identiques dans tous les processus.

    « synthetique » : 140 questions, 13 chapitres de 10 ou 11 (résultats
    historiques). « reelle » : mêmes lois de difficulté, mais tailles de
    chapitres de la vraie banque de mathématiques (data/questions, questions
    sans depend_de), graines distinctes.
    """
    if kind == "synthetique":
        return tuple(make_bank(np.random.default_rng([seed, 7777, k])) for k in range(n_banks))
    sizes = list(chapter_sizes_from_questions("mathematiques").values())
    return tuple(make_bank(np.random.default_rng([seed, 7778, k]), sizes=sizes) for k in range(n_banks))


# --- Travail d'un lot (fonctions de premier niveau pour le mode spawn de Windows)


def run_protocol_chunk(task: tuple) -> tuple:
    """Simule un lot d'élèves pour une cellule (modèle, politique, bruit, cible, N max)."""
    key, start, stop, seed, n_banks = task
    checkpoints, out = _protocol_chunk(*key, start, stop, seed, banks(seed, n_banks))
    return key, start, checkpoints, out


def run_variant_chunk(task: tuple) -> tuple:
    """Lot de la matrice de la variante : clé (banque, modèle, politique, N max), sigma 0,5, cible 0,7."""
    key, start, stop, seed, n_banks = task
    kind, model_name, policy_name, n_max = key
    bank_list = banks(seed, n_banks, kind)
    checkpoints, out = _protocol_chunk(model_name, policy_name, SIGMA_DEFAULT, TARGET_DEFAULT, n_max, start, stop,
                                       seed, bank_list)
    return key, start, checkpoints, out


def _protocol_chunk(model_name, policy_name, sigma, target, n_max, start, stop, seed, bank_list) -> tuple:
    model = MODELS[model_name]
    policy = make_policies(target)[policy_name]
    checkpoints = (0, n_max) if policy_name == "curriculum" else tuple([0] + [n for n in LENGTHS if n <= n_max])
    n_banks = len(bank_list)
    n = stop - start
    out = {
        "pre_obs": np.zeros(n),
        "pre_exp": np.zeros(n),
        "post_obs": np.zeros((n, len(checkpoints))),
        "post_exp": np.zeros((n, len(checkpoints))),
        "success": np.zeros((n, len(checkpoints))),
        "chapters": np.zeros(n),
    }
    for row, index in enumerate(range(start, stop)):
        bank = bank_list[index % n_banks]
        # Ordre des formes équilibré dans chaque banque (élève i -> banque i mod k).
        pre_form_a = (index // n_banks) % 2 == 0
        result = simulate_student(model, policy, bank, sigma, index, seed, checkpoints, pre_form_a)
        out["pre_obs"][row] = result.pre_obs
        out["pre_exp"][row] = result.pre_exp
        out["post_obs"][row] = [result.post_obs[c] for c in checkpoints]
        out["post_exp"][row] = [result.post_exp[c] for c in checkpoints]
        out["success"][row] = [result.success_rate[c] for c in checkpoints]
        out["chapters"][row] = len(set(bank.chapter[result.practice_items].tolist()))
    return checkpoints, out


def run_cat_chunk(task: tuple) -> tuple:
    """Simule un lot de sessions CAT de mesure, avec ou sans apprentissage."""
    key, start, stop, seed, n_banks = task
    model_name, learning = key
    bank_list = banks(seed, n_banks)
    fields = ("n_items", "reached", "theta_hat", "sd", "theta_start", "theta_end")
    out = {f: np.zeros(stop - start) for f in fields}
    for row, index in enumerate(range(start, stop)):
        r = simulate_cat(MODELS[model_name], bank_list[index % n_banks], SIGMA_DEFAULT, index, seed, learning)
        for f in fields:
            out[f][row] = float(getattr(r, f))
    return key, start, None, out


def run_diagnostic_chunk(task: tuple) -> tuple:
    """Probabilité de réussite prédite par le moteur vs vraie, pour la question choisie par l'entraînement.

    Sépare deux causes possibles d'une cible non atteinte : une estimation biaisée
    (prédite != vraie) ou l'absence de questions proches de la cible.
    """
    key, start, stop, seed, n_banks = task
    model_name, target, n_questions = key
    model = MODELS[model_name]
    bank_list = banks(seed, n_banks)
    predicted, true = [], []
    for index in range(start, stop):
        bank = bank_list[index % n_banks]
        student = model.draw(student_rng(seed, model_name, index, STREAM_PARAMS), True)
        u_pre = student_rng(seed, model_name, index, STREAM_PRE).random(len(bank.b))
        u_resp = student_rng(seed, model_name, index, STREAM_RESP).random(len(bank.b))
        u_learn = student_rng(seed, model_name, index, STREAM_LEARN).random(len(bank.b))
        rng = student_rng(seed, model_name, index, STREAM_POLICY)
        full, practice = bank.annotated(SIGMA_DEFAULT), bank.practice_bank(SIGMA_DEFAULT)
        pre = bank.form_a if (index // n_banks) % 2 == 0 else bank.form_b
        pre_resp = (u_pre[pre] < student.p_correct(bank.b[pre], bank.chapter[pre])).astype(float).tolist()
        theta = estimate_eap(full, pre.tolist(), pre_resp).theta
        asked: list[int] = []
        responses: list[float] = []
        for _ in range(n_questions):
            local = select_training(practice, asked, responses, theta, rng, target_probability=target, top_k=3)
            mastery = chapter_mastery(practice, asked, responses, theta)
            chapter = int(practice.chapter[local])
            predicted.append(float(probability(mastery[chapter], 1.0, practice.b[local], practice.c[local])))
            item = int(bank.practice[local])
            true.append(float(student.p_correct(bank.b[[item]], bank.chapter[[item]])[0]))
            responses.append(student.answer(float(bank.b[item]), chapter, float(u_resp[item]), float(u_learn[item])))
            asked.append(local)
            theta = estimate_eap(full, pre.tolist() + bank.practice[asked].tolist(), pre_resp + responses).theta
    return key, start, "diagnostic", {"predite": np.array(predicted), "vraie": np.array(true)}


def run_diagnostic(n_students: int, seed: int, n_banks: int, workers: int) -> list[dict]:
    """Diagnostic de la cible de l'entraînement (option --diagnostic, N = 40, sigma = 0,5)."""
    keys = [(m, t, 40) for m in ("statique", "derive_feedback") for t in (0.5, 0.7, 0.9)]
    tasks = [(k, s, min(s + 50, n_students), seed, n_banks) for k in keys for s in range(0, n_students, 50)]
    parts: dict[tuple, list] = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for key, start, _, out in pool.map(run_diagnostic_chunk, tasks):
            parts.setdefault(key, []).append((start, out))
    rows = []
    for (model, target, n_q), chunks in parts.items():
        pred = np.concatenate([o["predite"] for _, o in sorted(chunks, key=lambda c: c[0])])
        true = np.concatenate([o["vraie"] for _, o in sorted(chunks, key=lambda c: c[0])])
        rows.append(
            {
                "modele": model,
                "cible": target,
                "N": n_q,
                "eleves": n_students,
                "p_predite_moyenne": r4(pred.mean()),
                "p_vraie_moyenne": r4(true.mean()),
                "part_a_moins_de_0_1_de_la_cible": r4(np.mean(np.abs(pred - target) < 0.1)),
            }
        )
    return rows


# --- Plan d'expérience


def protocol_cells(n_main: int, n_sens: int) -> dict[tuple, int]:
    """Cellules à simuler et nombre d'élèves de chacune (sans doublon)."""
    cells: dict[tuple, int] = {}

    def add(key: tuple, n: int) -> None:
        cells[key] = max(cells.get(key, 0), n)

    for model in LEARNING_MODELS:
        for policy in POLICY_NAMES:
            if policy == "curriculum":
                for n in LENGTHS:
                    add((model, policy, SIGMA_DEFAULT, TARGET_DEFAULT, n), n_main)
            else:
                add((model, policy, SIGMA_DEFAULT, TARGET_DEFAULT, max(LENGTHS)), n_main)
        for target in TARGETS:
            if target != TARGET_DEFAULT:
                add((model, "entrainement", SIGMA_DEFAULT, target, max(SENS_LENGTHS)), n_sens)
        for sigma in NOISES:
            if sigma == SIGMA_DEFAULT:
                continue
            for policy in ("staircase", "cat_mesure", "entrainement"):
                add((model, policy, sigma, TARGET_DEFAULT, max(SENS_LENGTHS)), n_sens)
            for n in SENS_LENGTHS:
                add((model, "curriculum", sigma, TARGET_DEFAULT, n), n_sens)
    add(("statique", "aleatoire", SIGMA_DEFAULT, TARGET_DEFAULT, max(LENGTHS)), n_main)
    return cells


COST = {"entrainement": 10.0, "entrainement_multi": 11.0, "staircase": 3.0, "cat_mesure": 2.0, "aleatoire": 0.3,
        "curriculum": 0.2}


def run_all(n_main: int, n_sens: int, n_cat: int, seed: int, n_banks: int, workers: int) -> tuple[dict, dict]:
    """Exécute toutes les cellules en parallèle et rassemble les tableaux par cellule."""
    tasks = []
    for key, n in protocol_cells(n_main, n_sens).items():
        for start in range(0, n, CHUNK):
            tasks.append((COST[key[1]] * key[4], run_protocol_chunk, (key, start, min(start + CHUNK, n), seed, n_banks)))
    for model in LEARNING_MODELS + ("statique",):
        for learning in (True, False):
            if model == "statique" and learning:
                continue
            for start in range(0, n_cat, CHUNK):
                tasks.append((25.0, run_cat_chunk, ((model, learning), start, min(start + CHUNK, n_cat), seed, n_banks)))
    tasks.sort(key=lambda t: -t[0])

    protocol: dict[tuple, dict] = {}
    cat: dict[tuple, dict] = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fn, args) for _, fn, args in tasks]
        for future in futures:
            key, start, checkpoints, out = future.result()
            target = cat if checkpoints is None else protocol
            parts = target.setdefault(key, {"parts": [], "checkpoints": checkpoints})
            parts["parts"].append((start, out))

    def merge(store: dict) -> dict:
        merged = {}
        for key, value in store.items():
            parts = [out for _, out in sorted(value["parts"], key=lambda p: p[0])]
            merged[key] = {f: np.concatenate([p[f] for p in parts]) for f in parts[0]}
            merged[key]["checkpoints"] = value["checkpoints"]
        return merged

    return merge(protocol), merge(cat)


# --- Statistiques


class Bootstrap:
    """Rééchantillonnage des élèves, partagé entre politiques (comparaisons appariées)."""

    def __init__(self, n_boot: int, seed: int) -> None:
        self.n_boot = n_boot
        self.seed = seed
        self._cache: dict[int, np.ndarray] = {}

    def indices(self, n: int) -> np.ndarray:
        if n not in self._cache:
            self._cache[n] = np.random.default_rng([self.seed, n]).integers(0, n, size=(self.n_boot, n))
        return self._cache[n]


def hake_point(pre: np.ndarray, post: np.ndarray) -> float:
    return float((post.mean() - pre.mean()) / (100.0 - pre.mean()))


def hake_boot(pre: np.ndarray, post: np.ndarray, idx: np.ndarray) -> np.ndarray:
    mean_pre = pre[idx].mean(axis=1)
    return (post[idx].mean(axis=1) - mean_pre) / (100.0 - mean_pre)


def ci(samples: np.ndarray) -> tuple[float, float]:
    low, high = np.percentile(samples, [2.5, 97.5])
    return float(low), float(high)


def series(data: dict, key: tuple, n_questions: int, n: int) -> dict[str, np.ndarray]:
    """Extrait pré, post et taux de réussite d'une cellule au point N, pour les n premiers élèves."""
    cell = data[key]
    j = cell["checkpoints"].index(n_questions)
    return {
        "pre_obs": cell["pre_obs"][:n],
        "pre_exp": cell["pre_exp"][:n],
        "post_obs": cell["post_obs"][:n, j],
        "post_exp": cell["post_exp"][:n, j],
        "success": cell["success"][:n, j],
        "chapters": cell["chapters"][:n],
    }


def cell_key(model: str, policy: str, sigma: float, target: float, n_questions: int, sens: bool) -> tuple:
    if policy == "curriculum":
        return (model, policy, sigma, target, n_questions)
    n_max = max(SENS_LENGTHS) if sens and (sigma != SIGMA_DEFAULT or target != TARGET_DEFAULT) else max(LENGTHS)
    return (model, policy, sigma, target, n_max)


def r4(x: float) -> float:
    return round(float(x), 4)


def rem_rows(data: dict, n_main: int, boot: Bootstrap, n_banks: int) -> list[dict]:
    """Matrice d'évaluation robuste : gain de Hake par modèle, politique et N."""
    rows = []
    idx = boot.indices(n_main)
    banks_of = np.arange(n_main) % n_banks
    for model in LEARNING_MODELS:
        for n_q in LENGTHS:
            stats = {p: series(data, cell_key(model, p, SIGMA_DEFAULT, TARGET_DEFAULT, n_q, False), n_q, n_main) for p in POLICY_NAMES}
            boots = {p: hake_boot(s["pre_obs"], s["post_obs"], idx) for p, s in stats.items()}
            boots_exp = {p: hake_boot(s["pre_exp"], s["post_exp"], idx) for p, s in stats.items()}
            points = {p: hake_point(s["pre_obs"], s["post_obs"]) for p, s in stats.items()}
            points_exp = {p: hake_point(s["pre_exp"], s["post_exp"]) for p, s in stats.items()}
            order = sorted(points, key=lambda p: -points[p])
            order_exp = sorted(points_exp, key=lambda p: -points_exp[p])
            best = order[0]
            for policy in POLICY_NAMES:
                s = stats[policy]
                diffs = {ref: ci(boots[policy] - boots[ref]) for ref in ("staircase", "aleatoire", best)}
                per_bank = [
                    hake_point(s["pre_exp"][banks_of == k], s["post_exp"][banks_of == k])
                    > hake_point(stats["staircase"]["pre_exp"][banks_of == k], stats["staircase"]["post_exp"][banks_of == k])
                    for k in range(n_banks)
                ]
                pre_ok = s["pre_obs"] < 100
                rows.append(
                    {
                        "modele": model,
                        "politique": policy,
                        "N": n_q,
                        "eleves": n_main,
                        "pre_moyen": r4(s["pre_obs"].mean()),
                        "post_moyen": r4(s["post_obs"].mean()),
                        "gain_brut": r4(s["post_obs"].mean() - s["pre_obs"].mean()),
                        "hake": r4(points[policy]),
                        "hake_ic_bas": r4(ci(boots[policy])[0]),
                        "hake_ic_haut": r4(ci(boots[policy])[1]),
                        "hake_individuel_moyen": r4(np.mean((s["post_obs"] - s["pre_obs"])[pre_ok] / (100 - s["pre_obs"][pre_ok]))),
                        "hake_attendu": r4(points_exp[policy]),
                        "hake_attendu_ic_bas": r4(ci(boots_exp[policy])[0]),
                        "hake_attendu_ic_haut": r4(ci(boots_exp[policy])[1]),
                        "rang": order.index(policy) + 1,
                        "rang_attendu": order_exp.index(policy) + 1,
                        "ecart_vs_staircase_ic_bas": r4(diffs["staircase"][0]),
                        "ecart_vs_staircase_ic_haut": r4(diffs["staircase"][1]),
                        "ecart_vs_aleatoire_ic_bas": r4(diffs["aleatoire"][0]),
                        "ecart_vs_aleatoire_ic_haut": r4(diffs["aleatoire"][1]),
                        "ecart_vs_meilleur_ic_bas": r4(diffs[best][0]),
                        "ecart_vs_meilleur_ic_haut": r4(diffs[best][1]),
                        "groupe_de_tete": policy == best or diffs[best][1] >= 0,
                        "part_banques_devant_staircase": r4(np.mean(per_bank)) if policy != "staircase" else "",
                        "taux_reussite_entrainement": r4(np.nanmean(s["success"])),
                        "chapitres_travailles": r4(s["chapters"].mean()),
                    }
                )
    return rows


def sensitivity_rows(data: dict, n_sens: int, boot: Bootstrap, kind: str) -> list[dict]:
    """Sensibilité à la probabilité cible (kind='cible') ou au bruit d'annotation (kind='bruit')."""
    rows = []
    idx = boot.indices(n_sens)
    for model in LEARNING_MODELS:
        for n_q in SENS_LENGTHS:
            ref = series(data, cell_key(model, "staircase", SIGMA_DEFAULT, TARGET_DEFAULT, n_q, True), n_q, n_sens)
            ref_boot = hake_boot(ref["pre_obs"], ref["post_obs"], idx)
            if kind == "cible":
                variants = [("entrainement", SIGMA_DEFAULT, t) for t in TARGETS]
            else:
                variants = [(p, s, TARGET_DEFAULT) for s in NOISES for p in ("staircase", "curriculum", "cat_mesure", "entrainement")]
            for policy, sigma, target in variants:
                s = series(data, cell_key(model, policy, sigma, target, n_q, True), n_q, n_sens)
                b_obs = hake_boot(s["pre_obs"], s["post_obs"], idx)
                b_exp = hake_boot(s["pre_exp"], s["post_exp"], idx)
                row = {"modele": model, "politique": policy, "N": n_q, "eleves": n_sens}
                row |= {"cible": target} if kind == "cible" else {"bruit_b": sigma}
                row |= {
                    "hake": r4(hake_point(s["pre_obs"], s["post_obs"])),
                    "hake_ic_bas": r4(ci(b_obs)[0]),
                    "hake_ic_haut": r4(ci(b_obs)[1]),
                    "hake_attendu": r4(hake_point(s["pre_exp"], s["post_exp"])),
                    "hake_attendu_ic_bas": r4(ci(b_exp)[0]),
                    "hake_attendu_ic_haut": r4(ci(b_exp)[1]),
                    "ecart_vs_staircase_sigma05_ic_bas": r4(ci(b_obs - ref_boot)[0]),
                    "ecart_vs_staircase_sigma05_ic_haut": r4(ci(b_obs - ref_boot)[1]),
                    "taux_reussite_entrainement": r4(np.nanmean(s["success"])),
                }
                rows.append(row)
    return rows


def control_rows(data: dict, n_main: int, boot: Bootstrap) -> list[dict]:
    """Contrôles : aucun apprentissage (gain attendu nul) et N = 0 (test-retest)."""
    rows = []
    idx = boot.indices(n_main)
    cases = [("statique", "aleatoire", n) for n in (0,) + LENGTHS] + [(m, "aleatoire", 0) for m in LEARNING_MODELS]
    for model, policy, n_q in cases:
        s = series(data, (model, policy, SIGMA_DEFAULT, TARGET_DEFAULT, max(LENGTHS)), n_q, n_main)
        b = hake_boot(s["pre_obs"], s["post_obs"], idx)
        rows.append(
            {
                "modele": model,
                "politique": policy,
                "N": n_q,
                "eleves": n_main,
                "hake": r4(hake_point(s["pre_obs"], s["post_obs"])),
                "hake_ic_bas": r4(ci(b)[0]),
                "hake_ic_haut": r4(ci(b)[1]),
                "hake_attendu": r4(hake_point(s["pre_exp"], s["post_exp"])),
            }
        )
    return rows


def cat_rows(cat: dict, boot: Bootstrap) -> list[dict]:
    """CAT de mesure : questions pour SE <= 0,5, erreur et couverture quand le niveau bouge."""
    rows = []
    for (model, learning), r in sorted(cat.items(), key=lambda kv: (kv[0][0], not kv[0][1])):
        n = len(r["n_items"])
        reached = r["reached"].astype(bool)
        err_end = r["theta_hat"] - r["theta_end"]
        err_start = r["theta_hat"] - r["theta_start"]
        rows.append(
            {
                "modele": model,
                "apprentissage": "oui" if learning else "non (jumeau)",
                "sessions": n,
                "part_se_0_5_atteinte_en_40": r4(reached.mean()),
                "questions_mediane": float(np.median(r["n_items"][reached])) if reached.any() else "",
                "questions_moyenne": r4(r["n_items"][reached].mean()) if reached.any() else "",
                "derive_theta_moyenne": r4(np.mean(r["theta_end"] - r["theta_start"])),
                "biais_vs_theta_fin": r4(err_end.mean()),
                "rmse_vs_theta_fin": r4(np.sqrt(np.mean(err_end**2))),
                "couverture95_theta_fin": r4(np.mean(np.abs(err_end) <= 1.96 * r["sd"])),
                "rmse_vs_theta_debut": r4(np.sqrt(np.mean(err_start**2))),
                "couverture95_theta_debut": r4(np.mean(np.abs(err_start) <= 1.96 * r["sd"])),
                "se_moyenne_a_l_arret": r4(r["sd"].mean()),
            }
        )
    return rows


# --- Variante de la politique d'entraînement (option --variante)


def run_variant(n_students: int, seed: int, n_banks: int, workers: int) -> dict:
    """Matrice principale (sigma 0,5, cible 0,7) des six politiques, sur les deux types de banque."""
    tasks = []
    for kind in BANK_KINDS:
        for model in LEARNING_MODELS:
            for policy in VARIANT_POLICY_NAMES:
                for n_max in (LENGTHS if policy == "curriculum" else (max(LENGTHS),)):
                    key = (kind, model, policy, n_max)
                    for start in range(0, n_students, CHUNK):
                        tasks.append((COST[policy] * n_max, (key, start, min(start + CHUNK, n_students), seed, n_banks)))
    tasks.sort(key=lambda t: -t[0])
    store: dict[tuple, dict] = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for key, start, checkpoints, out in pool.map(run_variant_chunk, [t[1] for t in tasks]):
            store.setdefault(key, {"parts": [], "checkpoints": checkpoints})["parts"].append((start, out))
    merged = {}
    for key, value in store.items():
        parts = [out for _, out in sorted(value["parts"], key=lambda p: p[0])]
        merged[key] = {f: np.concatenate([p[f] for p in parts]) for f in parts[0]} | {"checkpoints": value["checkpoints"]}
    return merged


def variant_rows(data: dict, n_students: int, boot: Bootstrap, n_banks: int) -> list[dict]:
    """Gain de Hake des six politiques et écarts appariés de la variante, par banque, modèle et N.

    Règle de décision fixée avant l'expérience : dans une cellule, la variante
    gagne si l'IC 95 % apparié de (variante − entraînement) sur le gain observé
    est au-dessus de 0, perd s'il est en dessous, fait jeu égal sinon.
    """
    rows = []
    idx = boot.indices(n_students)
    banks_of = np.arange(n_students) % n_banks
    for kind in BANK_KINDS:
        for model in LEARNING_MODELS:
            for n_q in LENGTHS:
                stats = {}
                for p in VARIANT_POLICY_NAMES:
                    key = (kind, model, p, n_q if p == "curriculum" else max(LENGTHS))
                    stats[p] = series(data, key, n_q, n_students)
                boots = {p: hake_boot(s["pre_obs"], s["post_obs"], idx) for p, s in stats.items()}
                boots_exp = {p: hake_boot(s["pre_exp"], s["post_exp"], idx) for p, s in stats.items()}
                points = {p: hake_point(s["pre_obs"], s["post_obs"]) for p, s in stats.items()}
                points_exp = {p: hake_point(s["pre_exp"], s["post_exp"]) for p, s in stats.items()}
                order = sorted(points, key=lambda p: -points[p])
                order_exp = sorted(points_exp, key=lambda p: -points_exp[p])
                best = order[0]
                best_other = next(p for p in order if p != "entrainement_multi")
                for policy in VARIANT_POLICY_NAMES:
                    s = stats[policy]
                    d_best = ci(boots[policy] - boots[best])
                    row = {
                        "banque": kind,
                        "modele": model,
                        "politique": policy,
                        "N": n_q,
                        "eleves": n_students,
                        "hake": r4(points[policy]),
                        "hake_ic_bas": r4(ci(boots[policy])[0]),
                        "hake_ic_haut": r4(ci(boots[policy])[1]),
                        "hake_attendu": r4(points_exp[policy]),
                        "rang": order.index(policy) + 1,
                        "rang_attendu": order_exp.index(policy) + 1,
                        "groupe_de_tete": policy == best or d_best[1] >= 0,
                        "taux_reussite_entrainement": r4(np.nanmean(s["success"])),
                        "chapitres_travailles": r4(s["chapters"].mean()),
                    }
                    if policy == "entrainement_multi":
                        refs = {"entrainement": "entrainement", "staircase": "staircase", "aleatoire": "aleatoire",
                                "meilleure_autre": best_other}
                        for label, ref in refs.items():
                            low, high = ci(boots[policy] - boots[ref])
                            row[f"ecart_vs_{label}_ic_bas"], row[f"ecart_vs_{label}_ic_haut"] = r4(low), r4(high)
                        low, high = ci(boots_exp[policy] - boots_exp["entrainement"])
                        row["ecart_attendu_vs_entrainement_ic_bas"] = r4(low)
                        row["ecart_attendu_vs_entrainement_ic_haut"] = r4(high)
                        low, high = row["ecart_vs_entrainement_ic_bas"], row["ecart_vs_entrainement_ic_haut"]
                        row["verdict_vs_entrainement"] = "gagne" if low > 0 else ("perd" if high < 0 else "egalite")
                        row["meilleure_autre"] = best_other
                        row["part_banques_devant_entrainement"] = r4(np.mean([
                            hake_point(s["pre_exp"][banks_of == k], s["post_exp"][banks_of == k])
                            > hake_point(stats["entrainement"]["pre_exp"][banks_of == k],
                                         stats["entrainement"]["post_exp"][banks_of == k])
                            for k in range(n_banks)
                        ]))
                    rows.append(row)
    columns = list(dict.fromkeys(k for row in rows for k in row))
    return [{k: row.get(k, "") for k in columns} for row in rows]


def make_variant_figure(rows: list[dict], fig_dir: Path) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 4, figsize=(12.5, 7.0), sharey="row", facecolor=SURFACE)
    for r_i, kind in enumerate(BANK_KINDS):
        for ax, model in zip(axes[r_i], LEARNING_MODELS):
            _style(ax)
            cell = [r for r in rows if r["banque"] == kind and r["modele"] == model and r["N"] == 60]
            for i, policy in enumerate(VARIANT_POLICY_NAMES):
                r = next(x for x in cell if x["politique"] == policy)
                ax.errorbar(
                    i, r["hake"], yerr=[[r["hake"] - r["hake_ic_bas"]], [r["hake_ic_haut"] - r["hake"]]],
                    fmt=MARKERS[policy], color=COLORS[policy], markersize=8, elinewidth=2, capsize=0,
                    markeredgecolor=SURFACE, markeredgewidth=1.5,
                )
                ax.annotate(f"{r['hake']:.3f}", (i, r["hake_ic_haut"]), textcoords="offset points", xytext=(0, 4),
                            ha="center", fontsize=6.5, color=INK_2)
            ax.set_xticks(range(len(VARIANT_POLICY_NAMES)),
                          [LABELS[p].replace(" (0,7)", "") for p in VARIANT_POLICY_NAMES], rotation=35, ha="right",
                          fontsize=7)
            ax.set_title(MODEL_LABELS[model], fontsize=9, color=INK)
        axes[r_i][0].set_ylabel(f"Gain de Hake observé (N = 60)\n{BANK_LABELS[kind]}", fontsize=8, color=INK)
    fig.suptitle("Variante « 3 chapitres faibles » contre les cinq politiques (IC 95 %, 2000 élèves par cellule)",
                 fontsize=10, color=INK)
    fig.tight_layout()
    path = fig_dir / "simulation_variante.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


# --- Figures

COLORS = {  # palette catégorielle validée (ordre fixe), une couleur par politique
    "aleatoire": "#2a78d6",
    "staircase": "#eb6834",
    "curriculum": "#1baf7a",
    "cat_mesure": "#eda100",
    "entrainement": "#e87ba4",
    "entrainement_multi": "#7a5bc7",
}
MARKERS = {"aleatoire": "o", "staircase": "s", "curriculum": "D", "cat_mesure": "^", "entrainement": "v",
           "entrainement_multi": "P"}
LABELS = {
    "aleatoire": "aléatoire",
    "staircase": "staircase",
    "curriculum": "curriculum",
    "cat_mesure": "CAT de mesure",
    "entrainement": "entraînement (0,7)",
    "entrainement_multi": "entr. 3 chapitres (0,7)",
}
BANK_LABELS = {"synthetique": "banque synthétique (≈ 8 questions d'entr./chapitre)",
               "reelle": "banque de forme réelle (maths, 16 chapitres)"}
MODEL_LABELS = {
    "derive_succes": "Dérive IRT (succès)",
    "derive_feedback": "Dérive IRT (+ correction)",
    "bkt": "BKT par chapitre",
    "pfa": "PFA",
}
INK, INK_2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"


def _style(ax) -> None:
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=8)
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def make_figures(rem: list[dict], cible: list[dict], fig_dir: Path) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir.mkdir(parents=True, exist_ok=True)
    paths = []

    # 1. Matrice robuste à N = 60 : un panneau par modèle, point + IC 95 %.
    fig, axes = plt.subplots(1, 4, figsize=(12, 3.6), sharey=True, facecolor=SURFACE)
    for ax, model in zip(axes, LEARNING_MODELS):
        _style(ax)
        rows = [r for r in rem if r["modele"] == model and r["N"] == 60]
        for i, policy in enumerate(POLICY_NAMES):
            r = next(x for x in rows if x["politique"] == policy)
            ax.errorbar(
                i, r["hake"], yerr=[[r["hake"] - r["hake_ic_bas"]], [r["hake_ic_haut"] - r["hake"]]],
                fmt=MARKERS[policy], color=COLORS[policy], markersize=8, elinewidth=2, capsize=0,
                markeredgecolor=SURFACE, markeredgewidth=1.5,
            )
            ax.annotate(f"{r['hake']:.3f}", (i, r["hake_ic_haut"]), textcoords="offset points", xytext=(0, 4),
                        ha="center", fontsize=7, color=INK_2)
        ax.set_xticks(range(len(POLICY_NAMES)), [LABELS[p].replace(" (0,7)", "") for p in POLICY_NAMES], rotation=35, ha="right")
        ax.set_title(MODEL_LABELS[model], fontsize=9, color=INK)
    axes[0].set_ylabel("Gain de Hake observé (N = 60)", fontsize=9, color=INK)
    fig.suptitle("Gain de Hake par politique, sous quatre modèles d'apprentissage (IC 95 %, 2000 élèves)", fontsize=10, color=INK)
    fig.tight_layout()
    paths.append(fig_dir / "simulation_rem.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)

    # 2. Gain selon N : une ligne par politique, un panneau par modèle.
    fig, axes = plt.subplots(1, 4, figsize=(12, 3.6), sharey=True, facecolor=SURFACE)
    for ax, model in zip(axes, LEARNING_MODELS):
        _style(ax)
        for policy in POLICY_NAMES:
            rows = sorted((r for r in rem if r["modele"] == model and r["politique"] == policy), key=lambda r: r["N"])
            xs = [0] + [r["N"] for r in rows]
            ys = [0.0] + [r["hake_attendu"] for r in rows]
            ax.plot(xs, ys, color=COLORS[policy], linewidth=2, marker=MARKERS[policy], markersize=6,
                    markeredgecolor=SURFACE, label=LABELS[policy])
        ax.set_xticks([0, 20, 40, 60])
        ax.set_xlabel("Questions d'entraînement N", fontsize=8, color=INK_2)
        ax.set_title(MODEL_LABELS[model], fontsize=9, color=INK)
    axes[0].set_ylabel("Gain de Hake attendu (sans bruit de test)", fontsize=9, color=INK)
    axes[-1].legend(fontsize=7, frameon=False, loc="upper left")
    fig.suptitle("Gain selon la durée d'entraînement (score attendu, 2000 élèves)", fontsize=10, color=INK)
    fig.tight_layout()
    paths.append(fig_dir / "simulation_n_questions.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)

    # 3. Sensibilité à la probabilité cible (N = 40), avec staircase et aléatoire en repère.
    fig, axes = plt.subplots(1, 4, figsize=(12, 3.4), sharey=True, facecolor=SURFACE)
    for ax, model in zip(axes, LEARNING_MODELS):
        _style(ax)
        rows = sorted((r for r in cible if r["modele"] == model and r["N"] == 40), key=lambda r: r["cible"])
        xs = [r["cible"] for r in rows]
        ax.fill_between(xs, [r["hake_attendu_ic_bas"] for r in rows], [r["hake_attendu_ic_haut"] for r in rows],
                        color=COLORS["entrainement"], alpha=0.2, linewidth=0)
        ax.plot(xs, [r["hake_attendu"] for r in rows], color=COLORS["entrainement"], linewidth=2,
                marker=MARKERS["entrainement"], markersize=6, markeredgecolor=SURFACE, label="entraînement")
        for ref in ("staircase", "aleatoire"):
            r = next(x for x in rem if x["modele"] == model and x["politique"] == ref and x["N"] == 40)
            ax.axhline(r["hake_attendu"], color=COLORS[ref], linewidth=1.5, linestyle="--")
            left = ref == "aleatoire"  # étiquettes aux deux bouts pour ne jamais se chevaucher
            ax.annotate(LABELS[ref], (xs[0] if left else xs[-1], r["hake_attendu"]), textcoords="offset points",
                        xytext=(2 if left else -2, 3), ha="left" if left else "right", fontsize=7, color=INK_2)
        ax.set_xticks(xs)
        ax.set_xlabel("Probabilité de réussite visée", fontsize=8, color=INK_2)
        ax.set_title(MODEL_LABELS[model], fontsize=9, color=INK)
    axes[0].set_ylabel("Gain de Hake attendu (N = 40)", fontsize=9, color=INK)
    fig.suptitle("Sensibilité de la politique d'entraînement à sa probabilité cible (IC 95 %)", fontsize=10, color=INK)
    fig.tight_layout()
    paths.append(fig_dir / "simulation_cible.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--students", type=int, default=2000, help="élèves par cellule de la matrice principale")
    parser.add_argument("--sens-students", type=int, default=1000, help="élèves par cellule de sensibilité")
    parser.add_argument("--cat-students", type=int, default=2000, help="sessions par cellule de l'étude d'arrêt")
    parser.add_argument("--banks", type=int, default=20, help="banques synthétiques (élève i -> banque i mod k)")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--boot", type=int, default=1000, help="rééchantillonnages bootstrap")
    parser.add_argument("--workers", type=int, default=max(1, min(12, (os.cpu_count() or 2) - 2)))
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--fig-dir", type=Path, default=Path("../../docs/figures"))
    parser.add_argument("--no-figures", action="store_true")
    parser.add_argument(
        "--diagnostic",
        action="store_true",
        help="exécute seulement le diagnostic de la cible d'entraînement (apprentissage_diagnostic.csv)",
    )
    parser.add_argument(
        "--variante",
        action="store_true",
        help="exécute seulement la matrice de la variante 3 chapitres, banques synthétique et de forme réelle "
        "(apprentissage_variante.csv, simulation_variante.png)",
    )
    args = parser.parse_args()
    if args.variante:
        started = time.perf_counter()
        data = run_variant(args.students, args.seed, args.banks, args.workers)
        rows = variant_rows(data, args.students, Bootstrap(args.boot, args.seed), args.banks)
        args.out.mkdir(parents=True, exist_ok=True)
        write_csv(args.out / "apprentissage_variante.csv", rows)
        if not args.no_figures:
            print(f"figure : {make_variant_figure(rows, args.fig_dir)}")
        print(f"variante : {time.perf_counter() - started:.0f} s, {args.workers} processus ; "
              f"{args.out}/apprentissage_variante.csv")
        return
    if args.diagnostic:
        args.out.mkdir(parents=True, exist_ok=True)
        write_csv(args.out / "apprentissage_diagnostic.csv", run_diagnostic(150, args.seed, args.banks, args.workers))
        print(f"diagnostic écrit dans {args.out}/apprentissage_diagnostic.csv")
        return
    if args.sens_students > args.students:
        parser.error("--sens-students doit être <= --students (les cellules de référence sont partagées)")

    started = time.perf_counter()
    data, cat = run_all(args.students, args.sens_students, args.cat_students, args.seed, args.banks, args.workers)
    simulated = time.perf_counter() - started

    boot = Bootstrap(args.boot, args.seed)
    rem = rem_rows(data, args.students, boot, args.banks)
    cible = sensitivity_rows(data, args.sens_students, boot, "cible")
    bruit = sensitivity_rows(data, args.sens_students, boot, "bruit")
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "apprentissage_rem.csv", rem)
    write_csv(args.out / "apprentissage_cible.csv", cible)
    write_csv(args.out / "apprentissage_bruit.csv", bruit)
    write_csv(args.out / "apprentissage_controle.csv", control_rows(data, args.students, boot))
    write_csv(args.out / "apprentissage_arret.csv", cat_rows(cat, boot))
    if not args.no_figures:
        for path in make_figures(rem, cible, args.fig_dir):
            print(f"figure : {path}")
    total = time.perf_counter() - started
    print(f"simulation {simulated:.0f} s, total {total:.0f} s, {args.workers} processus ; CSV dans {args.out}/")


if __name__ == "__main__":
    main()
