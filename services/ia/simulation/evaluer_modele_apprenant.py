"""Évalue le modèle d'apprenant persistant (app/modele_apprenant.py) par simulation.

Usage, depuis services/ia :
    python -m simulation.evaluer_modele_apprenant --graine 2027 --eleves 400 --aval-eleves 500 --workers 4

Trois blocs, tous sur la banque de forme réelle (16 chapitres de mathématiques,
run_apprentissage.banks(..., "reelle")), difficultés annotées avec sigma = 0,5 :

1. Réglage (graine 99, DISTINCTE des résultats ; seulement avec
   --reglage-eleves > 0, sinon réglages figés FIGES) : tau, q_reponse et q_jour
   sont choisis par grille en minimisant la log-loss moyenne, mise en commun sur
   les 5 modèles d'apprentissage x {sans oubli, avec oubli} à poids égaux.
2. Prédiction de la réponse suivante (graine 2027 ; 2026 a servi pendant le
   développement) : chaque élève passe un
   diagnostic, 6 sessions d'entraînement de 15 questions espacées de plusieurs
   jours (une sur deux, en moyenne, limitée à un chapitre : mode leçon), puis
   l'autre diagnostic. Les questions sont choisies par la politique de
   production (entrainement_multi, à froid à chaque session). Chaque méthode
   prédit chaque réponse avec les seules réponses antérieures : log-loss, AUC,
   ECE (10 classes), log-loss de la 1re question des sessions 2 et suivantes.
3. Effet en aval (graine 2027) : pré-test, 4 sessions d'entraînement de 15
   questions, post-test ; politique entrainement_multi à froid (production),
   avec les a priori inter-sessions du modèle, ou avec ces a priori permutés
   entre chapitres (placebo). Gain de Hake. Le modèle statique n'y figure pas :
   sans apprentissage, l'écart entre bras est nul par construction.

L'oubli n'est jamais la seule condition : chaque cellule existe sans oubli
(modèles d'apprentissage d'origine) et avec oubli (les gains appris décroissent
avec une demi-vie de DEMI_VIE jours entre deux sessions).

Méthodes de prédiction comparées :
- session_froide : EAP de la session en cours seulement, a priori N(0, 1), puis
  niveau du chapitre a priori N(theta_session, 0,5²) (ce que voit /selection) ;
- statique_chapitre : EAP par chapitre sur tout l'historique, a priori N(0, 1)
  (theta_eap de l'API principale) ;
- hierarchique : modèle d'apprenant avec q_jour = q_reponse = 0 ;
- dynamique_pratique : q_reponse > 0, q_jour = 0 (réglages par défaut du service) ;
- dynamique_temps : q_reponse > 0 et q_jour = 0,1 (option).
Toutes prédisent par la probabilité prédictive E[P(juste | theta)].

Écrit, dans --out (results) : modele_apprenant_reglage.csv,
modele_apprenant_prediction.csv, modele_apprenant_fiabilite.csv,
modele_apprenant_aval.csv ; et docs/figures/modele_apprenant.png.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from app.modele_apprenant import Apprenant, Reglages
from app.politiques import SD_PRIOR_MIN, select_training_multi
from irt_engine import ItemBank, estimate_eap, probability

from .apprentissage import (
    GUESS,
    MODELS,
    STREAM_LEARN,
    STREAM_PARAMS,
    STREAM_POLICY,
    STREAM_POST,
    STREAM_PRE,
    STREAM_RESP,
    BKTStudent,
    DriftStudent,
    PFAStudent,
    hake,
    student_rng,
)
from .run_apprentissage import banks

STREAM_CALENDRIER, STREAM_OUBLI, STREAM_PLACEBO = 8, 9, 10  # flux propres à ce script
MODELES = ("derive_succes", "derive_feedback", "bkt", "pfa", "statique")
CONDITIONS = ("sans_oubli", "avec_oubli")
METHODES = ("session_froide", "statique_chapitre", "hierarchique", "dynamique_pratique", "dynamique_temps")
SIGMA = 0.5
CIBLE = 0.7
DEMI_VIE = 14.0  # jours, condition « avec oubli »
TAILLE_SESSION = 15
SESSIONS_PREDICTION = 6
SESSIONS_AVAL = 4
N_BANQUES = 10
GRAINE_REGLAGE = 99
GRAINE = 2027  # graine des résultats finaux ; 2026 a servi pendant le développement (docs, section 3.1)
MODELES_AVAL = ("derive_succes", "derive_feedback", "bkt", "pfa")  # statique : écart nul par construction
BRAS = ("froid", "a_priori", "placebo")

# Grille fixée après deux grilles plus étroites dont l'optimum tombait au bord (tau <= 1,1 ;
# q_reponse <= 0,16 ; q_jour <= 0,1), puis une exploration à 20 élèves par cellule ; tout cela
# sur la graine de réglage 99 uniquement (docs/modele_apprenant.md, section 3.1).
GRILLE_TAU = (0.5, 0.9, 1.3, 1.8)
GRILLE_Q_REPONSE = (0.0, 0.08, 0.16, 0.32, 0.64, 1.28)
GRILLE_Q_JOUR = (0.0, 0.1, 0.3)

_G = np.linspace(-4.0, 4.0, 81)  # grille du moteur et de l'API principale


# ---------------------------------------------------------------------------
# Oubli (condition supplémentaire) : les gains appris décroissent entre deux sessions
# ---------------------------------------------------------------------------


# Réglages figés (graine 99, docs/modele_apprenant.md 3.1) ; q_jour n'est gardé que comme variante (iv-b).
FIGES = {
    "hierarchique": Reglages(tau=0.9, q_reponse=0.0, q_jour=0.0),
    "dynamique_pratique": Reglages(tau=1.3, q_reponse=0.64, q_jour=0.0),
    "dynamique_temps": Reglages(tau=1.3, q_reponse=0.64, q_jour=0.1),
}


def oublier(eleve, initial, jours: float, rng: np.random.Generator) -> None:
    """Fait décroître les gains appris depuis l'état initial, demi-vie DEMI_VIE jours.

    Dérive : theta_k revient vers sa valeur initiale ; PFA : les compteurs de
    réussites et d'échecs décroissent ; BKT : un chapitre APPRIS (non maîtrisé au
    départ) est oublié avec la probabilité 1 - f. Le modèle statique n'a rien à oublier.
    """
    if jours <= 0:
        return
    f = 0.5 ** (jours / DEMI_VIE)
    if isinstance(eleve, DriftStudent):
        eleve.theta[:] = initial.theta + (eleve.theta - initial.theta) * f
    elif isinstance(eleve, PFAStudent):
        eleve.successes *= f
        eleve.failures *= f
    elif isinstance(eleve, BKTStudent):
        appris = eleve.known & ~initial.known
        eleve.known[appris & (rng.random(len(eleve.known)) >= f)] = False


# ---------------------------------------------------------------------------
# Parcours d'un élève sur plusieurs sessions
# ---------------------------------------------------------------------------


def _sous_banque(full: ItemBank, indices: np.ndarray) -> ItemBank:
    return ItemBank(a=full.a[indices], b=full.b[indices], c=full.c[indices], chapter=full.chapter[indices])


def parcours(model_name: str, bank, index: int, seed: int, oubli: bool, n_sessions: int, lecons: bool,
             bras: str = "froid", reglages: Reglages | None = None) -> dict:
    """Simule un élève : diagnostic, n_sessions d'entraînement, diagnostic.

    bras = "froid" : la politique ne voit que la session en cours (production) ;
    « a_priori » : elle reçoit les a priori du modèle d'apprenant calculés sur les
    sessions précédentes (et le diagnostic), comme le ferait l'API principale ;
    « placebo » : mêmes a priori, mais permutés au hasard entre chapitres à chaque
    session (même niveau global, même confiance, information par chapitre
    détruite). Mêmes flux aléatoires dans tous les bras (nombres aléatoires communs).
    """
    n_banks = N_BANQUES
    model = MODELS[model_name]
    eleve = model.draw(student_rng(seed, model_name, index, STREAM_PARAMS), True, bank.n_chapters)
    initial = eleve.copy()
    n_items = len(bank.b)
    u_pre = student_rng(seed, model_name, index, STREAM_PRE).random(n_items)
    u_resp = student_rng(seed, model_name, index, STREAM_RESP).random(n_items)
    u_learn = student_rng(seed, model_name, index, STREAM_LEARN).random(n_items)
    u_post = student_rng(seed, model_name, index, STREAM_POST).random(n_items)
    rng_policy = student_rng(seed, model_name, index, STREAM_POLICY)
    rng_cal = student_rng(seed, model_name, index, STREAM_CALENDRIER)
    rng_oubli = student_rng(seed, model_name, index, STREAM_OUBLI)

    full = bank.annotated(SIGMA)
    pre_a = (index // n_banks) % 2 == 0
    pre_form, post_form = (bank.form_a, bank.form_b) if pre_a else (bank.form_b, bank.form_a)
    ecarts = 1.0 + rng_cal.exponential(3.0, size=n_sessions + 1)  # jours entre deux sessions
    jours = np.concatenate([[0.0], np.cumsum(ecarts)])
    chapitres_lecon = rng_cal.integers(0, bank.n_chapters, size=n_sessions)
    mode_lecon = rng_cal.random(n_sessions) < 0.5

    ev = {"item": [], "y": [], "jour": [], "session": [], "pos": []}
    apprenant = Apprenant(range(bank.n_chapters), reglages) if bras in ("a_priori", "placebo") else None
    rng_placebo = student_rng(seed, model_name, index, STREAM_PLACEBO)

    def noter(item: int, y: float, jour: float, session: int, pos: int) -> None:
        ev["item"].append(item)
        ev["y"].append(y)
        ev["jour"].append(jour)
        ev["session"].append(session)
        ev["pos"].append(pos)
        if apprenant is not None:
            apprenant.observer(1.0, float(full.b[item]), GUESS, int(bank.chapter[item]), y, jour)

    def test(form: np.ndarray, u: np.ndarray, jour: float, session: int) -> tuple[float, float]:
        p = eleve.p_correct(bank.b[form], bank.chapter[form])
        ys = (u[form] < p).astype(float)
        for pos, (item, y) in enumerate(zip(form.tolist(), ys.tolist())):
            noter(item, y, jour, session, pos)
        return float(100.0 * ys.mean()), float(100.0 * p.mean())

    pre_obs, pre_exp = test(pre_form, u_pre, 0.0, 0)
    deja: set[int] = set()
    reponses_entr: list[float] = []
    for s in range(n_sessions):
        jour = float(jours[s + 1])
        if oubli:
            oublier(eleve, initial, jour - float(jours[s]), rng_oubli)
        restants = np.array([i for i in bank.practice.tolist() if i not in deja])
        if lecons and mode_lecon[s]:
            dans = restants[bank.chapter[restants] == chapitres_lecon[s]]
            if dans.size:
                restants = dans
        sous = _sous_banque(full, restants)
        prior = None
        if apprenant is not None:
            prior = {k: apprenant.niveau(k, jour) for k in np.unique(sous.chapter).tolist()}
            g_moy, g_sd = apprenant.niveau_global(jour)
            if bras == "placebo":
                valeurs = list(prior.values())
                prior = {k: valeurs[i] for k, i in zip(prior, rng_placebo.permutation(len(valeurs)))}
        asked: list[int] = []
        resp: list[float] = []
        for pos in range(min(TAILLE_SESSION, len(restants))):
            if prior is None:
                theta = estimate_eap(sous, asked, resp).theta
            else:
                theta = estimate_eap(sous, asked, resp, prior_mean=g_moy, prior_sd=max(g_sd, SD_PRIOR_MIN)).theta
            local = select_training_multi(sous, asked, resp, theta, rng_policy, target_probability=CIBLE,
                                          chapter_prior=prior)
            item = int(restants[local])
            y = eleve.answer(float(bank.b[item]), int(bank.chapter[item]), float(u_resp[item]), float(u_learn[item]))
            asked.append(local)
            resp.append(y)
            reponses_entr.append(y)
            deja.add(item)
            noter(item, y, jour, s + 1, pos)
    jour_post = float(jours[n_sessions + 1])
    if oubli:
        oublier(eleve, initial, jour_post - float(jours[n_sessions]), rng_oubli)
    post_obs, post_exp = test(post_form, u_post, jour_post, n_sessions + 1)
    return {
        **{k: np.asarray(v) for k, v in ev.items()},
        "pre_obs": pre_obs, "pre_exp": pre_exp, "post_obs": post_obs, "post_exp": post_exp,
        "reussite": float(np.mean(reponses_entr)) if reponses_entr else float("nan"),
    }


# ---------------------------------------------------------------------------
# Méthodes de prédiction (chacune ne voit que les réponses antérieures)
# ---------------------------------------------------------------------------


def _predictive(log_post: np.ndarray, a: float, b: float, c: float) -> float:
    w = np.exp(log_post - log_post.max())
    return float(np.sum(w * probability(_G, a, b, c)) / w.sum())


def _log_vrais(a: float, b: float, c: float, y: float) -> np.ndarray:
    p = probability(_G, a, b, c)
    return np.log(p) if y == 1.0 else np.log1p(-p)


def predire_session_froide(ev: dict, full: ItemBank) -> np.ndarray:
    out = np.zeros(len(ev["y"]))
    for i in range(len(out)):
        if i == 0 or ev["session"][i] != ev["session"][i - 1]:
            glob = -0.5 * _G**2
            par_ch: dict[int, np.ndarray] = {}
        item, k = int(ev["item"][i]), int(full.chapter[ev["item"][i]])
        a, b, c = float(full.a[item]), float(full.b[item]), float(full.c[item])
        w = np.exp(glob - glob.max())
        theta_s = float(np.sum(w * _G) / w.sum())
        log_post = -0.5 * ((_G - theta_s) / 0.5) ** 2 + par_ch.get(k, 0.0)
        out[i] = _predictive(log_post, a, b, c)
        ll = _log_vrais(a, b, c, float(ev["y"][i]))
        glob = glob + ll
        par_ch[k] = par_ch.get(k, 0.0) + ll
    return out


def predire_statique(ev: dict, full: ItemBank) -> np.ndarray:
    out = np.zeros(len(ev["y"]))
    par_ch: dict[int, np.ndarray] = {}
    for i in range(len(out)):
        item, k = int(ev["item"][i]), int(full.chapter[ev["item"][i]])
        a, b, c = float(full.a[item]), float(full.b[item]), float(full.c[item])
        log_post = par_ch.get(k, -0.5 * _G**2)
        out[i] = _predictive(log_post, a, b, c)
        par_ch[k] = log_post + _log_vrais(a, b, c, float(ev["y"][i]))
    return out


def predire_apprenant(ev: dict, full: ItemBank, reglages: Reglages) -> np.ndarray:
    out = np.zeros(len(ev["y"]))
    apprenant = Apprenant(reglages=reglages)
    for i in range(len(out)):
        item, k = int(ev["item"][i]), int(full.chapter[ev["item"][i]])
        a, b, c, jour = float(full.a[item]), float(full.b[item]), float(full.c[item]), float(ev["jour"][i])
        out[i] = apprenant.predire(a, b, c, k, jour)
        apprenant.observer(a, b, c, k, float(ev["y"][i]), jour)
    return out


def log_loss(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return -(y * np.log(p) + (1 - y) * np.log1p(-p))


# ---------------------------------------------------------------------------
# Lots (fonctions de premier niveau pour le mode spawn de Windows)
# ---------------------------------------------------------------------------


def grille_reglages() -> list[Reglages]:
    return [Reglages(tau=t, q_reponse=qr, q_jour=qj)
            for t, qr, qj in itertools.product(GRILLE_TAU, GRILLE_Q_REPONSE, GRILLE_Q_JOUR)]


def lot_reglage(tache: tuple) -> tuple:
    """Somme des log-loss de chaque réglage de la grille, sur un lot d'élèves (graine de réglage)."""
    (modele, condition), debut, fin, seed = tache
    bank_list = banks(seed, N_BANQUES, "reelle")
    grille = grille_reglages()
    sommes = np.zeros(len(grille))
    n = 0
    for index in range(debut, fin):
        bank = bank_list[index % N_BANQUES]
        ev = parcours(modele, bank, index, seed, condition == "avec_oubli", SESSIONS_PREDICTION, True)
        full = bank.annotated(SIGMA)
        for j, r in enumerate(grille):
            sommes[j] += log_loss(predire_apprenant(ev, full, r), ev["y"]).sum()
        n += len(ev["y"])
    return (modele, condition), sommes, n


def lot_prediction(tache: tuple) -> tuple:
    """Prédictions de toutes les méthodes sur un lot d'élèves."""
    (modele, condition), debut, fin, seed, reglages = tache
    bank_list = banks(seed, N_BANQUES, "reelle")
    morceaux = {m: [] for m in METHODES}
    y, eleve, debut_session = [], [], []
    for index in range(debut, fin):
        bank = bank_list[index % N_BANQUES]
        ev = parcours(modele, bank, index, seed, condition == "avec_oubli", SESSIONS_PREDICTION, True)
        full = bank.annotated(SIGMA)
        morceaux["session_froide"].append(predire_session_froide(ev, full))
        morceaux["statique_chapitre"].append(predire_statique(ev, full))
        for m in ("hierarchique", "dynamique_pratique", "dynamique_temps"):
            morceaux[m].append(predire_apprenant(ev, full, reglages[m]))
        y.append(ev["y"])
        eleve.append(np.full(len(ev["y"]), index))
        debut_session.append((ev["pos"] == 0) & (ev["session"] >= 1))
    out = {m: np.concatenate(v) for m, v in morceaux.items()}
    out.update(y=np.concatenate(y), eleve=np.concatenate(eleve), debut=np.concatenate(debut_session))
    return (modele, condition), debut, out


def lot_aval(tache: tuple) -> tuple:
    """Pré-test, entraînement (froid, a priori, placebo), post-test : mêmes élèves dans tous les bras."""
    (modele, condition), debut, fin, seed, reglages = tache
    bank_list = banks(seed, N_BANQUES, "reelle")
    champs = ("pre_obs", "pre_exp", "post_obs", "post_exp", "reussite")
    out = {bras: {c: np.zeros(fin - debut) for c in champs} for bras in BRAS}
    for ligne, index in enumerate(range(debut, fin)):
        bank = bank_list[index % N_BANQUES]
        for bras in BRAS:
            r = parcours(modele, bank, index, seed, condition == "avec_oubli", SESSIONS_AVAL, False, bras, reglages)
            for c in champs:
                out[bras][c][ligne] = r[c]
    return (modele, condition), debut, out


def _executer(fonction, taches: list, workers: int) -> list:
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(fonction, taches))


def _taches(n: int, taille: int, extra: tuple, modeles: tuple = MODELES) -> list:
    return [((m, c), s, min(s + taille, n), *extra) for m in modeles for c in CONDITIONS for s in range(0, n, taille)]


# ---------------------------------------------------------------------------
# Statistiques
# ---------------------------------------------------------------------------


def auc(p: np.ndarray, y: np.ndarray) -> float:
    """Aire sous la courbe ROC (statistique de Mann-Whitney, rangs moyens en cas d'égalité)."""
    ordre = np.argsort(p, kind="stable")
    rangs = np.empty(len(p))
    p_tries = p[ordre]
    i = 0
    while i < len(p):
        j = i
        while j + 1 < len(p) and p_tries[j + 1] == p_tries[i]:
            j += 1
        rangs[ordre[i: j + 1]] = 0.5 * (i + j) + 1.0
        i = j + 1
    n1 = y.sum()
    n0 = len(y) - n1
    return float((rangs[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def fiabilite(p: np.ndarray, y: np.ndarray, n_classes: int = 10) -> tuple[float, list[dict]]:
    """ECE et classes de fiabilité (largeur égale sur [0, 1])."""
    classe = np.minimum((p * n_classes).astype(int), n_classes - 1)
    ece, lignes = 0.0, []
    for k in range(n_classes):
        dans = classe == k
        if not dans.any():
            continue
        p_moy, y_moy = float(p[dans].mean()), float(y[dans].mean())
        ece += dans.mean() * abs(p_moy - y_moy)
        lignes.append({"classe": f"[{k / n_classes:.1f} ; {(k + 1) / n_classes:.1f}[", "n": int(dans.sum()),
                       "p_moyenne": r4(p_moy), "taux_reussite": r4(y_moy)})
    return float(ece), lignes


def ic_diff_logloss(ll_a: np.ndarray, ll_b: np.ndarray, eleve: np.ndarray, n_boot: int, seed: int) -> tuple:
    """IC 95 % bootstrap (rééchantillonnage des ÉLÈVES) de la différence de log-loss moyenne a - b."""
    ids, inv = np.unique(eleve, return_inverse=True)
    sa = np.bincount(inv, weights=ll_a)
    sb = np.bincount(inv, weights=ll_b)
    n = np.bincount(inv).astype(float)
    idx = np.random.default_rng([seed, len(ids)]).integers(0, len(ids), size=(n_boot, len(ids)))
    diff = (sa[idx].sum(1) - sb[idx].sum(1)) / n[idx].sum(1)
    return float((sa.sum() - sb.sum()) / n.sum()), *np.percentile(diff, [2.5, 97.5]).tolist()


def r4(x: float) -> float:
    return round(float(x), 4)


def ecrire_csv(chemin: Path, lignes: list[dict]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]))
        w.writeheader()
        w.writerows(lignes)


# ---------------------------------------------------------------------------
# Blocs
# ---------------------------------------------------------------------------


def regler(n: int, workers: int) -> tuple[dict[str, Reglages], list[dict]]:
    """Grille de réglage sur la graine 99 ; meilleur réglage de chaque famille, log-loss mise en commun."""
    grille = grille_reglages()
    sommes: dict[tuple, np.ndarray] = {}
    comptes: dict[tuple, int] = {}
    for cle, s, k in _executer(lot_reglage, _taches(n, 25, (GRAINE_REGLAGE,)), workers):
        sommes[cle] = sommes.get(cle, 0) + s
        comptes[cle] = comptes.get(cle, 0) + k
    moyennes = {cle: sommes[cle] / comptes[cle] for cle in sommes}  # log-loss moyenne par cellule

    def objectif(conditions: tuple) -> np.ndarray:
        cles = [c for c in moyennes if c[1] in conditions]
        return np.mean([moyennes[c] for c in cles], axis=0)

    tous = objectif(CONDITIONS)
    familles = {
        "hierarchique": [j for j, r in enumerate(grille) if r.q_reponse == 0 and r.q_jour == 0],
        "dynamique_pratique": [j for j, r in enumerate(grille) if r.q_jour == 0],
        "dynamique_temps": list(range(len(grille))),
    }
    choix = {f: grille[min(js, key=lambda j: tous[j])] for f, js in familles.items()}
    sans, avec = objectif(("sans_oubli",)), objectif(("avec_oubli",))
    lignes = []
    for j, r in enumerate(grille):
        lignes.append({"tau": r.tau, "q_reponse": r.q_reponse, "q_jour": r.q_jour,
                       "logloss_commune": r4(tous[j]), "logloss_sans_oubli": r4(sans[j]),
                       "logloss_avec_oubli": r4(avec[j]),
                       "choisi_pour": ";".join(f for f, rr in choix.items() if rr == r)})
    return choix, lignes


def predire(n: int, workers: int, reglages: dict[str, Reglages], n_boot: int,
            graine: int) -> tuple[list[dict], list[dict]]:
    parts: dict[tuple, list] = {}
    for cle, debut, out in _executer(lot_prediction, _taches(n, 25, (graine, reglages)), workers):
        parts.setdefault(cle, []).append((debut, out))
    lignes, fiab = [], []
    for (modele, condition), morceaux in sorted(parts.items(), key=lambda kv: (MODELES.index(kv[0][0]), kv[0][1])):
        morceaux = [o for _, o in sorted(morceaux, key=lambda m: m[0])]
        d = {k: np.concatenate([o[k] for o in morceaux]) for k in morceaux[0]}
        y = d["y"]
        ref = log_loss(d["statique_chapitre"], y)
        hier = log_loss(d["hierarchique"], y)
        froid = log_loss(d["session_froide"], y)
        q1, e1 = d["debut"], d["eleve"][d["debut"]]
        for m in METHODES:
            ll = log_loss(d[m], y)
            ece, classes = fiabilite(d[m], y)
            diff, bas, haut = ic_diff_logloss(ll, ref, d["eleve"], n_boot, graine)
            diff_h, bas_h, haut_h = ic_diff_logloss(ll, hier, d["eleve"], n_boot, graine)
            q1_h = ic_diff_logloss(ll[q1], hier[q1], e1, n_boot, graine)
            q1_f = ic_diff_logloss(ll[q1], froid[q1], e1, n_boot, graine)
            lignes.append({
                "modele": modele, "condition": condition, "methode": m,
                "eleves": len(np.unique(d["eleve"])), "reponses": len(y),
                "logloss": r4(ll.mean()), "auc": r4(auc(d[m], y)), "ece": r4(ece),
                "logloss_1re_question_session": r4(ll[d["debut"]].mean()),
                "diff_logloss_vs_statique": r4(diff), "ic_bas": r4(bas), "ic_haut": r4(haut),
                "diff_logloss_vs_hierarchique": round(diff_h, 5), "ic_h_bas": round(bas_h, 5),
                "ic_h_haut": round(haut_h, 5),
                "q1_diff_vs_hierarchique": round(q1_h[0], 5), "q1_ic_h_bas": round(q1_h[1], 5),
                "q1_ic_h_haut": round(q1_h[2], 5),
                "q1_diff_vs_froide": round(q1_f[0], 5), "q1_ic_f_bas": round(q1_f[1], 5),
                "q1_ic_f_haut": round(q1_f[2], 5),
            })
            fiab += [{"modele": modele, "condition": condition, "methode": m, **c} for c in classes]
    return lignes, fiab


def aval(n: int, workers: int, reglage: Reglages, n_boot: int, graine: int) -> list[dict]:
    parts: dict[tuple, list] = {}
    for cle, debut, out in _executer(lot_aval, _taches(n, 25, (graine, reglage), MODELES_AVAL), workers):
        parts.setdefault(cle, []).append((debut, out))
    lignes = []
    for (modele, condition), morceaux in sorted(parts.items(), key=lambda kv: (MODELES.index(kv[0][0]), kv[0][1])):
        morceaux = [o for _, o in sorted(morceaux, key=lambda m: m[0])]
        d = {bras: {c: np.concatenate([o[bras][c] for o in morceaux]) for c in morceaux[0][bras]}
             for bras in BRAS}
        k = len(d["froid"]["pre_obs"])
        idx = np.random.default_rng([graine, k]).integers(0, k, size=(n_boot, k))

        def boot(bras: str, champ: str) -> np.ndarray:
            pre = d[bras][f"pre_{champ}"][idx].mean(1)
            return (d[bras][f"post_{champ}"][idx].mean(1) - pre) / (100.0 - pre)

        ligne = {"modele": modele, "condition": condition, "eleves": k}
        for champ in ("obs", "exp"):
            for bras in BRAS:
                ligne[f"hake_{champ}_{bras}"] = r4(hake(d[bras][f"pre_{champ}"], d[bras][f"post_{champ}"]))
            for bras in ("a_priori", "placebo"):
                diff = boot(bras, champ) - boot("froid", champ)
                nom = f"diff_{champ}" if bras == "a_priori" else f"placebo_{champ}"
                ligne[nom] = r4(ligne[f"hake_{champ}_{bras}"] - ligne[f"hake_{champ}_froid"])
                ligne[f"{nom}_ic_bas"], ligne[f"{nom}_ic_haut"] = (r4(v) for v in np.percentile(diff, [2.5, 97.5]))
        for bras in BRAS:
            ligne[f"reussite_entr_{bras}"] = r4(np.nanmean(d[bras]["reussite"]))
        lignes.append(ligne)
    return lignes


NOMS = {"session_froide": "(i) session à froid", "statique_chapitre": "(ii) statique par chapitre",
        "hierarchique": "(iii) hiérarchique", "dynamique_pratique": "(iv-a) dynamique, pratique",
        "dynamique_temps": "(iv-b) dynamique, pratique + temps"}


def figure(lignes: list[dict], dossier: Path) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    methodes = [m for m in METHODES if m != "statique_chapitre"]
    couleurs = {"session_froide": "#9a9a9a", "hierarchique": "#4c72b0", "dynamique_pratique": "#55a868",
                "dynamique_temps": "#c44e52"}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for ax, condition in zip(axes, CONDITIONS):
        for j, m in enumerate(methodes):
            ls = [l for l in lignes if l["condition"] == condition and l["methode"] == m]
            x = np.arange(len(ls)) + (j - 1.5) * 0.18
            y = np.array([l["diff_logloss_vs_statique"] for l in ls])
            err = np.array([[l["diff_logloss_vs_statique"] - l["ic_bas"], l["ic_haut"] - l["diff_logloss_vs_statique"]]
                            for l in ls]).T
            ax.bar(x, y, 0.18, yerr=err, color=couleurs[m], label=NOMS[m], capsize=2)
        ax.axhline(0, color="black", lw=0.8)
        ax.set_xticks(np.arange(len(MODELES)), MODELES, rotation=15)
        ax.set_title("sans oubli" if condition == "sans_oubli" else f"avec oubli (demi-vie {DEMI_VIE:g} j)")
        ax.grid(axis="y", alpha=0.3)
    axes[0].set_ylabel("log-loss − statique par chapitre\n(négatif = meilleur)")
    poignees, etiquettes = axes[0].get_legend_handles_labels()
    fig.legend(poignees, etiquettes, loc="lower center", ncol=4, fontsize=8, frameon=False)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / "modele_apprenant.png"
    fig.savefig(chemin, dpi=150)
    plt.close(fig)
    return chemin


def main() -> None:
    racine = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reglage-eleves", type=int, default=0,
                        help="élèves par cellule pour refaire le réglage (graine 99) ; 0 : réglages figés FIGES")
    parser.add_argument("--graine", type=int, default=GRAINE)
    parser.add_argument("--eleves", type=int, default=400, help="élèves par cellule, prédiction")
    parser.add_argument("--aval-eleves", type=int, default=500, help="élèves par cellule, effet en aval")
    parser.add_argument("--boot", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    parser.add_argument("--out", type=Path, default=racine / "results")
    parser.add_argument("--figures", type=Path, default=racine.parents[1] / "docs" / "figures")
    args = parser.parse_args()

    t0 = time.perf_counter()
    if args.reglage_eleves > 0:
        choix, lignes_reglage = regler(args.reglage_eleves, args.workers)
        ecrire_csv(args.out / "modele_apprenant_reglage.csv", lignes_reglage)
    else:
        choix = FIGES
    t1 = time.perf_counter()
    print(f"réglage ({t1 - t0:.0f} s) :", {f: (r.tau, r.q_reponse, r.q_jour) for f, r in choix.items()})

    lignes, fiab = predire(args.eleves, args.workers, choix, args.boot, args.graine)
    ecrire_csv(args.out / "modele_apprenant_prediction.csv", lignes)
    ecrire_csv(args.out / "modele_apprenant_fiabilite.csv", fiab)
    t2 = time.perf_counter()
    print(f"prédiction ({t2 - t1:.0f} s)")
    for l in lignes:
        print(l)

    lignes_aval = aval(args.aval_eleves, args.workers, choix["dynamique_pratique"], args.boot, args.graine)
    ecrire_csv(args.out / "modele_apprenant_aval.csv", lignes_aval)
    t3 = time.perf_counter()
    print(f"aval ({t3 - t2:.0f} s)")
    for l in lignes_aval:
        print(l)
    print("figure :", figure(lignes, args.figures))
    print(f"durée totale : {t3 - t0:.0f} s sur {args.workers} processus")


if __name__ == "__main__":
    main()
