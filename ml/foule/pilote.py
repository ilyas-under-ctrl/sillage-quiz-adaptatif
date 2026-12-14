"""Indicateurs du portail (gate) de la foule synthétique, par banque × modèle.

    python -m ml.foule.pilote

Lit le journal JSONL, agrège la justesse par item (moyenne sur les
échantillons), et écrit ml/sorties/resultats/foule_pilote.csv :

- succes : taux de réussite moyen des items ;
- chance : niveau du hasard (moyenne de 1/k sur les QCM, 0 en numérique) ;
- bande_info : part des items dont la moyenne est strictement entre 0,1 et
  0,9 — avec 3 échantillons, cela veut dire 1 ou 2 justes sur 3 ;
- sans_reponse / tronque / relance : santé de l'extraction ;
- spearman (XES3G5M) : corrélation entre réussite du modèle et taux réel,
  IC bootstrap 95 % sur les items ; global et par type (QCM / numérique) ;
- lettre_max : part de la lettre la plus choisie (biais de position).

Le portail passe si, pour le plus grand modèle et sur chaque banque :
0,3 ≤ succès ≤ 0,85 et nettement au-dessus du hasard, bande_info ≥ 40 %,
et, sur XES3G5M, Spearman > 0,3.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

from . import journal
from .banques import pilote_annales, pilote_xes
from .executer import JOURNAL, RACINE

SORTIE = RACINE / "ml" / "sorties" / "resultats" / "foule_pilote.csv"


def spearman_ic(x, y, n_boot: int = 2000, graine: int = 0):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 5 or np.std(x) == 0:
        return float("nan"), float("nan"), float("nan")
    rho = spearmanr(x, y).statistic
    rng = np.random.default_rng(graine)
    boot = []
    for _ in range(n_boot):
        i = rng.integers(0, len(x), len(x))
        if np.std(x[i]) > 0 and np.std(y[i]) > 0:
            boot.append(spearmanr(x[i], y[i]).statistic)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return float(rho), float(lo), float(hi)


def resumer(lignes: list[dict], items: dict) -> list[dict]:
    groupes = defaultdict(list)
    for l in lignes:
        if (l["banque"], l["id"]) in items:
            groupes[(l["banque"], l["modele"])].append(l)
    resultats = []
    for (banque, modele), ls in sorted(groupes.items()):
        par_item = defaultdict(list)
        for l in ls:
            par_item[l["id"]].append(float(l["juste"]))
        ids = sorted(par_item)
        moy = np.array([np.mean(par_item[i]) for i in ids])
        lettres = Counter(l["reponse"] for l in ls if l["format"] == "qcm" and l["reponse"])
        or_lettres = Counter("ABCDEFGH"[items[(banque, i)]["bonne_option"]]
                             for i in ids if items[(banque, i)]["format"] == "qcm")
        ligne = {
            "banque": banque, "modele": modele, "portee": "tout",
            "n_items": len(ids), "n_reponses": len(ls),
            "succes": moy.mean(),
            "chance": np.mean([items[(banque, i)]["chance"] for i in ids]),
            "bande_info": np.mean((moy > 0.1) & (moy < 0.9)),
            "plancher": np.mean(moy == 0), "plafond": np.mean(moy == 1),
            "sans_reponse": np.mean([l["reponse"] is None for l in ls]),
            "tronque": np.mean([l["tronque"] for l in ls]),
            "relance": np.mean([l["relance"] for l in ls]),
            "jetons_moyens": np.mean([l["n_jetons"] for l in ls]),
            "lettre_max": (max(lettres.values()) / sum(lettres.values())) if lettres else float("nan"),
            "lettre_max_or": (max(or_lettres.values()) / sum(or_lettres.values())) if or_lettres else float("nan"),
        }
        portees = [("tout", ids)]
        if banque == "xes3g5m":
            portees += [(f, [i for i in ids if items[(banque, i)]["format"] == f])
                        for f in ("qcm", "numerique")]
        for portee, sous in portees:
            if banque == "xes3g5m":
                rho, lo, hi = spearman_ic(
                    [np.mean(par_item[i]) for i in sous],
                    [items[(banque, i)]["taux_reel"] for i in sous],
                )
            else:  # nos annales : difficulté annotée 1-5 (signe attendu négatif)
                rho, lo, hi = spearman_ic(
                    [np.mean(par_item[i]) for i in sous],
                    [items[(banque, i)]["difficulte"] for i in sous],
                )
            if portee == "tout":
                ligne |= {"spearman": rho, "ic_bas": lo, "ic_haut": hi,
                          "reference": "taux_reel" if banque == "xes3g5m" else "difficulte_annotee"}
                resultats.append(ligne)
            else:
                m = np.array([np.mean(par_item[i]) for i in sous])
                resultats.append({
                    "banque": banque, "modele": modele, "portee": portee,
                    "n_items": len(sous), "succes": m.mean(),
                    "chance": np.mean([items[(banque, i)]["chance"] for i in sous]),
                    "bande_info": np.mean((m > 0.1) & (m < 0.9)),
                    "plancher": np.mean(m == 0), "plafond": np.mean(m == 1),
                    "spearman": rho, "ic_bas": lo, "ic_haut": hi, "reference": "taux_reel",
                })
    return resultats


def main() -> None:
    items = {(it["banque"], str(it["id"])): it for it in pilote_xes()[0] + pilote_annales()[0]}
    res = resumer(journal.lire(JOURNAL), items)
    colonnes = list(dict.fromkeys(k for r in res for k in r))
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    with SORTIE.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=colonnes)
        w.writeheader()
        for r in res:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    for r in res:
        print(
            f"{r['banque']:8} {r['modele']:18} {r['portee']:9} n={r['n_items']:2}  "
            f"succès {r['succes']:.2f}  hasard {r['chance']:.2f}  bande {r['bande_info']:.2f}  "
            f"plancher {r['plancher']:.2f} plafond {r['plafond']:.2f}  "
            f"ρ {r['spearman']:+.2f} [{r['ic_bas']:+.2f}, {r['ic_haut']:+.2f}]"
            + (f"  sans_rép {r['sans_reponse']:.2f} tronq {r['tronque']:.2f} lettre_max {r['lettre_max']:.2f}"
               if r["portee"] == "tout" else "")
        )
    print(f"→ {SORTIE.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
