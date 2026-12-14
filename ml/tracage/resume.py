"""Agrège les registres en tableaux (moyenne ± écart-type) et compare aux chiffres publiés.

Usage : python -m ml.tracage.resume
Sorties (ml/sorties/resultats/) :
- <jeu>_standard_resume.csv : un modèle par ligne, moyenne et écart-type sur les plis ;
- comparaison_publiee.csv : nos chiffres à côté de ceux publiés (mêmes modèles) ;
- demarrage_froid_resume.csv : questions inédites vs vues, moyenne et écart-type sur les tirages.
"""

from __future__ import annotations

import pandas as pd

from .experiences import RESULTATS

# Chiffres publiés, relevés dans les PDF (et non de mémoire) :
# - XES3G5M : Liu et al., NeurIPS 2023 Datasets & Benchmarks, tableau 2 (AUC et exactitude,
#   moyenne ± écart-type sur 5 plis, niveau question) ;
# - ASSISTments 2009 : pyKT, Liu et al., NeurIPS 2022, tableau 8 (niveau question, 5 plis).
PUBLIES = [
    ("xes3g5m", "dkt", "DKT", 0.7852, 0.0006, 0.8173, 0.0002, "XES3G5M (2023), tab. 2"),
    ("xes3g5m", "sakt", "SAKT", 0.7693, 0.0008, 0.8124, 0.0002, "XES3G5M (2023), tab. 2"),
    ("xes3g5m", "akt", "AKT", 0.8207, 0.0008, 0.8273, 0.0007, "XES3G5M (2023), tab. 2"),
    ("xes3g5m", "simplekt", "simpleKT", 0.8163, 0.0006, 0.8246, 0.0005, "XES3G5M (2023), tab. 2"),
    ("assist09", "dkt", "DKT", 0.7541, 0.0011, 0.7244, 0.0014, "pyKT (2022), tab. 8"),
    ("assist09", "sakt", "SAKT", 0.7246, 0.0017, 0.7063, 0.0018, "pyKT (2022), tab. 8"),
    ("assist09", "akt", "AKT", 0.7853, 0.0017, 0.7392, 0.0021, "pyKT (2022), tab. 8"),
]

METRIQUES = ["auc", "exactitude", "perte_log", "ece"]


def _agreger(d: pd.DataFrame, cles: list[str], unite: str) -> pd.DataFrame:
    g = d.groupby(cles, sort=False)
    sortie = g.size().rename(f"n_{unite}").to_frame()
    for m in METRIQUES:
        sortie[f"{m}_moy"] = g[m].mean().round(4)
        sortie[f"{m}_et"] = g[m].std(ddof=1).round(4)
    sortie["n_interactions"] = g["n"].mean().round(0).astype(int)
    sortie["epoques_moy"] = g["epoques"].mean().round(1)
    sortie["minutes_moy"] = (g["secondes"].mean() / 60).round(1)
    return sortie.reset_index()


def main() -> None:
    tables = {}
    for jeu in ("xes3g5m", "assist09"):
        f = RESULTATS / f"registre_{jeu}_standard.csv"
        if f.exists():
            d = pd.read_csv(f)
            d = d[d["partie"] == "test"]
            t = _agreger(d, ["modele"], "plis").sort_values("auc_moy")
            t.to_csv(RESULTATS / f"{jeu}_standard_resume.csv", index=False)
            tables[jeu] = t.set_index("modele")
            print(f"\n== {jeu} (test, moyenne ± écart-type sur les plis)\n{t.to_string(index=False)}")

    lignes = []
    for jeu, modele, nom_publie, auc, auc_et, acc, acc_et, source in PUBLIES:
        nous = tables.get(jeu)
        ligne = {"jeu": jeu, "modele": modele, "modele_publie": nom_publie, "source": source,
                 "auc_publie": auc, "auc_publie_et": auc_et, "exactitude_publie": acc, "exactitude_publie_et": acc_et}
        if nous is not None and modele in nous.index:
            r = nous.loc[modele]
            ligne.update({"n_plis": int(r["n_plis"]), "auc_nous": r["auc_moy"], "auc_nous_et": r["auc_et"],
                          "exactitude_nous": r["exactitude_moy"], "exactitude_nous_et": r["exactitude_et"],
                          "ecart_auc": round(r["auc_moy"] - auc, 4)})
        lignes.append(ligne)
    comp = pd.DataFrame(lignes)
    comp.to_csv(RESULTATS / "comparaison_publiee.csv", index=False)
    print(f"\n== publié vs nous\n{comp.to_string(index=False)}")

    f = RESULTATS / "registre_xes3g5m_froid.csv"
    if f.exists():
        d = pd.read_csv(f)
        t = _agreger(d, ["modele", "partie"], "tirages")
        t.to_csv(RESULTATS / "demarrage_froid_resume.csv", index=False)
        print(f"\n== démarrage à froid (moyenne ± écart-type sur les tirages de questions)\n{t.to_string(index=False)}")
        # écarts appariés (même tirage de questions) à AKT par identifiants, sur les questions inédites
        f_ = d[d["partie"] == "test_froid"].pivot_table(index="graine", columns="modele", values="auc")
        if "akt" in f_:
            ecarts = []
            for m in f_.columns:
                diff = (f_[m] - f_["akt"]).dropna()
                ecarts.append({"modele": m, "n_tirages": len(diff), "ecart_auc_moy": round(diff.mean(), 4),
                               "ecart_auc_et": round(diff.std(ddof=1), 4) if len(diff) > 1 else float("nan"),
                               "ecart_auc_min": round(diff.min(), 4), "ecart_auc_max": round(diff.max(), 4)})
            e = pd.DataFrame(ecarts)
            e.to_csv(RESULTATS / "demarrage_froid_ecarts_akt.csv", index=False)
            print(f"\n== écart d'AUC (questions inédites) à AKT-ID, apparié par tirage\n{e.to_string(index=False)}")


if __name__ == "__main__":
    main()
