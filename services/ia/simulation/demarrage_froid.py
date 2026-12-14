"""Démarrage à froid : un moteur adaptatif qui n'a pas besoin de bonnes difficultés le jour un.

Les élèves arrivent l'un après l'autre sur la MÊME banque. Le moteur part des difficultés
annotées b + sigma·z (sigma ∈ {0,5 ; 3 ; 10}) et, dans les bras « en ligne », apprend la
difficulté de chaque question après chaque réponse (app/politiques.py::DifficulteEnLigne).
On mesure, par cohorte successive d'élèves, le gain de Hake attendu (formes A/B) et l'écart
apparié avec le tirage aléatoire : c'est la courbe d'apprentissage du SYSTÈME (combien de
réponses par question avant que l'avantage adaptatif revienne).

Bras : aleatoire (baseline), multi (défaut du service, entrainement_multi), robuste
(select_training_robuste, chapitres classés par taux de réussite resserré), chacun avec ou
sans apprentissage en ligne, plus robuste_melange (passage progressif taux -> IRT selon les
réponses collectées, en ligne seulement). Le tirage aléatoire n'utilise pas b : un seul bras
par modèle, commun aux trois sigma.

    python -m simulation.demarrage_froid --regler   (graine 7 : réglage des constantes)
    python -m simulation.demarrage_froid            (graine 2026 : résultats publiés)

Sorties : results/demarrage_froid*.csv, docs/figures/demarrage_froid.png. Simulation uniquement.
"""

from __future__ import annotations

import argparse
import csv
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from app.politiques import (
    FORCE_PRIOR_TAUX,
    N_BASCULE,
    SD_PRIOR_B,
    DifficulteEnLigne,
    select_training_multi,
)
from app.politiques import select_training_robuste
from irt_engine import ItemBank, estimate_eap, select_random
from simulation.apprentissage import (
    MODELS,
    STREAM_LEARN,
    STREAM_PARAMS,
    STREAM_POLICY,
    STREAM_POST,
    STREAM_PRE,
    STREAM_RESP,
    SyntheticBank,
    _test_scores,
    student_rng,
)
from simulation.run_apprentissage import LEARNING_MODELS, banks

SIGMAS = (0.5, 3.0, 10.0)
N_QUESTIONS = 40
CIBLE = 0.7
GRAINE = 2026
GRAINE_REGLAGE = 7
N_BANQUES = 6
ELEVES_PAR_BANQUE = 120
TAILLE_COHORTE = 24          # par banque : 5 cohortes de 6 × 24 = 144 élèves
N_BOOT = 2000
WORKERS = 3
BRAS = ("aleatoire", "multi", "multi_enligne", "robuste", "robuste_enligne", "robuste_melange_enligne")
RESULTATS = Path(__file__).resolve().parents[1] / "results"
FIGURES = Path(__file__).resolve().parents[3] / "docs" / "figures"


# ---------------------------------------------------------------------------
# Un élève (même protocole et mêmes flux aléatoires que simulate_student)
# ---------------------------------------------------------------------------


def _banque_moteur(b: np.ndarray, bank: SyntheticBank) -> ItemBank:
    n = len(b)
    return ItemBank(a=np.ones(n), b=b, c=np.full(n, 0.25), chapter=bank.chapter)


def _sous_banque(full: ItemBank, idx: np.ndarray) -> ItemBank:
    return ItemBank(a=full.a[idx], b=full.b[idx], c=full.c[idx], chapter=full.chapter[idx])


def simuler_eleve(modele: str, bras: str, bank: SyntheticBank, sigma: float, index: int, seed: int,
                  pre_form_a: bool, apprenant: DifficulteEnLigne | None, reglages: dict) -> tuple[float, float]:
    """Pré-test, N_QUESTIONS d'entraînement, post-test ; renvoie (pré, post) attendus en %.

    Avec apprenant, chaque réponse observée (pré-test compris) met à jour la difficulté de la
    question, avec le theta estimé AVANT cette réponse ; le moteur voit apprenant.b. Le post-test
    n'alimente pas l'apprentissage (il ne fait pas partie d'une session d'entraînement).
    """
    model = MODELS[modele]
    student = model.draw(student_rng(seed, model.name, index, STREAM_PARAMS), True, bank.n_chapters)
    n_items = len(bank.b)
    u_pre = student_rng(seed, model.name, index, STREAM_PRE).random(n_items)
    u_resp = student_rng(seed, model.name, index, STREAM_RESP).random(n_items)
    u_learn = student_rng(seed, model.name, index, STREAM_LEARN).random(n_items)
    u_post = student_rng(seed, model.name, index, STREAM_POST).random(n_items)
    rng = student_rng(seed, model.name, index, STREAM_POLICY)

    pre_form, post_form = (bank.form_a, bank.form_b) if pre_form_a else (bank.form_b, bank.form_a)
    _, pre_exp = _test_scores(student, bank, pre_form, u_pre)
    pre_items = pre_form.tolist()
    pre_resp = (u_pre[pre_form] < student.p_correct(bank.b[pre_form], bank.chapter[pre_form])).astype(float).tolist()

    b_vues = apprenant.b if apprenant is not None else bank.b + sigma * bank.z
    full = _banque_moteur(b_vues.copy(), bank)
    adaptatif = bras != "aleatoire"
    theta = estimate_eap(full, pre_items, pre_resp).theta if adaptatif or apprenant is not None else 0.0
    if apprenant is not None:
        for item, y in zip(pre_items, pre_resp):
            apprenant.observer(item, theta, y)
        full = _banque_moteur(apprenant.b.copy(), bank)
    practice = _sous_banque(full, bank.practice)

    asked: list[int] = []
    responses: list[float] = []
    for _ in range(N_QUESTIONS):
        if bras == "aleatoire":
            local = select_random(practice, asked, rng)
        elif bras.startswith("multi"):
            local = select_training_multi(practice, asked, responses, theta, rng, target_probability=CIBLE, top_k=3)
        else:
            n_rep = apprenant.n[bank.practice] if bras == "robuste_melange_enligne" else None
            local = select_training_robuste(practice, asked, responses, theta, rng, target_probability=CIBLE,
                                            top_k=3, force_prior=reglages["force_prior"], n_reponses=n_rep,
                                            n_bascule=reglages["n_bascule"])
        item = int(bank.practice[local])
        y = student.answer(float(bank.b[item]), int(bank.chapter[item]), float(u_resp[item]), float(u_learn[item]))
        asked.append(local)
        responses.append(y)
        if apprenant is not None:
            apprenant.observer(item, theta, y)
            full = _banque_moteur(apprenant.b.copy(), bank)
            practice = _sous_banque(full, bank.practice)
        if adaptatif or apprenant is not None:
            theta = estimate_eap(full, pre_items + bank.practice[asked].tolist(), pre_resp + responses).theta

    _, post_exp = _test_scores(student, bank, post_form, u_post)
    return pre_exp, post_exp


def chaine(tache: tuple) -> tuple:
    """Une banque, un bras : n élèves à la suite (élève j -> index k + n_banques·j, comme run_apprentissage)."""
    modele, bras, sigma, k, seed, n_banques, n_eleves, reglages = tache
    bank = banks(seed, n_banques)[k]
    apprenant = None
    if bras.endswith("enligne"):
        n = len(bank.b)
        apprenant = DifficulteEnLigne(bank.b + sigma * bank.z, np.ones(n), np.full(n, 0.25),
                                      sd_prior=reglages["sd_prior_b"])
    pre, post, rmse = np.zeros(n_eleves), np.zeros(n_eleves), np.full(n_eleves, np.nan)
    for j in range(n_eleves):
        pre[j], post[j] = simuler_eleve(modele, bras, bank, sigma, k + n_banques * j, seed, j % 2 == 0, apprenant,
                                        reglages)
        if apprenant is not None:
            ecart = apprenant.b[bank.practice] - bank.b[bank.practice]
            rmse[j] = float(np.sqrt(np.mean(ecart**2)))
    return tache[:4], pre, post, rmse


# ---------------------------------------------------------------------------
# Lancement et agrégation
# ---------------------------------------------------------------------------


def lancer(modeles, bras, sigmas, seed, n_banques, n_eleves, reglages) -> dict:
    taches = []
    for m in modeles:
        for b in bras:
            for s in (sigmas[:1] if b == "aleatoire" else sigmas):  # l'aléatoire ignore b
                taches += [(m, b, s, k, seed, n_banques, n_eleves, reglages) for k in range(n_banques)]
    taches.sort(key=lambda t: t[1] == "aleatoire")  # les chaînes lentes d'abord
    sortie = {}
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        for (m, b, s, k), pre, post, rmse in pool.map(chaine, taches, chunksize=1):
            sortie[(m, b, s, k)] = (pre, post, rmse)
    return sortie


def matrices(res: dict, m: str, b: str, s: float, n_banques: int) -> tuple[np.ndarray, np.ndarray]:
    s = SIGMAS[0] if b == "aleatoire" else s
    pre = np.stack([res[(m, b, s, k)][0] for k in range(n_banques)])  # (banques, élèves)
    post = np.stack([res[(m, b, s, k)][1] for k in range(n_banques)])
    return pre, post


def hake_cohortes(pre: np.ndarray, post: np.ndarray, idx: np.ndarray, taille: int) -> np.ndarray:
    """Gain de Hake par cohorte ; idx : (rééchantillons, banques) d'indices de banques."""
    n_coh = pre.shape[1] // taille
    p = pre[idx][..., : n_coh * taille].reshape(*idx.shape, n_coh, taille).mean(axis=(-3, -1))
    q = post[idx][..., : n_coh * taille].reshape(*idx.shape, n_coh, taille).mean(axis=(-3, -1))
    return (q - p) / (100.0 - p)


def tableaux(res: dict, modeles, sigmas, n_banques: int, taille: int, seed: int) -> list[dict]:
    """Écart apparié avec l'aléatoire par cohorte ; IC à 95 % par bootstrap des BANQUES (pas des élèves :
    dans les bras en ligne, les élèves d'une banque partagent l'état appris)."""
    idx = np.random.default_rng([seed, 99]).integers(0, n_banques, size=(N_BOOT, n_banques))
    point = np.arange(n_banques)[None, :]
    lignes = []
    for s in sigmas:
        ecarts_modeles: dict[str, list] = {}
        for m in list(modeles) + ["moyenne"]:
            base = None if m == "moyenne" else matrices(res, m, "aleatoire", s, n_banques)
            for b in BRAS[1:]:
                if m == "moyenne":
                    est, boot = (np.mean([e[i] for e in ecarts_modeles[b]], axis=0) for i in (0, 1))
                else:
                    pre, post = matrices(res, m, b, s, n_banques)
                    est = hake_cohortes(pre, post, point, taille)[0] - hake_cohortes(*base, point, taille)[0]
                    boot = hake_cohortes(pre, post, idx, taille) - hake_cohortes(*base, idx, taille)
                    ecarts_modeles.setdefault(b, []).append((est, boot))
                for c in range(len(est)):
                    lignes.append({"sigma": s, "modele": m, "bras": b, "cohorte": c + 1,
                                   "reponses_par_question": round((c + 0.5) * taille * N_QUESTIONS / 100, 1),
                                   "ecart_vs_aleatoire": round(float(est[c]), 4),
                                   "ic_bas": round(float(np.percentile(boot[:, c], 2.5)), 4),
                                   "ic_haut": round(float(np.percentile(boot[:, c], 97.5)), 4)})
    return lignes


def rmse_lignes(res: dict, modeles, sigmas, n_banques: int, taille: int) -> list[dict]:
    lignes = []
    for s in sigmas:
        for b in [b for b in BRAS if b.endswith("enligne")]:
            r = np.stack([res[(m, b, s, k)][2] for m in modeles for k in range(n_banques)]).mean(axis=0)
            for c in range(len(r) // taille):
                lignes.append({"sigma": s, "bras": b, "cohorte": c + 1,
                               "rmse_b_fin_cohorte": round(float(r[(c + 1) * taille - 1]), 3)})
    return lignes


def ecrire(chemin: Path, lignes: list[dict]) -> None:
    with chemin.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]))
        w.writeheader()
        w.writerows(lignes)


# ---------------------------------------------------------------------------
# Réglage (graine distincte) et figure
# ---------------------------------------------------------------------------

REGLAGES = {"force_prior": FORCE_PRIOR_TAUX, "n_bascule": N_BASCULE, "sd_prior_b": SD_PRIOR_B}
MODELES_REGLAGE = ("derive_succes", "bkt")


def regler() -> None:
    """Grille courte, graine 7, deux modèles, 3 banques × 40 élèves ; critère : écart moyen vs aléatoire
    (moyenne sur sigma, modèles et cohortes). Une constante à la fois, les autres à leur valeur courante."""
    n_b, n_e, t = 3, 40, 20
    grilles = {"sd_prior_b": (0.5, 1.0, 2.0), "force_prior": (1.0, 4.0, 10.0), "n_bascule": (10.0, 30.0, 100.0)}
    bras_regle = {"sd_prior_b": "multi_enligne", "force_prior": "robuste", "n_bascule": "robuste_melange_enligne"}
    lignes = []
    for nom, valeurs in grilles.items():
        for v in valeurs:
            reglages = dict(REGLAGES, **{nom: v})
            res = lancer(MODELES_REGLAGE, ("aleatoire", bras_regle[nom]), SIGMAS, GRAINE_REGLAGE, n_b, n_e, reglages)
            for s in SIGMAS:
                ecarts = [hake_cohortes(*matrices(res, m, bras_regle[nom], s, n_b), np.arange(n_b)[None, :], t)[0]
                          - hake_cohortes(*matrices(res, m, "aleatoire", s, n_b), np.arange(n_b)[None, :], t)[0]
                          for m in MODELES_REGLAGE]
                lignes.append({"constante": nom, "valeur": v, "bras": bras_regle[nom], "sigma": s,
                               "ecart_moyen_vs_aleatoire": round(float(np.mean(ecarts)), 4)})
                print(lignes[-1], flush=True)
    ecrire(RESULTATS / "demarrage_froid_reglage.csv", lignes)


COULEURS = {"multi": "#2a78d6", "multi_enligne": "#2a78d6", "robuste": "#eb6834", "robuste_enligne": "#eb6834",
            "robuste_melange_enligne": "#1baf7a"}
LIBELLES = {"multi": "défaut (entrainement_multi)", "multi_enligne": "défaut + b en ligne",
            "robuste": "robuste (taux de réussite)", "robuste_enligne": "robuste + b en ligne",
            "robuste_melange_enligne": "robuste → IRT + b en ligne"}


def figure(lignes: list[dict], chemin: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, len(SIGMAS), figsize=(13, 4), sharey=True)
    for ax, s in zip(axes, SIGMAS):
        for b in BRAS[1:]:
            pts = [l for l in lignes if l["sigma"] == s and l["modele"] == "moyenne" and l["bras"] == b]
            x = [l["reponses_par_question"] for l in pts]
            ax.plot(x, [l["ecart_vs_aleatoire"] for l in pts], color=COULEURS[b], marker="o", ms=4,
                    linestyle="--" if b.endswith("enligne") else "-", label=LIBELLES[b])
            ax.fill_between(x, [l["ic_bas"] for l in pts], [l["ic_haut"] for l in pts], color=COULEURS[b], alpha=0.08)
        ax.axhline(0, color="#52514e", lw=0.8)
        ax.set_title(f"sigma = {s:g}")
        ax.set_xlabel("réponses collectées par question (moyenne)")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("écart de gain de Hake vs aléatoire")
    axes[-1].legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(chemin, dpi=130)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--regler", action="store_true")
    args = parser.parse_args()
    debut = time.time()
    if args.regler:
        regler()
    else:
        res = lancer(LEARNING_MODELS, BRAS, SIGMAS, GRAINE, N_BANQUES, ELEVES_PAR_BANQUE, REGLAGES)
        lignes = tableaux(res, LEARNING_MODELS, SIGMAS, N_BANQUES, TAILLE_COHORTE, GRAINE)
        ecrire(RESULTATS / "demarrage_froid.csv", lignes)
        ecrire(RESULTATS / "demarrage_froid_rmse_b.csv", rmse_lignes(res, LEARNING_MODELS, SIGMAS, N_BANQUES,
                                                                      TAILLE_COHORTE))
        FIGURES.mkdir(parents=True, exist_ok=True)
        figure(lignes, FIGURES / "demarrage_froid.png")
        for l in lignes:
            if l["modele"] == "moyenne":
                print(f"sigma {l['sigma']:>4}  {l['bras']:24s} coh {l['cohorte']}  {l['ecart_vs_aleatoire']:+.4f} "
                      f"[{l['ic_bas']:+.4f} ; {l['ic_haut']:+.4f}]")
    print(f"durée : {time.time() - debut:.0f} s")


if __name__ == "__main__":
    main()
