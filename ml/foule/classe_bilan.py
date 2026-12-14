"""Bilan d'une classe simulée : taux de réussite par question, comparaison au réel, difficulté Rasch.

    python -m ml.foule.classe_bilan --banque naep12 --modeles Qwen3-4B gemma-2-9b-it
    python -m ml.foule.classe_bilan --banque annales --modeles gemma-2-9b-it --ecrire

Sur NAEP : corrélation (Pearson, Spearman, IC bootstrap sur les questions) entre le taux de réussite
simulé et le taux réel, comme dans Acquaye et al. (2026) ; mêmes mesures pour la note directe
(baseline) si elle existe. Sur nos annales : aucun taux réel ; on décrit l'étalement, on compare à
la note 1-5 actuelle, et --ecrire range la difficulté estimée dans data/difficulte/foule.json
(fichier à part : les paramètres b de la base ne sont pas touchés).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy import stats

RACINE = Path(__file__).resolve().parents[2]
SORTIES = RACINE / "ml" / "sorties" / "foule"
NIVEAUX = ("sous_base", "base", "competent", "avance")


def charger(banque: str, modele: str) -> list[dict]:
    chemin = SORTIES / f"classe_{banque}_{modele}.jsonl"
    return [json.loads(l) for l in chemin.read_text(encoding="utf-8").splitlines() if l.strip()]


def correlation(x, y, n_boot: int = 4000, graine: int = 0) -> dict:
    """Pearson et Spearman avec IC à 95 % par rééchantillonnage des questions."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    rng = np.random.default_rng(graine)
    tirages = rng.integers(0, len(x), size=(n_boot, len(x)))
    def ic(f):
        vals = [f(x[t], y[t]) for t in tirages if np.ptp(x[t]) > 0 and np.ptp(y[t]) > 0]
        return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]
    pearson = lambda a, b: stats.pearsonr(a, b)[0]
    spearman = lambda a, b: stats.spearmanr(a, b)[0]
    return {"n": int(len(x)), "pearson": float(pearson(x, y)), "pearson_ic": ic(pearson),
            "spearman": float(spearman(x, y)), "spearman_ic": ic(spearman)}


def rasch(reponses: list[dict], items: list[str]) -> tuple[dict, dict]:
    """Modèle de Rasch à quatre aptitudes de groupe (une par niveau) et une difficulté par question.

    P(juste) = sigmoïde(beta_niveau - delta_question), ajusté par maximum de vraisemblance (Newton
    amorti sur les effectifs agrégés), difficultés centrées sur 0. Une légère pénalité (1e-3) garde
    finies les questions réussies ou ratées par tous.
    """
    idx = {it: k for k, it in enumerate(items)}
    n = np.zeros((len(NIVEAUX), len(items))); s = np.zeros_like(n)
    for r in reponses:
        g, i = NIVEAUX.index(r["niveau"]), idx[r["item"]]
        n[g, i] += 1; s[g, i] += bool(r["juste"])
    beta, delta = np.zeros(len(NIVEAUX)), np.zeros(len(items))
    for _ in range(300):
        p = 1 / (1 + np.exp(-(beta[:, None] - delta[None, :])))
        w = n * p * (1 - p)
        g_beta = (s - n * p).sum(1) - 1e-3 * beta
        g_delta = -(s - n * p).sum(0) - 1e-3 * delta
        beta += 0.7 * g_beta / (w.sum(1) + 1e-3)
        delta += 0.7 * g_delta / (w.sum(0) + 1e-3)
        delta -= delta.mean()
        if max(np.abs(g_beta).max(), np.abs(g_delta).max()) < 1e-6:
            break
    return dict(zip(NIVEAUX, map(float, beta))), dict(zip(items, map(float, delta)))


def items_de(banque: str) -> dict[str, dict]:
    sys.path.insert(0, str(RACINE))
    from ml.foule.modal_app import _items

    return {it["id"]: it for it in _items(banque)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--banque", default="naep12")
    p.add_argument("--modeles", nargs="+", required=True, help="noms courts, comme dans les fichiers de sortie")
    p.add_argument("--ecrire", action="store_true", help="annales : écrire data/difficulte/foule.json")
    a = p.parse_args()
    items = items_de(a.banque)
    resume, taux_par_modele, toutes = {}, {}, []

    for modele in a.modeles:
        rep = [r for r in charger(a.banque, modele) if r["item"] in items]
        toutes += rep
        par_item = defaultdict(list)
        for r in rep:
            par_item[r["item"]].append(r)
        complets = [i for i in items if len(par_item[i]) > 0]
        taux = {i: float(np.mean([r["juste"] for r in par_item[i]])) for i in complets}
        taux_par_modele[modele] = taux
        niveaux = {niv: float(np.mean([r["juste"] for r in rep if r["niveau"] == niv])) for niv in NIVEAUX}
        v = np.array(list(taux.values()))
        ligne = {"questions": len(complets), "reponses": len(rep), "reussite": float(v.mean()),
                 "sans_reponse": float(np.mean([r["choix"] is None for r in rep])),
                 "reussite_par_niveau": niveaux,
                 "bande_utile": float(np.mean((v > 0.1) & (v < 0.9))), "plancher": float(np.mean(v <= 0.1)),
                 "plafond": float(np.mean(v >= 0.9))}
        if a.banque.startswith("naep"):
            ligne["vs_reel"] = correlation([taux[i] for i in complets], [items[i]["taux_reel"] for i in complets])
            # Le distracteur le plus choisi par la classe est-il celui des vrais élèves ?
            accord, compte = 0, 0
            for i in complets:
                it = items[i]
                faux_sim = Counter(r["choix"] for r in par_item[i] if r["choix"] is not None and not r["juste"])
                reel = {k: v for k, v in it["repartition_reelle"].items()
                        if len(k) == 1 and "ABCDEFGH".index(k) != it["bonne_option"]}
                if faux_sim and reel:
                    compte += 1
                    accord += "ABCDEFGH"[faux_sim.most_common(1)[0][0]] == max(reel, key=reel.get)
            ligne["meme_distracteur_principal"] = accord / compte if compte else None
        else:
            notes = [(taux[i], items[i]["difficulte"]) for i in complets if items[i].get("difficulte")]
            ligne["vs_note_actuelle_spearman"] = float(stats.spearmanr(*zip(*notes))[0]) if len(notes) > 5 else None
        resume[modele] = ligne
        print(f"\n== {modele} · {a.banque} : {ligne['questions']} questions, {ligne['reponses']} réponses")
        print(f"   réussite {ligne['reussite']:.2f} · par niveau " +
              " ".join(f"{k}={v:.2f}" for k, v in niveaux.items()) + f" · sans réponse {ligne['sans_reponse']:.3f}")
        print(f"   questions entre 10 % et 90 % : {ligne['bande_utile']:.2f} (plancher {ligne['plancher']:.2f}, "
              f"plafond {ligne['plafond']:.2f})")
        if "vs_reel" in ligne:
            c = ligne["vs_reel"]
            print(f"   contre le taux réel : Pearson {c['pearson']:+.2f} [{c['pearson_ic'][0]:+.2f} ; "
                  f"{c['pearson_ic'][1]:+.2f}] · Spearman {c['spearman']:+.2f} [{c['spearman_ic'][0]:+.2f} ; "
                  f"{c['spearman_ic'][1]:+.2f}] (n = {c['n']})")
            print(f"   même distracteur principal que les vrais élèves : {ligne['meme_distracteur_principal']:.2f}")
        else:
            print(f"   Spearman avec la note 1-5 actuelle : {ligne['vs_note_actuelle_spearman']}")

    communs = sorted(set.intersection(*(set(t) for t in taux_par_modele.values())))
    moyenne = {i: float(np.mean([taux_par_modele[m][i] for m in a.modeles])) for i in communs}
    if len(a.modeles) > 1 and a.banque.startswith("naep"):
        c = correlation([moyenne[i] for i in communs], [items[i]["taux_reel"] for i in communs])
        resume["ensemble_moyenne"] = c
        print(f"\n== moyenne des {len(a.modeles)} modèles : Pearson {c['pearson']:+.2f} [{c['pearson_ic'][0]:+.2f} ; "
              f"{c['pearson_ic'][1]:+.2f}] · Spearman {c['spearman']:+.2f} (n = {c['n']})")

    if a.banque.startswith("naep"):
        grade = a.banque.removeprefix("naep")
        directe = RACINE / "data" / "externes" / "naep" / f"note_directe_g{grade}.json"
        if directe.exists():
            notes = json.loads(directe.read_text(encoding="utf-8"))
            ids = [i for i in items if i in notes]
            reel = [items[i]["taux_reel"] for i in ids]
            for cle, signe in (("difficulte", -1), ("pourcentage", 1)):
                c = correlation([signe * notes[i][cle] for i in ids], reel)
                resume[f"note_directe_{cle}"] = c
                print(f"== baseline, note directe ({cle}) : Pearson {c['pearson']:+.2f} [{c['pearson_ic'][0]:+.2f} ; "
                      f"{c['pearson_ic'][1]:+.2f}] · Spearman {c['spearman']:+.2f} (n = {c['n']})")

    aptitudes, difficultes = rasch(toutes, communs)
    resume["rasch_aptitudes"] = aptitudes
    print("\nRasch, aptitude par niveau :", " ".join(f"{k}={v:+.2f}" for k, v in aptitudes.items()))
    (RACINE / "ml" / "sorties" / "resultats").mkdir(parents=True, exist_ok=True)
    sortie = RACINE / "ml" / "sorties" / "resultats" / f"foule_classe_{a.banque}.json"
    sortie.write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print("→", sortie)
    if a.ecrire and not a.banque.startswith("naep"):
        cible = RACINE / "data" / "difficulte" / "foule.json"
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(json.dumps({
            "methode": "classe simulée (Acquaye et al. 2026), adaptation en français, non validée sur nos annales",
            "modeles": a.modeles,
            "questions": {i: {"taux_simule": round(moyenne[i], 4), "delta_rasch": round(difficultes[i], 4),
                              "note_actuelle": items[i].get("difficulte")} for i in communs},
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        print("→", cible)


if __name__ == "__main__":
    main()
