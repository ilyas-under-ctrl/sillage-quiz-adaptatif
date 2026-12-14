"""Banc du classifieur de chapitre : chaque modèle face à des références simples, même protocole.

1. Reproduction du kNN de pipeline/plongements.py (k = 7, vote pondéré, même matière, copies
   exclues, leave-one-out), puis le même kNN quand on exclut aussi le groupe entier (doublons +
   questions du même exercice), puis en validation croisée groupée.
2. Validation croisée groupée et stratifiée à 5 plis (donnees.plis) pour tous les modèles de
   modeles.CATALOGUE, plus l'encodeur affiné (probabilités hors pli calculées sur Modal).
3. Métriques (metriques.resume), comparaison appariée avec le kNN k = 7 (différence par pli et
   McNemar exact sur les prédictions hors pli), calibration (ECE) et confusions.

Usage : python -m ml.chapitres.evaluer [--modeles tfidf_lr_complet,knn_e5_k7]
Sorties : ml/sorties/resultats/chapitres_resultats.csv, chapitres_details.json ;
probabilités hors pli en cache (ml/sorties/cache/chapitres/hors_pli_<modèle>.npy).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import defaultdict

import numpy as np

from ml.chapitres import donnees as D
from ml.chapitres import metriques as M
from ml.chapitres import modeles as K

REFERENCE = "knn_e5_k7"


def texte_pipeline(q: dict, avec_contexte: bool) -> str:
    """Exactement pipeline/plongements.texte (préfixe compris)."""
    import re
    morceaux = [q.get("contexte") or "" if avec_contexte else "", q.get("enonce") or "",
                " ; ".join(q.get("options") or [])]
    t = " ".join(m for m in morceaux if m)
    t = t.replace("$", " ").replace("\\dfrac", "\\frac")
    return re.sub(r"\s+", " ", t).strip()


def knn_historique(jeu: D.Jeu, V: np.ndarray, seuls: np.ndarray) -> dict:
    """Leave-one-out de pipeline/plongements.py, puis variante qui exclut tout le groupe."""
    analyse = json.loads(D.ANALYSE.read_text(encoding="utf-8"))
    y, mat = jeu.y, jeu.matieres
    S = V @ V.T
    copies = (seuls @ seuls.T) >= 0.98
    sortie = {}
    for nom, exclus in (("copies_exclues", copies), ("groupe_exclu", jeu.groupes[:, None] == jeu.groupes[None, :])):
        T = S.copy()
        np.fill_diagonal(T, -np.inf)
        T[exclus] = -np.inf
        T[mat[:, None] != mat[None, :]] = -np.inf
        vois = np.argsort(-T, axis=1, kind="stable")[:, :7]
        pred, conf = np.zeros(len(y), int), np.zeros(len(y))
        for i in range(len(y)):
            votes = defaultdict(float)
            for j in vois[i]:
                if np.isfinite(T[i, j]):
                    votes[y[j]] += max(T[i, j], 0.0)
            g = max(votes, key=votes.get)
            pred[i], conf[i] = g, votes[g] / max(sum(votes.values()), 1e-12)
        sortie[nom] = {"exactitude": float(np.mean(pred == y))}
        if nom == "copies_exclues":
            sugg = analyse["suggestions"]
            accord = [(jeu.codes[pred[i]] == sugg[c]["chapitre"]) for i, c in enumerate(jeu.cles) if c in sugg]
            sortie[nom]["accord_avec_analyse_json"] = float(np.mean(accord))
            sortie[nom]["analyse_json"] = analyse["classement_leave_one_out"]
    sortie["majoritaire_global"] = float(np.bincount(y).max() / len(y))
    return sortie


def valider(nom: str, jeu: D.Jeu, E: K.Entrees, masque: np.ndarray) -> tuple[np.ndarray, list]:
    """Probabilités hors pli (n, 37) et hyperparamètres choisis dans chaque pli."""
    P = np.zeros((len(jeu), len(jeu.codes)))
    choix = []
    for p in range(D.N_PLIS):
        tr, te = np.flatnonzero(jeu.plis != p), np.flatnonzero(jeu.plis == p)
        itr, iva = D.separation_interne(tr, jeu.y, jeu.groupes)
        h = K.choisir(nom, E, jeu.y, masque, itr, iva)
        P[te] = K.fabriquer(nom, **h).fit(E[tr], jeu.y[tr]).predict_proba(E[te])
        choix.append(h)
    return P, choix


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--modeles", default=",".join(K.CATALOGUE))
    ap.add_argument("--reutiliser", action="store_true",
                    help="relire les probabilités hors pli en cache des modèles NON listés dans --recalculer")
    ap.add_argument("--recalculer", default="")
    args = ap.parse_args()
    recalculer = set(args.recalculer.split(","))
    anciens = {}
    if args.reutiliser and (D.RESULTATS / "chapitres_details.json").exists():
        anciens = json.loads((D.RESULTATS / "chapitres_details.json").read_text(encoding="utf-8")).get("hyperparametres", {})
    t0 = time.time()
    jeu = D.Jeu()
    masque = jeu.masque_matiere()

    # Tout ce qui passe par torch AVANT le premier ajustement scikit-learn (OpenMP sous Windows).
    V = D.plongements_pipeline(jeu.cles)
    seuls = D.encoder_cpu([texte_pipeline(q, False) for q in jeu.questions], etiquette="enonce_seul")
    e5l = None
    f = D.CACHE / "e5l_instruct.npz"
    if f.exists():
        d = np.load(f)
        assert list(d["cles"]) == jeu.cles
        e5l = d["vecteurs"]

    details = {"questions": len(jeu), "groupes": int(len(set(jeu.groupes))),
               "plus_gros_groupe": int(np.bincount(jeu.groupes).max()),
               "questions_par_pli": np.bincount(jeu.plis).tolist(), "distribution": jeu.distribution()}
    print("kNN de pipeline/plongements.py (leave-one-out) :", flush=True)
    details["knn_historique"] = knn_historique(jeu, V, seuls)
    print(json.dumps(details["knn_historique"], indent=1), flush=True)

    textes = {v: jeu.textes(v) for v in D.VARIANTES}
    noms = [n for n in args.modeles.split(",") if n in K.CATALOGUE]
    probas, lignes, choix_h = {}, [], {}
    for nom in noms:
        _, _, _, variante, requis = K.CATALOGUE[nom]
        if "e5l" in requis and e5l is None:
            print(f"  {nom} : plongements e5-large absents (lancer modal_affinage --mode encoder)")
            continue
        cache = D.CACHE / f"hors_pli_{nom}.npy"
        if args.reutiliser and nom not in recalculer and cache.exists() and nom in anciens:
            probas[nom], choix_h[nom] = np.load(cache).astype(np.float64), anciens[nom]
            print(f"  {nom:24s} relu en cache", flush=True)
            continue
        E = K.entrees(textes[variante], jeu.matieres, e5=V, e5l=e5l)
        t1 = time.time()
        P, choix = valider(nom, jeu, E, masque)
        probas[nom], choix_h[nom] = P, choix
        np.save(D.CACHE / f"hors_pli_{nom}.npy", P.astype(np.float32))
        print(f"  {nom:24s} {time.time() - t1:5.0f} s", flush=True)

    f = D.CACHE / "e5b_affine_hors_pli.npz"
    if f.exists():
        d = np.load(f)
        assert list(d["cles"]) == jeu.cles and (d["plis"] == jeu.plis).all(), "plis différents : relancer Modal"
        probas["e5b_affine"] = d["probas"].astype(np.float64)

    ref = M.masquer(probas[REFERENCE], masque).argmax(1) == jeu.y if REFERENCE in probas else None
    acc_ref_pli = None
    if ref is not None:
        acc_ref_pli = np.array([ref[jeu.plis == p].mean() for p in range(D.N_PLIS)])
    for nom, P in probas.items():
        ligne = {"modele": nom, "texte": K.CATALOGUE[nom][3] if nom in K.CATALOGUE else "enonce_dabord",
                 **M.resume(jeu.y, P, masque, jeu.matieres, jeu.plis, sans_37=nom.startswith("knn"))}
        if ref is not None:
            juste = M.masquer(P, masque).argmax(1) == jeu.y
            acc_pli = np.array([juste[jeu.plis == p].mean() for p in range(D.N_PLIS)])
            diff = acc_pli - acc_ref_pli
            mc = M.mcnemar(juste, ref)
            ligne.update(diff_ref_moy=float(diff.mean()), diff_ref_ecart=float(diff.std()),
                         plis_gagnes=int((diff > 0).sum()), mcnemar_p=mc["p_valeur"])
        lignes.append(ligne)

    lignes.sort(key=lambda l: -l["exactitude"])
    print(f"\n{'modèle':24s} {'37 cl.':>7s} {'matière':>14s} {'macro-F1':>14s} {'top-3':>6s} {'ECE':>6s} {'ECE T':>6s} "
          f"{'Δ kNN':>7s} {'p':>7s}")
    for l in lignes:
        print(f"{l['modele']:24s} {l['exactitude_37']:7.3f} {l['exactitude_moy']:6.3f}±{l['exactitude_ecart']:.3f} "
              f"{l['macro_f1_moy']:6.3f}±{l['macro_f1_ecart']:.3f} {l['top3']:6.3f} {l['ece']:6.3f} {l['ece_temperature']:6.3f} "
              f"{l.get('diff_ref_moy', float('nan')):+7.3f} {l.get('mcnemar_p', float('nan')):7.3g}")

    # Meilleur modèle (exactitude dans la matière) : calibration, confusions, F1 par chapitre.
    meilleur = lignes[0]["modele"]
    Pm = M.masquer(probas[meilleur], masque)
    pred = Pm.argmax(1)
    e, bacs = M.ece(jeu.y, Pm)
    details["meilleur"] = meilleur
    Pt, Ts = M.temperature_croisee(jeu.y, Pm, jeu.plis)
    e_t, bacs_t = M.ece(jeu.y, Pt)
    details["calibration"] = {meilleur: {"ece": e, "bacs": bacs},
                              meilleur + "_temperature": {"ece": e_t, "bacs": bacs_t, "temperatures": Ts}}
    if ref is not None:
        e_ref, bacs_ref = M.ece(jeu.y, M.masquer(probas[REFERENCE], masque))
        details["calibration"][REFERENCE] = {"ece": e_ref, "bacs": bacs_ref}
    details["confusions"] = M.confusions(jeu.y, pred, jeu.codes, 10)
    details["f1_par_chapitre"] = M.f1_par_classe(jeu.y, pred, jeu.codes)
    details["hyperparametres"] = {k: [{a: b for a, b in h.items()} for h in v] for k, v in choix_h.items()}
    details["modeles"] = lignes
    details["secondes"] = round(time.time() - t0)

    D.RESULTATS.mkdir(parents=True, exist_ok=True)
    colonnes = list(lignes[0].keys())
    for l in lignes:
        colonnes += [c for c in l if c not in colonnes]
    with (D.RESULTATS / "chapitres_resultats.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=colonnes)
        w.writeheader()
        for l in lignes:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in l.items()})
    D.ecrire_json(D.RESULTATS / "chapitres_details.json", details)
    print(f"\nmeilleur : {meilleur}, ECE {e:.3f} ; confusions : "
          + ", ".join(f"{c['a']}/{c['b']} {c['erreurs']}" for c in details["confusions"]))
    print(f"durée : {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
