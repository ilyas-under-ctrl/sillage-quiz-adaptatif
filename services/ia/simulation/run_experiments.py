"""Compare les politiques de sélection sur candidats virtuels.

Usage, depuis services/ia :
    python -m simulation.run_experiments --candidates 1000 --seed 42 --out results

Produit un fichier CSV par expérience dans le dossier de sortie :
- comparaison.csv : erreur d'estimation par politique, banque, longueur et bruit ;
- arret.csv : part des candidats atteignant chaque seuil d'erreur standard.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np

from .simulator import POLICIES, make_true_bank, simulate_session, working_bank

BANK_SIZES = (100, 300)
NOISE_LEVELS = (0.0, 0.5, 1.0)
LENGTHS = (5, 10, 20, 30)
SD_THRESHOLDS = (0.5, 0.4, 0.3)
CONFIGS = (
    ("aleatoire", True),
    ("staircase", True),
    ("cat", True),
    ("cat", False),
)


def label(policy: str, rasch: bool) -> str:
    """Retourne le nom lisible d'une configuration."""
    if policy != "cat":
        return policy
    return "cat_rasch" if rasch else "cat_a_connu"


def run(n_candidates: int, seed: int, n_banks: int = 5) -> tuple[list[dict], list[dict]]:
    """Exécute toutes les configurations et retourne les lignes des deux tableaux."""
    comparison: list[dict] = []
    stopping: list[dict] = []
    max_length = max(LENGTHS)

    for n_items in BANK_SIZES:
        for noise in NOISE_LEVELS:
            for policy, rasch in CONFIGS:
                # Mêmes banques et mêmes candidats pour toutes les politiques.
                rng_setup = np.random.default_rng([seed, n_items, int(noise * 10)])
                errors = np.zeros((n_banks * n_candidates, len(LENGTHS)))
                sds = np.zeros((n_banks * n_candidates, max_length))
                seen: list[np.ndarray] = []
                row = 0
                for bank_id in range(n_banks):
                    true_bank = make_true_bank(n_items, 4, 8, rng_setup)
                    bank = working_bank(true_bank, noise, rasch, rng_setup)
                    thetas_true = rng_setup.normal(0.0, 1.0, size=n_candidates)
                    rng = np.random.default_rng([seed, bank_id, n_items])
                    counts = np.zeros(n_items)
                    for theta_true in thetas_true:
                        trace = simulate_session(theta_true, true_bank, bank, POLICIES[policy], max_length, rng)
                        errors[row] = [trace.thetas[n - 1] - theta_true for n in LENGTHS]
                        sds[row] = trace.sds
                        counts[trace.items] += 1
                        row += 1
                    seen.append(counts / n_candidates)

                max_exposure = float(np.mean([s.max() for s in seen]))
                for j, length in enumerate(LENGTHS):
                    comparison.append(
                        {
                            "banque": n_items,
                            "bruit_b": noise,
                            "politique": label(policy, rasch),
                            "questions": length,
                            "rmse": round(float(np.sqrt(np.mean(errors[:, j] ** 2))), 4),
                            "biais": round(float(np.mean(errors[:, j])), 4),
                            "exposition_max": round(max_exposure, 3),
                        }
                    )
                for threshold in SD_THRESHOLDS:
                    reached = sds <= threshold
                    hit = reached.any(axis=1)
                    first = reached.argmax(axis=1) + 1
                    stopping.append(
                        {
                            "banque": n_items,
                            "bruit_b": noise,
                            "politique": label(policy, rasch),
                            "seuil_sd": threshold,
                            f"part_atteinte_en_{max_length}": round(float(hit.mean()), 3),
                            "questions_medianes": float(np.median(first[hit])) if hit.any() else "",
                        }
                    )
    return comparison, stopping


def write_csv(path: Path, rows: list[dict]) -> None:
    """Écrit des lignes homogènes dans un fichier CSV."""
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Point d'entrée en ligne de commande."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=int, default=1000, help="candidats par banque")
    parser.add_argument("--banks", type=int, default=5, help="banques tirées par configuration")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    comparison, stopping = run(args.candidates, args.seed, args.banks)
    write_csv(args.out / "comparaison.csv", comparison)
    write_csv(args.out / "arret.csv", stopping)
    print(f"Résultats écrits dans {args.out}/")


if __name__ == "__main__":
    main()
