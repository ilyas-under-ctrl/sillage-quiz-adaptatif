"""Corrections possibles des difficultés de départ, testées sur élèves virtuels.

Même cadre que precision_niveau.py (moteur irt_engine du projet, banque à la composition
réelle, notes de l'IA de corrélation rho avec la vraie difficulté), avec en plus un
décalage delta de la vraie banque par rapport aux candidats (delta > 0 : annales plus
difficiles que les candidats), pour ne pas tester le recentrage sur sa propre hypothèse.

Variantes (aucune ne connaît rho ni delta) :
- production : b = {1: -2, 2: -1, 3: 0, 4: 1, 5: 2}, a = 1 ;
- recentree : même chose, moins la moyenne des b de la banque ;
- resserree : b standardisées puis multipliées par R = 0,5 (une note peu fiable est
  ramenée vers la moyenne), recentrées ;
- incertaine : resserree, et a = 1 / sqrt(1 + pi * tau2 / 8) avec tau2 = 1 - R^2, la
  variance de la vraie b qui reste inconnue sachant la note (approximation probit de la
  logistique intégrée sur l'incertitude de b).

Usage, depuis services/ia :
    python -m simulation.difficultes_depart --questions ../../data/questions --out results

Produit results/difficultes_depart.csv (précision du niveau par variante) et
results/difficultes_depart_faux_progres.csv (écart A -> B pour des élèves qui n'apprennent
rien). Résultats commentés dans docs/precision_niveau.md ; variante retenue derrière
l'interrupteur IRT_DIFFICULTES (backend/banque/difficultes_depart.py).
"""

import argparse
import csv
import glob
import json
from pathlib import Path

import numpy as np

from irt_engine.estimation import estimate_eap
from irt_engine.model import ItemBank, probability
from irt_engine.selection import select_max_information

DIFFICULTE_VERS_B = {1: -2.0, 2: -1.0, 3: 0.0, 4: 1.0, 5: 2.0}
R_HYP = 0.5
N_ITEMS, N_ELEVES = 800, 1000
VARIANTES = ("production", "recentree", "resserree", "incertaine")


def composition(dossier):
    out = []
    for f in glob.glob(f"{dossier}/**/*.json", recursive=True):
        d = json.load(open(f, encoding="utf-8"))
        for q in d if isinstance(d, list) else d.get("questions", [d]):
            if isinstance(q, dict) and q.get("difficulte_estimee"):
                out.append((int(q["difficulte_estimee"]), len(q.get("options") or [])))
    return out


def tirer_banque(rng, rho, delta, compo):
    t = [compo[i] for i in rng.integers(0, len(compo), N_ITEMS)]
    notes, n_opt = np.array([x[0] for x in t]), np.array([x[1] for x in t])
    c = np.where(n_opt >= 2, 1.0 / np.maximum(n_opt, 1), 0.0)
    vraie_b = rng.normal(delta, 1, N_ITEMS)
    signal = rho * (vraie_b - delta) + np.sqrt(1 - rho**2) * rng.normal(0, 1, N_ITEMS)
    note_ia = np.sort(notes)[np.argsort(np.argsort(signal))]
    vraie = ItemBank(a=rng.lognormal(0, 0.3, N_ITEMS), b=vraie_b, c=c, chapter=np.zeros(N_ITEMS, int))
    return vraie, note_ia, c


def banque_de_travail(variante, note_ia, c, vraie=None):
    zeros = np.zeros(len(c), int)
    if variante == "exactes":
        return ItemBank(a=np.ones(len(c)), b=vraie.b.copy(), c=c, chapter=zeros)
    b = np.array([DIFFICULTE_VERS_B[n] for n in note_ia])
    a = 1.0
    if variante in ("recentree", "resserree", "incertaine"):
        b = b - b.mean()
    if variante in ("resserree", "incertaine"):
        b = R_HYP * b / b.std()
    if variante == "incertaine":
        a = 1.0 / np.sqrt(1.0 + np.pi * (1.0 - R_HYP**2) / 8.0)
    return ItemBank(a=np.full(len(c), a), b=b, c=c, chapter=zeros)


def passer(rng, vraie, travail, theta, items=None, max_q=30, seuil=0.5):
    if items is not None:  # forme fixe
        rep = [float(rng.random() < probability(theta, vraie.a[i], vraie.b[i], vraie.c[i])) for i in items]
        e = estimate_eap(travail, items, rep)
        return e.theta, e.sd, len(items)
    pos, rep, th = [], [], 0.0
    while len(pos) < max_q:
        i = select_max_information(travail, pos, th, rng, top_k=5)
        pos.append(i)
        rep.append(float(rng.random() < probability(theta, vraie.a[i], vraie.b[i], vraie.c[i])))
        e = estimate_eap(travail, pos, rep)
        th = e.theta
        if e.sd <= seuil:
            break
    return e.theta, e.sd, len(pos)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--questions", default="../../data/questions")
    p.add_argument("--out", default="results")
    args = p.parse_args()
    compo = composition(args.questions)
    qcm = [p for p in compo if p[1] >= 2]
    sortie = Path(args.out)
    sortie.mkdir(parents=True, exist_ok=True)
    lignes, faux = [], []
    for rho in (0.8, 0.3):
        for delta in (-0.5, 0.0, 0.5):
            for mode in ("diagnostic_20", "adaptatif"):
                rng = np.random.default_rng(7)
                vraie, note_ia, c = tirer_banque(rng, rho, delta, qcm if mode == "diagnostic_20" else compo)
                thetas = rng.normal(0, 1, N_ELEVES)
                forme = rng.choice(N_ITEMS, 20, replace=False) if mode == "diagnostic_20" else None
                graine_eleves = rng.integers(1 << 30)
                for variante in ("exactes",) + VARIANTES:
                    travail = banque_de_travail(variante, note_ia, c, vraie)
                    r2 = np.random.default_rng(graine_eleves)  # mêmes réponses aléatoires pour chaque variante
                    res = np.array([passer(r2, vraie, travail, t, forme) for t in thetas])
                    est, sd, lg = res[:, 0], res[:, 1], res[:, 2]
                    lignes.append({
                        "rho": rho, "delta": delta, "mode": mode, "variante": variante,
                        "correlation": round(float(np.corrcoef(thetas, est)[0, 1]), 3),
                        "rmse": round(float(np.sqrt(np.mean((est - thetas) ** 2))), 3),
                        "biais": round(float(np.mean(est - thetas)), 3),
                        "couverture_ic95": round(float(np.mean(np.abs(est - thetas) <= 1.96 * sd)), 3),
                        "questions": round(float(lg.mean()), 1),
                    })
                    print(lignes[-1], flush=True)
        # Faux progrès A -> B (élèves qui n'apprennent rien), delta = 0.
        for variante in ("exactes",) + VARIANTES:
            ecarts, couvert = [], []
            for k in range(30):
                rng = np.random.default_rng(1000 + k)
                vraie, note_ia, c = tirer_banque(rng, rho, 0.0, qcm)
                travail = banque_de_travail(variante, note_ia, c, vraie)
                fa, fb = rng.choice(N_ITEMS, 40, replace=False).reshape(2, 20)
                d = []
                for t in rng.normal(0, 1, 200):
                    ta, sa, _ = passer(rng, vraie, travail, t, fa)
                    tb, sb, _ = passer(rng, vraie, travail, t, fb)
                    d.append(tb - ta)
                    couvert.append(abs(tb - ta) <= 1.96 * np.hypot(sa, sb))
                ecarts.append(np.mean(d))
            e = np.abs(ecarts)
            faux.append({"rho": rho, "variante": variante,
                         "faux_progres_moyen_abs": round(float(e.mean()), 3),
                         "faux_progres_p90": round(float(np.quantile(e, 0.9)), 3),
                         "progres_nul_dans_ic95": round(float(np.mean(couvert)), 3)})
            print(faux[-1], flush=True)
    for nom, rows in (("difficultes_depart.csv", lignes), ("difficultes_depart_faux_progres.csv", faux)):
        with open(sortie / nom, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
