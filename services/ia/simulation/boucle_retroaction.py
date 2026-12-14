"""Boucle de rétroaction humain + données : preuve par simulation.

Deux expériences, décrites dans docs/boucle_retroaction.md.

(a) Calibration. Les difficultés annotées sont bruitées (b + sigma z, sigma = 0,5
    ou 1). Des sessions adaptatives (CAT de 20 questions, top_k = 3) sont
    passées avec les difficultés COURANTES ; après 50, 200, 1 000 et 5 000
    sessions cumulées, on recalibre toutes les difficultés sur toutes les
    réponses, avec la méthode de calibrer.py / POST /calibration :
    calibrate_rasch (EM marginal, c fixé), a priori centré sur l'annotation,
    écart-type 1, une ligne par candidat. On mesure l'erreur des difficultés,
    l'erreur du niveau estimé chez de nouveaux candidats et le gain de Hake de
    la politique d'entraînement par défaut (protocole de apprentissage.py).

(b) Validation active. Banque simulée calquée sur la vraie (une question
    simulée par question autonome de data/questions : confiance d'extraction,
    provenance de la réponse, type, difficulté annotée). On injecte 8 % de
    clés fausses, plus fréquentes quand la confiance d'extraction est basse et
    quand la réponse vient du modèle ; une clé fausse déclenche plus souvent le
    signal « désaccord avec le corrigé publié ». On compare le nombre d'erreurs
    trouvées selon le nombre de relectures humaines pour quatre ordres : la
    priorité de l'API (Question.priorite_validation, recopiée à l'identique),
    l'ordre aléatoire, l'ordre « inadéquation » (corrélation point-bisériale
    entre la réponse notée et le niveau estimé sur les autres questions ; une
    clé fausse donne une discrimination négative) et la combinaison des deux.

Usage, depuis services/ia :
    python -m simulation.boucle_retroaction            # a puis b, ≈ 10 min
    python -m simulation.boucle_retroaction --partie b

Graine 2026 ; chaque réplication a ses propres flux : les résultats ne dépendent
pas du nombre de processus.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np

from irt_engine import ItemBank, calibrate_rasch, estimate_eap, probability, select_max_information

from .apprentissage import GUESS, MODELS, QUESTIONS_DIR, make_bank, make_policies, simulate_student

SEED = 2026
STAGES = (0, 50, 200, 1000, 5000)  # sessions cumulées avant recalibration
SIGMAS = (0.5, 1.0)
REPLICATIONS = 5
SESSION_LENGTH = 20
FRESH_TAKERS = 1000
HAKE_STUDENTS = 1000
HAKE_N = 40
# Politique d'entraînement par défaut de l'API (« entrainement » -> app/politiques.select_training_multi).
TRAINING_POLICY = "entrainement_multi"
LEARNING_MODELS = ("derive_succes", "derive_feedback", "bkt", "pfa")
B_PRIOR_SD = 1.0  # défaut de POST /calibration, utilisé par calibrer.py

ERROR_RATE = 0.08
STRENGTHS = (0.0, 1.0, 2.0)  # lien entre clé fausse et signaux : aucun, modéré, fort
RESPONSES_PER_ITEM = (10, 30, 100)
VALIDATION_REPS = 20
REVIEW_POINTS = (100, 200, 400)
ORDERS = ("priorite", "aleatoire", "inadequation", "combine")
# Part des questions autonomes dont le chapitre suggéré diffère du chapitre retenu,
# mesurée dans backend/db.sqlite3 le 2026-11-26 (438 / 1 569). Ce signal entre dans
# la priorité mais n'est pas lié aux clés fausses dans la simulation.
CHAPTER_MISMATCH_RATE = 438 / 1569
DIFFICULTE_VERS_B = {1: -2.0, 2: -1.0, 3: 0.0, 4: 1.0, 5: 2.0}  # calibrer.py


def _rng(*key: int) -> np.random.Generator:
    return np.random.default_rng([SEED, *key])


# ---------------------------------------------------------------------------
# (a) Calibration
# ---------------------------------------------------------------------------


def engine_bank(b: np.ndarray) -> ItemBank:
    n = len(b)
    return ItemBank(a=np.ones(n), b=np.asarray(b, float), c=np.full(n, GUESS), chapter=np.zeros(n, dtype=np.int64))


def cat_session(theta: float, b_true: np.ndarray, bank: ItemBank, rng: np.random.Generator,
                length: int = SESSION_LENGTH) -> tuple[list[int], list[float], float]:
    """CAT de mesure à longueur fixe sur les difficultés courantes ; réponses tirées des vraies."""
    items: list[int] = []
    responses: list[float] = []
    theta_hat = 0.0
    for _ in range(length):
        item = select_max_information(bank, items, theta_hat, rng, top_k=3)
        p = float(probability(theta, 1.0, b_true[item], GUESS))
        items.append(item)
        responses.append(1.0 if rng.random() < p else 0.0)
        theta_hat = estimate_eap(bank, items, responses).theta
    return items, responses, theta_hat


def theta_rmse(b_true: np.ndarray, b_used: np.ndarray, rep: int) -> float:
    """Erreur du niveau estimé (CAT de 20 questions) chez de nouveaux candidats, mêmes candidats à chaque étape."""
    bank = engine_bank(b_used)
    errors = []
    for i in range(FRESH_TAKERS):
        rng = _rng(9200, rep, i)
        theta = float(rng.normal())
        errors.append(cat_session(theta, b_true, bank, rng)[2] - theta)
    return float(np.sqrt(np.mean(np.square(errors))))


def calibration_loop(task: tuple[float, int]) -> dict:
    """Une réplication de la boucle pour un niveau de bruit : difficultés et métriques à chaque étape."""
    sigma, rep = task
    bank = make_bank(_rng(9100, rep))
    b_true = bank.b
    annotated = bank.b + sigma * bank.z
    b_cur = annotated.copy()
    rows: list[np.ndarray] = []
    out = {"sigma": sigma, "rep": rep, "b_true": b_true, "stages": []}
    session = 0
    rng = _rng(9300, int(sigma * 10), rep)
    for stage in STAGES:
        current = engine_bank(b_cur)
        while session < stage:
            theta = float(rng.normal())
            items, responses, _ = cat_session(theta, b_true, current, rng)
            row = np.full(len(b_true), np.nan)
            row[items] = responses
            rows.append(row)
            session += 1
        confidence = np.zeros(len(b_true))
        if rows:
            res = calibrate_rasch(np.vstack(rows), c=np.full(len(b_true), GUESS), b_prior_mean=annotated,
                                  b_prior_sd=B_PRIOR_SD)
            b_cur, confidence = res.b, res.confidence
        exposed = np.sum(~np.isnan(np.vstack(rows)), axis=0) if rows else np.zeros(len(b_true))
        out["stages"].append({
            "sessions": stage,
            "b_hat": b_cur.copy(),
            "rmse_b": float(np.sqrt(np.mean((b_cur - b_true) ** 2))),
            "rmse_b_exposees": float(np.sqrt(np.mean((b_cur - b_true)[exposed >= 20] ** 2))) if np.any(exposed >= 20) else np.nan,
            "part_exposees_20": float(np.mean(exposed >= 20)),
            "reponses_par_question": float(exposed.mean()),
            "confiance_moyenne": float(confidence.mean()),
            "rmse_theta": theta_rmse(b_true, b_cur, rep),
        })
    out["rmse_theta_oracle"] = theta_rmse(b_true, b_true, rep)
    return out


def hake_chunk(task: tuple) -> tuple:
    """Gain de Hake (pré, post) de la politique d'entraînement avec des difficultés données, par réplication."""
    label, model_name, b_hats, start, stop = task
    policy = make_policies()[TRAINING_POLICY]
    banks = [make_bank(_rng(9100, rep)) for rep in range(REPLICATIONS)]
    pre_obs, post_obs, pre_exp, post_exp = [], [], [], []
    for index in range(start, stop):
        rep = index % REPLICATIONS
        bank = replace(banks[rep], z=b_hats[rep] - banks[rep].b)  # difficultés vues = b_hat (sigma = 1)
        r = simulate_student(MODELS[model_name], policy, bank, 1.0, index, SEED, (0, HAKE_N),
                             pre_form_a=(index // REPLICATIONS) % 2 == 0)
        pre_obs.append(r.pre_obs), post_obs.append(r.post_obs[HAKE_N])
        pre_exp.append(r.pre_exp), post_exp.append(r.post_exp[HAKE_N])
    return label, model_name, start, np.array([pre_obs, post_obs, pre_exp, post_exp])


def _hake(pre: np.ndarray, post: np.ndarray, idx: np.ndarray) -> np.ndarray:
    m = pre[idx].mean(axis=-1)
    return (post[idx].mean(axis=-1) - m) / (100.0 - m)


def run_calibration(workers: int) -> tuple[list[dict], dict]:
    with ProcessPoolExecutor(max_workers=min(workers, 6)) as pool:  # EM : ≈ 0,7 Go par processus à 5 000 sessions
        loops = list(pool.map(calibration_loop, [(s, r) for s in SIGMAS for r in range(REPLICATIONS)]))

    configs: dict[str, list[np.ndarray]] = {"oracle": [lp["b_true"] for lp in loops if lp["sigma"] == SIGMAS[0]]}
    for sigma in SIGMAS:
        mine = sorted((lp for lp in loops if lp["sigma"] == sigma), key=lambda lp: lp["rep"])
        for j, stage in enumerate(STAGES):
            configs[f"{sigma}:{stage}"] = [lp["stages"][j]["b_hat"] for lp in mine]
    chunk = 125
    tasks = [(label, m, b_hats, s, min(s + chunk, HAKE_STUDENTS))
             for label, b_hats in configs.items() for m in LEARNING_MODELS for s in range(0, HAKE_STUDENTS, chunk)]
    parts: dict[tuple, list] = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for label, model, start, arr in pool.map(hake_chunk, tasks):
            parts.setdefault((label, model), []).append((start, arr))
    hake = {k: np.concatenate([a for _, a in sorted(v, key=lambda p: p[0])], axis=1) for k, v in parts.items()}

    idx = np.random.default_rng([SEED, 1]).integers(0, HAKE_STUDENTS, size=(1000, HAKE_STUDENTS))
    rows = []
    for sigma in SIGMAS:
        mine = [lp for lp in loops if lp["sigma"] == sigma]
        for j, stage in enumerate(STAGES):
            st = [lp["stages"][j] for lp in mine]
            row = {"bruit_sigma": sigma, "sessions": stage, "replications": len(st)}
            for f in ("rmse_b", "rmse_b_exposees", "part_exposees_20", "reponses_par_question", "confiance_moyenne",
                      "rmse_theta"):
                vals = np.array([s[f] for s in st])
                row[f] = round(float(np.nanmean(vals)), 4)
                if f in ("rmse_b", "rmse_theta"):
                    row[f + "_min"], row[f + "_max"] = round(float(vals.min()), 4), round(float(vals.max()), 4)
            row["rmse_theta_oracle"] = round(float(np.mean([lp["rmse_theta_oracle"] for lp in mine])), 4)
            for m in LEARNING_MODELS:
                a = hake[(f"{sigma}:{stage}", m)]
                a0 = hake[(f"{sigma}:0", m)]
                o = hake[("oracle", m)]
                boot, boot0, boot_o = _hake(a[2], a[3], idx), _hake(a0[2], a0[3], idx), _hake(o[2], o[3], idx)
                row[f"hake_{m}"] = round(float((a[3].mean() - a[2].mean()) / (100 - a[2].mean())), 4)
                row[f"hake_{m}_obs"] = round(float((a[1].mean() - a[0].mean()) / (100 - a[0].mean())), 4)
                row[f"hake_{m}_vs_0_ic_bas"], row[f"hake_{m}_vs_0_ic_haut"] = (
                    round(float(v), 4) for v in np.percentile(boot - boot0, [2.5, 97.5]))
                row[f"hake_{m}_vs_oracle_ic_bas"], row[f"hake_{m}_vs_oracle_ic_haut"] = (
                    round(float(v), 4) for v in np.percentile(boot - boot_o, [2.5, 97.5]))
                row[f"hake_{m}_oracle"] = round(float((o[3].mean() - o[2].mean()) / (100 - o[2].mean())), 4)
            rows.append(row)
    return rows, {"loops": loops}


# ---------------------------------------------------------------------------
# (b) Validation active
# ---------------------------------------------------------------------------


def real_covariates(directory: Path = QUESTIONS_DIR) -> dict[str, np.ndarray]:
    """Covariables des questions autonomes réelles (toutes matières), lues dans data/questions."""
    conf, modele, qcm, level = [], [], [], []
    for path in sorted(directory.glob("**/*.json")):
        for q in json.loads(path.read_text(encoding="utf-8")).get("questions", []):
            if q.get("depend_de"):
                continue
            conf.append(np.nan if q.get("confiance_extraction") is None else float(q["confiance_extraction"]))
            modele.append(q.get("provenance_reponse") == "modele")
            qcm.append(q.get("type") != "reponse_courte")
            level.append(int(q.get("difficulte_estimee") or 3))
    return {"conf": np.array(conf), "modele": np.array(modele), "qcm": np.array(qcm), "level": np.array(level)}


def priorite_validation(conf: np.ndarray, desaccord_corrige: np.ndarray, chapitre_different: np.ndarray,
                        modele: np.ndarray, desaccord_verification: np.ndarray) -> np.ndarray:
    """Recopie vectorisée de Question.priorite_validation (backend/banque/models.py) : plus bas = plus tôt."""
    score = np.minimum(np.where(np.isnan(conf), 0.5, conf), 1.0)
    score = score - 1.0 * desaccord_corrige
    score = score - 0.3 * chapitre_different
    score = score - 0.1 * modele
    score = score - 0.8 * desaccord_verification
    return score


def error_logit(cov: dict[str, np.ndarray], strength: float) -> np.ndarray:
    """Part du logit de « clé fausse » portée par les signaux (s = 0 : erreurs indépendantes)."""
    conf = np.where(np.isnan(cov["conf"]), 0.5, cov["conf"])
    return strength * (4.0 * (0.9 - conf) + 0.7 * cov["modele"])


def inject_errors(cov: dict[str, np.ndarray], strength: float, rng: np.random.Generator) -> np.ndarray:
    """Clés fausses : P = logistique(alpha + signal), alpha tel que la moyenne vaille ERROR_RATE."""
    lin = error_logit(cov, strength)
    lo, hi = -10.0, 5.0
    for _ in range(60):
        alpha = 0.5 * (lo + hi)
        lo, hi = (alpha, hi) if np.mean(1 / (1 + np.exp(-(alpha + lin)))) < ERROR_RATE else (lo, alpha)
    return rng.random(lin.size) < 1 / (1 + np.exp(-(0.5 * (lo + hi) + lin)))


def disagreement_flag(cov: dict[str, np.ndarray], wrong: np.ndarray, strength: float,
                      rng: np.random.Generator) -> np.ndarray:
    """Signal « le corrigé publié diffère de la réponse du modèle » (reponse_corrige non vide).

    N'existe que pour les réponses issues du modèle. Faux positifs : 5 % ;
    sensibilité 5 % + 22,5 % par point de force (50 % pour s = 2). Avec s = 1
    ou 2, on obtient 80 à 105 signaux pour 1 145 réponses du modèle, contre 84
    dans la vraie banque.
    """
    p = np.where(wrong, 0.05 + 0.225 * strength, 0.05)
    return cov["modele"] & (rng.random(wrong.size) < p)


def simulate_responses(cov: dict[str, np.ndarray], wrong: np.ndarray, per_item: int,
                       rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Sessions de 20 questions tirées au hasard (entraînement) ; renvoie (questions, notes, theta) par session.

    Modèle vrai : Rasch, c = 0,25 (QCM) ou 0 (réponse courte), b = difficulté
    annotée + N(0 ; 0,5). Clé fausse : la réponse est notée juste si l'élève
    donne la mauvaise réponse enregistrée, soit (1 − P) × 1/3 pour un QCM
    (distracteur choisi au hasard) et (1 − P) × 0,15 pour une réponse courte
    (erreur fréquente). Ces probabilités décroissent avec le niveau.
    """
    n = wrong.size
    b_true = np.vectorize(DIFFICULTE_VERS_B.get)(cov["level"]) + rng.normal(0.0, 0.5, n)
    c = np.where(cov["qcm"], GUESS, 0.0)
    n_sessions = per_item * n // SESSION_LENGTH
    theta = rng.normal(size=n_sessions)
    items = np.array([rng.choice(n, SESSION_LENGTH, replace=False) for _ in range(n_sessions)])
    p = c[items] + (1 - c[items]) / (1 + np.exp(-(theta[:, None] - b_true[items])))
    p = np.where(wrong[items], (1 - p) * np.where(cov["qcm"][items], 1 / 3, 0.15), p)
    return items, (rng.random(items.shape) < p).astype(float), theta


def point_biserial(cov: dict[str, np.ndarray], items: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Corrélation entre la note d'une question et le niveau EAP estimé sur les AUTRES questions de la session.

    Le niveau utilise les difficultés annotées (avant calibration), comme le
    moteur ; un a priori N(0 ; 1) et la grille de estimate_eap.
    """
    grid = np.linspace(-4.0, 4.0, 81)
    b_ann = np.vectorize(DIFFICULTE_VERS_B.get)(cov["level"])
    c = np.where(cov["qcm"], GUESS, 0.0)
    p = probability(grid[None, None, :], 1.0, b_ann[items][..., None], c[items][..., None])
    ll = x[..., None] * np.log(p) + (1 - x[..., None]) * np.log1p(-p)
    loo = ll.sum(axis=1, keepdims=True) - ll - 0.5 * grid**2
    w = np.exp(loo - loo.max(axis=-1, keepdims=True))
    theta_loo = (w * grid).sum(-1) / w.sum(-1)

    n_items = len(b_ann)
    flat_i, flat_x, flat_t = items.ravel(), x.ravel(), theta_loo.ravel()
    s = lambda v: np.bincount(flat_i, weights=v, minlength=n_items)  # noqa: E731
    n, sx, st, sxt, sxx, stt = s(np.ones_like(flat_x)), s(flat_x), s(flat_t), s(flat_x * flat_t), s(flat_x**2), s(flat_t**2)
    den = np.sqrt(np.clip(n * sxx - sx**2, 0, None) * np.clip(n * stt - st**2, 0, None))
    with np.errstate(invalid="ignore", divide="ignore"):
        r = (n * sxt - sx * st) / den
    return np.where((n >= 3) & (den > 0), r, 0.0)


def review_orders(score: np.ndarray, misfit: np.ndarray, rng: np.random.Generator) -> dict[str, np.ndarray]:
    """Ordres de relecture (ascendant) ; les égalités sont départagées au hasard.

    « combine » additionne les deux scores standardisés, à poids égaux (non
    réglés) : la priorité a priori et la discrimination observée.
    """
    tie = rng.random(score.size)
    z = lambda v: (v - v.mean()) / (v.std() or 1.0)  # noqa: E731
    return {
        "priorite": np.lexsort((tie, score)),
        "aleatoire": rng.permutation(score.size),
        "inadequation": np.lexsort((tie, misfit)),
        "combine": np.lexsort((tie, z(score) + z(misfit))),
    }


def validation_run(task: tuple[float, int, int]) -> dict:
    strength, per_item, rep = task
    cov = real_covariates()
    rng = _rng(9400, int(strength * 10), rep)
    wrong = inject_errors(cov, strength, rng)
    flag = disagreement_flag(cov, wrong, strength, rng)
    mismatch = rng.random(wrong.size) < CHAPTER_MISMATCH_RATE
    score = priorite_validation(cov["conf"], flag, mismatch, cov["modele"], np.zeros(wrong.size, dtype=bool))
    items, x, _ = simulate_responses(cov, wrong, per_item, _rng(9500, per_item, rep))
    misfit = point_biserial(cov, items, x)
    orders = review_orders(score, misfit, rng)
    curves = {name: np.concatenate([[0], np.cumsum(wrong[order])]) / max(wrong.sum(), 1) for name, order in orders.items()}
    return {"strength": strength, "per_item": per_item, "rep": rep, "errors": int(wrong.sum()), "flags": int(flag.sum()),
            "curves": curves, "r_wrong": float(np.mean(misfit[wrong])), "r_right": float(np.mean(misfit[~wrong]))}


def run_validation(workers: int) -> tuple[list[dict], list[dict]]:
    tasks = [(s, r, k) for s in STRENGTHS for r in RESPONSES_PER_ITEM for k in range(VALIDATION_REPS)]
    with ProcessPoolExecutor(max_workers=min(workers, 4)) as pool:  # ≈ 0,6 Go par processus à 100 réponses
        runs = list(pool.map(validation_run, tasks))
    rows = []
    for s in STRENGTHS:
        for r in RESPONSES_PER_ITEM:
            mine = [run for run in runs if run["strength"] == s and run["per_item"] == r]
            for order in ORDERS:
                curves = np.array([run["curves"][order] for run in mine])
                row = {"force_lien_signaux": s, "reponses_par_question": r, "ordre": order, "replications": len(mine),
                       "erreurs_moyennes": round(float(np.mean([m["errors"] for m in mine])), 1),
                       "signaux_desaccord_moyens": round(float(np.mean([m["flags"] for m in mine])), 1),
                       "r_point_biserial_cles_fausses": round(float(np.mean([m["r_wrong"] for m in mine])), 3),
                       "r_point_biserial_cles_justes": round(float(np.mean([m["r_right"] for m in mine])), 3)}
                for k in REVIEW_POINTS:
                    vals = curves[:, k]
                    row[f"trouvees_apres_{k}"] = round(float(vals.mean()), 4)
                    row[f"trouvees_apres_{k}_p2_5"] = round(float(np.percentile(vals, 2.5)), 4)
                    row[f"trouvees_apres_{k}_p97_5"] = round(float(np.percentile(vals, 97.5)), 4)
                for share in (0.5, 0.8):
                    needed = [int(np.argmax(c >= share)) for c in curves]
                    row[f"relectures_pour_{int(share * 100)}pct"] = round(float(np.mean(needed)), 1)
                rows.append(row)
    curves = []
    for s in STRENGTHS:
        for r in RESPONSES_PER_ITEM:
            mine = [run for run in runs if run["strength"] == s and run["per_item"] == r]
            for order in ORDERS:
                c = np.array([run["curves"][order] for run in mine])
                curves.append({"s": s, "r": r, "ordre": order, "moyenne": c.mean(0),
                               "bas": np.percentile(c, 2.5, axis=0), "haut": np.percentile(c, 97.5, axis=0)})
    return rows, curves


# ---------------------------------------------------------------------------
# Sorties
# ---------------------------------------------------------------------------

INK, INK_2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
SIGMA_COLORS = {0.5: "#2a78d6", 1.0: "#eb6834"}
ORDER_COLORS = {"priorite": "#2a78d6", "aleatoire": "#52514e", "inadequation": "#1baf7a", "combine": "#eda100"}
ORDER_LABELS = {"priorite": "priorité de l'API", "aleatoire": "aléatoire", "inadequation": "inadéquation (données)",
                "combine": "priorité + inadéquation"}
ORDER_STYLES = {"priorite": "-", "aleatoire": ":", "inadequation": "--", "combine": "-."}
MODEL_LABELS = {"derive_succes": "dérive (succès)", "derive_feedback": "dérive (+ correction)", "bkt": "BKT",
                "pfa": "PFA"}


def _style(ax) -> None:
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=8)
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def figure_calibration(rows: list[dict], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    xs = np.arange(len(STAGES))
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.6), facecolor=SURFACE)
    for ax in axes:
        _style(ax)
        ax.set_xticks(xs, [f"{s:,}".replace(",", " ") for s in STAGES])
        ax.set_xlabel("Sessions de réponses accumulées", fontsize=8, color=INK_2)
    for sigma in SIGMAS:
        mine = [r for r in rows if r["bruit_sigma"] == sigma]
        col, lab = SIGMA_COLORS[sigma], f"annotation σ = {sigma:.1f}".replace(".", ",")
        for ax, f in zip(axes[:2], ("rmse_b", "rmse_theta")):
            ax.fill_between(xs, [r[f + "_min"] for r in mine], [r[f + "_max"] for r in mine], color=col, alpha=0.18,
                            linewidth=0)
            ax.plot(xs, [r[f] for r in mine], color=col, linewidth=2, marker="o", markersize=6,
                    markeredgecolor=SURFACE, label=lab)
        mean_h = [np.mean([r[f"hake_{m}"] for m in LEARNING_MODELS]) for r in mine]
        axes[2].plot(xs, mean_h, color=col, linewidth=2, marker="o", markersize=6, markeredgecolor=SURFACE, label=lab)
    oracle_t = np.mean([r["rmse_theta_oracle"] for r in rows])
    axes[1].axhline(oracle_t, color=INK_2, linestyle="--", linewidth=1.2)
    axes[1].annotate("difficultés vraies", (xs[-1], oracle_t), textcoords="offset points", xytext=(-2, 4), ha="right",
                     fontsize=7, color=INK_2)
    oracle_h = np.mean([rows[0][f"hake_{m}_oracle"] for m in LEARNING_MODELS])
    axes[2].axhline(oracle_h, color=INK_2, linestyle="--", linewidth=1.2)
    axes[2].annotate("difficultés vraies", (xs[-1], oracle_h), textcoords="offset points", xytext=(-2, 4), ha="right",
                     fontsize=7, color=INK_2)
    axes[0].set_ylabel("RMSE des difficultés (logit)", fontsize=9, color=INK)
    axes[1].set_ylabel("RMSE du niveau, CAT de 20 questions", fontsize=9, color=INK)
    axes[2].set_ylabel(f"Gain de Hake attendu (N = {HAKE_N}),\nmoyenne des 4 modèles", fontsize=9, color=INK)
    axes[0].set_title("Erreur des difficultés", fontsize=9, color=INK)
    axes[1].set_title("Erreur du niveau, nouveaux candidats", fontsize=9, color=INK)
    axes[2].set_title("Politique d'entraînement", fontsize=9, color=INK)
    axes[0].legend(fontsize=7, frameon=False)
    fig.suptitle("Recalibration à partir des réponses (banque de 140 questions, 5 réplications, bande = min–max)",
                 fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def figure_validation(curves: list[dict], n_items: int, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    k_max = 600
    xs = np.arange(k_max + 1)
    panels = [(1.0, r) for r in RESPONSES_PER_ITEM] + [(s, 30) for s in STRENGTHS]
    fig, axes = plt.subplots(2, 3, figsize=(12, 6.6), sharey=True, facecolor=SURFACE)
    for ax, (s, r) in zip(axes.ravel(), panels):
        _style(ax)
        for order in ORDERS:
            c = next(x for x in curves if x["s"] == s and x["r"] == r and x["ordre"] == order)
            ax.fill_between(xs, 100 * c["bas"][: k_max + 1], 100 * c["haut"][: k_max + 1], color=ORDER_COLORS[order],
                            alpha=0.12, linewidth=0)
            ax.plot(xs, 100 * c["moyenne"][: k_max + 1], color=ORDER_COLORS[order], linewidth=2,
                    linestyle=ORDER_STYLES[order], label=ORDER_LABELS[order])
        force = {0.0: "aucun", 1.0: "modéré", 2.0: "fort"}[s]
        ax.set_title(f"{r} réponses par question · lien signaux–erreurs {force}", fontsize=9, color=INK)
        ax.set_xlabel(f"Questions relues (sur {n_items})", fontsize=8, color=INK_2)
    for row in axes:
        row[0].set_ylabel("Clés fausses trouvées (%)", fontsize=9, color=INK)
    axes[0][0].legend(fontsize=7, frameon=False, loc="lower right")
    fig.suptitle("Validation active : clés fausses trouvées selon l'ordre de relecture (8 % d'erreurs, 20 réplications)",
                 fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--partie", choices=("a", "b", "tout"), default="tout")
    parser.add_argument("--workers", type=int, default=max(1, min(8, (os.cpu_count() or 2) - 2)))
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--fig-dir", type=Path, default=Path("../../docs/figures"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    args.fig_dir.mkdir(parents=True, exist_ok=True)
    if args.partie in ("a", "tout"):
        started = time.perf_counter()
        rows, _ = run_calibration(args.workers)
        write_csv(args.out / "boucle_calibration.csv", rows)
        figure_calibration(rows, args.fig_dir / "boucle_calibration.png")
        print(f"(a) calibration : {time.perf_counter() - started:.0f} s ; {args.out}/boucle_calibration.csv")
    if args.partie in ("b", "tout"):
        started = time.perf_counter()
        rows, curves = run_validation(args.workers)
        write_csv(args.out / "boucle_validation.csv", rows)
        figure_validation(curves, len(real_covariates()["conf"]), args.fig_dir / "boucle_validation.png")
        print(f"(b) validation : {time.perf_counter() - started:.0f} s ; {args.out}/boucle_validation.csv")


if __name__ == "__main__":
    main()
