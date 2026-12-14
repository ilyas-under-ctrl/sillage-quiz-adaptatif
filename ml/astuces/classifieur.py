"""Tâche B — prédire les astuces (identifiants de la taxonomie) d'une question à partir de son
ÉNONCÉ seul (contexte + énoncé + propositions : ce que l'application connaît d'une question neuve).

Représentations / modèles comparés, tous évalués de la même façon :
  frequence        astuces les plus fréquentes de la famille (plancher)
  tfidf_lr         TF-IDF mots + caractères, régression logistique un-contre-tous
  knn_e5b/e5l      vote des k plus proches voisins (plongements e5 de l'énoncé) : « ce que font
                   déjà les plongements »
  lr_e5b/e5l       régression logistique sur plongements e5 gelés
  latex_lr         traits LaTeX/unités seuls ; tfidf_latex_lr, e5b_latex_lr : concaténés
  e5b_affine       multilingual-e5-base affiné avec une tête de classification (--affiner, GPU)
Borne haute (circulaire : les étiquettes argent ont été extraites des corrigés) : mêmes modèles
sur énoncé + corrigé (--avec-solution).

Protocole : validation croisée à 5 plis groupés (doublons de analyse.json + questions d'un même
exercice dans le même pli). Dans chaque pli, l'hyperparamètre (C ou k) et le seuil de décision τ
sont choisis sur une validation interne prise dans les plis d'entraînement seulement. Une question
reçoit les astuces de score >= τ, et au moins la meilleure. Les astuces de l'autre famille de
matière sont masquées (la matière d'une question est connue).

Métriques : micro-F1, macro-F1 (astuces à >= 5 questions), précision@1 sur l'astuce clé,
rappel@3. Contrôle : même banc pour le chapitre (étiquette fiable du pipeline), à comparer au
kNN documenté (58,9 % sur le jeu de référence ; 73,1 % leave-one-out dans analyse.json).

Usage (depuis la racine) :
  python -m ml.astuces.classifieur [--etiquettes data/astuces/etiquettes.json] [--avec-solution]
  python -m ml.astuces.classifieur --affiner --smoke          # test CPU du modèle affiné
  python -m ml.astuces.classifieur --affiner                  # vraie passe (GPU libre)
  python -m ml.astuces.classifieur --gold-questions chemin.json  # étalon indépendant
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
from scipy import sparse

from ml.astuces import commun as C

ETIQ_DEFAUT = C.ROOT / "data" / "astuces" / "etiquettes.json"
ETIQ_PROVISOIRES = C.RESULTATS / "etiquettes_provisoires.json"
MIN_MACRO = 5
GRILLE_TAU = np.round(np.linspace(0.02, 0.96, 48), 3)


# ---------------------------------------------------------------- métriques


def predire(S: np.ndarray, tau: float) -> np.ndarray:
    """Astuces de score >= τ, et toujours la meilleure (une question a au moins une astuce)."""
    P = S >= tau
    P[np.arange(len(S)), S.argmax(1)] = True
    return P


def micro_f1(Y: np.ndarray, P: np.ndarray) -> float:
    vp = np.sum(P & Y)
    d = P.sum() + Y.sum()
    return float(2 * vp / d) if d else 0.0


def macro_f1(Y: np.ndarray, P: np.ndarray, colonnes: np.ndarray | None = None) -> float:
    cols = np.arange(Y.shape[1]) if colonnes is None else np.asarray(colonnes)
    if len(cols) == 0:
        return float("nan")
    vp = np.sum(P[:, cols] & Y[:, cols], 0)
    d = P[:, cols].sum(0) + Y[:, cols].sum(0)
    return float(np.mean(np.where(d > 0, 2 * vp / np.maximum(d, 1), 0.0)))


def precision_a_1(Ycle: np.ndarray, S: np.ndarray) -> float:
    """Sur les questions qui ont une astuce clé dans la taxonomie : la 1re prédite est-elle clé ?"""
    lignes = Ycle.any(1)
    if not lignes.any():
        return float("nan")
    top = S[lignes].argmax(1)
    return float(np.mean(Ycle[lignes][np.arange(lignes.sum()), top]))


def rappel_a_3(Y: np.ndarray, S: np.ndarray) -> float:
    lignes = Y.any(1)
    if not lignes.any():
        return float("nan")
    top3 = np.argsort(-S[lignes], axis=1)[:, :3]
    Yl = Y[lignes]
    trouves = np.take_along_axis(Yl, top3, axis=1).sum(1)
    return float(np.mean(trouves / Yl.sum(1)))


def metriques(Y, Ycle, S, P, colonnes_macro) -> dict:
    return {"micro_f1": micro_f1(Y, P), "macro_f1": macro_f1(Y, P, colonnes_macro),
            "p1_cle": precision_a_1(Ycle, S), "r3": rappel_a_3(Y, S),
            "etiquettes_par_question": float(P.sum(1).mean())}


# ---------------------------------------------------------------- traits LaTeX


TRAITS_LATEX = {
    "integrale": r"\\int|int[ée]grale", "limite": r"\\lim\b|limite", "somme": r"\\sum", "produit": r"\\prod",
    "fraction": r"\\frac", "racine": r"\\sqrt", "ln_log": r"\\ln\b|\\log\b|\bln\b|\blog\b",
    "exp": r"\\exp\b|\be\^|\bexp\b", "puissance": r"\^", "indice": r"_", "vecteur": r"\\vec\b|\\overrightarrow",
    "complexe": r"\\mathbb\{C\}|\\bar\{z|\barg\b|\bmodule\b|\bi\^2|affixe", "binome": r"\\binom|\\dbinom|C_\{?\d",
    "derivee": r"f'|\\prime|\\frac\{d|d[ée]riv", "proba": r"\bP\(|probabilit|\\mathbb\{P\}|al[ée]atoire",
    "infini": r"\\infty", "fleche": r"\\to\b|\\rightarrow|\\longrightarrow", "trigo": r"\\sin|\\cos|\\tan|arctan",
    "pi": r"\\pi", "egalite": r"=", "inegalite": r"\\leq?|\\geq?|<|>|\\leqslant|\\geqslant",
    "ensemble": r"\\mathbb\{[NZQR]\}|\\in\b|\\subset", "matrice": r"pmatrix|matrice", "suite": r"u_\{?n|\bsuite",
    "valeur_abs": r"\\left\||\|", "nombres": r"\d+(?:[.,]\d+)?", "puiss10": r"10\^\{?-?\d", "pourcent": r"%",
    "u_vitesse": r"m\s*/\s*s|m\.s\^\{?-1|km\s*/\s*h", "u_force": r"\bN\b|newton", "u_energie": r"\bk?J\b|\bM?eV\b|joule",
    "u_puissance": r"\bk?W\b|watt", "u_tension": r"\b[mk]?V\b|volt", "u_courant": r"\bm?A\b|amp[eè]re",
    "u_resistance": r"\\Omega|Ω|ohm", "u_frequence": r"Hz|hertz", "u_capacite": r"\b[mµμnp]?F\b|\\mu\s*F|condensateur",
    "u_inductance": r"\bm?H\b|bobine", "u_masse": r"\bk?g\b", "u_longueur": r"\b[cmnk]?m\b",
    "u_temps": r"\bm?s\b|\bmin\b", "u_mol": r"\bmol\b", "u_pression": r"\bh?Pa\b|\bbar\b",
    "u_temperature": r"°C|\bK\b|kelvin", "u_angle": r"\\circ|°|\brad\b", "u_radioactif": r"\bBq\b|becquerel|noyau",
    "u_champ": r"\bm?T\b|tesla|champ", "u_concentration": r"mol\s*/\s*L|mol\.L|\bg\s*/\s*L|\bpH\b",
    "optique": r"lentille|focale|dioptrie|\\lambda|longueur d'onde", "onde": r"onde|c[ée]l[ée]rit[ée]",
}
_TRAITS_RE = {k: re.compile(v) for k, v in TRAITS_LATEX.items()}


def traits_latex(texte: str) -> np.ndarray:
    v = [len(r.findall(texte)) for r in _TRAITS_RE.values()]
    v += [len(texte), texte.count("$")]
    return np.log1p(np.array(v, dtype=np.float64))


# ---------------------------------------------------------------- estimateurs


def lr_multilabel(Xtr, Ytr: np.ndarray, Xte, C_reg: float = 1.0) -> np.ndarray:
    """Régression logistique un-contre-tous (liblinear, une par étiquette, poids équilibrés
    positifs/négatifs). Une étiquette sans positif à l'entraînement reçoit un score nul.
    Retourne P(étiquette) sur Xte."""
    from sklearn.linear_model import LogisticRegression

    P = np.zeros((Xte.shape[0], Ytr.shape[1]))
    for l in np.flatnonzero(Ytr.any(0) & ~Ytr.all(0)):
        clf = LogisticRegression(C=C_reg, solver="liblinear", class_weight="balanced", max_iter=500)
        clf.fit(Xtr, Ytr[:, l])
        P[:, l] = clf.predict_proba(Xte)[:, 1]
    return P


def knn_scores(Xtr: np.ndarray, Ytr: np.ndarray, Xte: np.ndarray, k: int,
               fam_tr: np.ndarray, fam_te: np.ndarray) -> np.ndarray:
    """Vote des k voisins les plus proches (cosinus, même famille), pondéré par la similarité."""
    S = Xte @ Xtr.T
    S[fam_te[:, None] != fam_tr[None, :]] = -np.inf
    k = min(k, Xtr.shape[0])
    voisins = np.argpartition(-S, k - 1, axis=1)[:, :k]
    sims = np.maximum(np.take_along_axis(S, voisins, 1), 0)
    sims[~np.isfinite(sims)] = 0
    votes = np.einsum("ik,ikl->il", sims, Ytr[voisins].astype(np.float64))
    return votes / np.maximum(sims.sum(1, keepdims=True), 1e-9)


def frequence_scores(Ytr: np.ndarray, n_te: int) -> np.ndarray:
    return np.tile(Ytr.mean(0), (n_te, 1))


# ---------------------------------------------------------------- représentations


class Representation:
    """Construit (Xtr, Xte) à partir d'indices ; tout ce qui s'ajuste (TF-IDF, normalisation) est
    ajusté sur l'entraînement seulement."""

    def __init__(self, nom: str, textes: list[str], plongements: dict[str, np.ndarray], latex: np.ndarray):
        self.nom, self.textes, self.plongements, self.latex = nom, textes, plongements, latex

    def tfidf(self, tr, te):
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.preprocessing import normalize
        mots = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True, min_df=2,
                               max_features=4000, token_pattern=r"(?u)\\?\b\w+\b", strip_accents="unicode")
        cars = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, min_df=2,
                               max_features=8000)
        ttr = [self.textes[i] for i in tr]
        tte = [self.textes[i] for i in te]
        Xtr = sparse.hstack([mots.fit_transform(ttr), cars.fit_transform(ttr)]).tocsr()
        Xte = sparse.hstack([mots.transform(tte), cars.transform(tte)]).tocsr()
        return normalize(Xtr), normalize(Xte)

    def latex_std(self, tr, te):
        mu, sd = self.latex[tr].mean(0), self.latex[tr].std(0) + 1e-6
        return (self.latex[tr] - mu) / sd, (self.latex[te] - mu) / sd

    def __call__(self, tr: np.ndarray, te: np.ndarray):
        parties = self.nom.split("+")
        blocs_tr, blocs_te = [], []
        for p in parties:
            if p == "tfidf":
                a, b = self.tfidf(tr, te)
            elif p == "latex":
                a, b = self.latex_std(tr, te)
                a, b = a / np.sqrt(a.shape[1]), b / np.sqrt(a.shape[1])  # même échelle qu'un bloc normé
            else:
                a, b = self.plongements[p][tr], self.plongements[p][te]
            blocs_tr.append(a)
            blocs_te.append(b)
        if len(blocs_tr) == 1:
            return blocs_tr[0], blocs_te[0]
        if any(sparse.issparse(b) for b in blocs_tr):
            return sparse.hstack(blocs_tr).tocsr(), sparse.hstack(blocs_te).tocsr()
        return np.hstack(blocs_tr), np.hstack(blocs_te)


# ---------------------------------------------------------------- un modèle, un pli


def _scores(modele: dict, rep: Representation, tr, te, Y, fam_q, hyper):
    if modele["type"] == "frequence":
        return frequence_scores(Y[tr], len(te))
    Xtr, Xte = rep(tr, te)
    if modele["type"] == "knn":
        return knn_scores(Xtr, Y[tr], Xte, hyper, fam_q[tr], fam_q[te])
    return lr_multilabel(Xtr, Y[tr], Xte, C_reg=hyper)


def masquer_famille(S: np.ndarray, fam_q: np.ndarray, fam_l: np.ndarray) -> np.ndarray:
    S = S.copy()
    S[fam_q[:, None] != fam_l[None, :]] = -1.0
    return S


def ajuster_et_predire(modele, rep, tr, te, Y, fam_q, fam_l, groupes, graine=0):
    """Choisit l'hyperparamètre et τ sur une validation interne (groupée) tirée de `tr`, puis
    réentraîne sur tout `tr` et note `te`. Retourne (scores, prédictions, hyper, τ)."""
    plis_int = C.plis_groupes(groupes[tr], 5, graine + 17)
    itr, iva = tr[plis_int != 0], tr[plis_int == 0]
    meilleur = (-1.0, None, None)
    for h in modele["grille"]:
        S = masquer_famille(_scores(modele, rep, itr, iva, Y, fam_q, h), fam_q[iva], fam_l)
        for tau in GRILLE_TAU:
            f = micro_f1(Y[iva], predire(S, tau))
            if f > meilleur[0]:
                meilleur = (f, h, tau)
    _, h, tau = meilleur
    S = masquer_famille(_scores(modele, rep, tr, te, Y, fam_q, h), fam_q[te], fam_l)
    return S, predire(S, tau), h, float(tau)


MODELES = {
    "frequence": {"type": "frequence", "rep": "tfidf", "grille": [None]},
    "tfidf_lr": {"type": "lr", "rep": "tfidf", "grille": [1.0, 10.0]},
    "knn_e5b": {"type": "knn", "rep": "e5b", "grille": [5, 10, 20]},
    "knn_e5l": {"type": "knn", "rep": "e5l", "grille": [5, 10, 20]},
    "lr_e5b": {"type": "lr", "rep": "e5b", "grille": [1.0, 10.0]},
    "lr_e5l": {"type": "lr", "rep": "e5l", "grille": [1.0, 10.0]},
    "latex_lr": {"type": "lr", "rep": "latex", "grille": [0.1, 1.0]},
    "tfidf_latex_lr": {"type": "lr", "rep": "tfidf+latex", "grille": [1.0, 10.0]},
    "e5b_latex_lr": {"type": "lr", "rep": "e5b+latex", "grille": [1.0, 10.0]},
}


def validation_croisee(noms_modeles, textes, plongements, latex, Y, Ycle, fam_q, fam_l, groupes,
                       n_plis=5, graine=0) -> list[dict]:
    plis = C.plis_groupes(groupes, n_plis, graine)
    colonnes_macro = np.flatnonzero(Y.sum(0) >= MIN_MACRO)
    lignes = []
    for nom in noms_modeles:
        modele = MODELES[nom]
        if any(p not in ("tfidf", "latex") and p not in plongements for p in modele["rep"].split("+")):
            continue
        rep = Representation(modele["rep"], textes, plongements, latex)
        t0 = time.time()
        S_tout, P_tout = np.zeros(Y.shape), np.zeros(Y.shape, bool)
        par_pli, choix = [], []
        for p in range(n_plis):
            tr, te = np.flatnonzero(plis != p), np.flatnonzero(plis == p)
            S, P, h, tau = ajuster_et_predire(modele, rep, tr, te, Y, fam_q, fam_l, groupes, graine)
            S_tout[te], P_tout[te] = S, P
            par_pli.append(micro_f1(Y[te], P))
            choix.append((h, tau))
        m = metriques(Y, Ycle, S_tout, P_tout, colonnes_macro)
        lignes.append({"modele": nom, **m, "micro_f1_ecart_type": float(np.std(par_pli)),
                       "hyper_tau": ";".join(f"{h}/{t}" for h, t in choix), "secondes": round(time.time() - t0)})
        print(f"  {nom:16s} micro-F1 {m['micro_f1']:.3f}  macro-F1 {m['macro_f1']:.3f}  "
              f"P@1 clé {m['p1_cle']:.3f}  R@3 {m['r3']:.3f}  ({time.time() - t0:.0f} s)", flush=True)
    return lignes


# ---------------------------------------------------------------- chapitres (contrôle)


def banc_chapitres(cles, textes, plongements, latex, chapitres, fam_q, groupes, copies, n_plis=5) -> list[dict]:
    """Classification mono-étiquette du chapitre, mêmes plis groupés. kNN « historique » refait
    à l'identique (k=7, vote pondéré, même matière, copies exclues, leave-one-out) pour se caler
    sur analyse.json, puis kNN et régressions en validation croisée groupée."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import f1_score

    etiquettes = sorted(set(chapitres))
    y = np.array([etiquettes.index(c) for c in chapitres])
    fam_l = np.array([C.famille_chapitre(c) for c in etiquettes])
    Y = np.zeros((len(y), len(etiquettes)), bool)
    Y[np.arange(len(y)), y] = True
    lignes = []

    if "e5b_matiere" in plongements:
        V, mat = plongements["e5b"], plongements["e5b_matiere"]
        S = V @ V.T
        np.fill_diagonal(S, -np.inf)
        S[mat[:, None] != mat[None, :]] = -np.inf
        S[copies] = -np.inf
        voisins = np.argsort(-S, axis=1)[:, :7]
        justes = 0
        for i in range(len(y)):
            votes = Counter()
            for j in voisins[i]:
                if np.isfinite(S[i, j]):
                    votes[y[j]] += max(S[i, j], 0.0)
            justes += bool(votes) and max(votes, key=votes.get) == y[i]
        lignes.append({"modele": "knn_e5b_loo_historique", "exactitude": justes / len(y), "macro_f1": float("nan")})
        print(f"  knn_e5b_loo_historique exactitude {justes / len(y):.3f}", flush=True)

    plis = C.plis_groupes(groupes, n_plis, 0)
    for nom in ("frequence", "tfidf_lr", "knn_e5b", "knn_e5l", "lr_e5b", "lr_e5l", "latex_lr", "tfidf_latex_lr",
                "e5b_latex_lr"):
        modele = MODELES[nom]
        if any(p not in ("tfidf", "latex") and p not in plongements for p in modele["rep"].split("+")):
            continue
        rep = Representation(modele["rep"], textes, plongements, latex)
        pred = np.zeros(len(y), int)
        t0 = time.time()
        for p in range(n_plis):
            tr, te = np.flatnonzero(plis != p), np.flatnonzero(plis == p)
            if modele["type"] == "frequence":
                S = frequence_scores(Y[tr], len(te))
            else:
                Xtr, Xte = rep(tr, te)
                if modele["type"] == "knn":
                    S = knn_scores(Xtr, Y[tr], Xte, 7, fam_q[tr], fam_q[te])
                else:
                    clf = LogisticRegression(C=10.0, max_iter=2000, class_weight="balanced")
                    clf.fit(Xtr, y[tr])
                    S = np.zeros((len(te), len(etiquettes)))
                    S[:, clf.classes_] = clf.predict_proba(Xte)
            S = masquer_famille(S, fam_q[te], fam_l)
            pred[te] = S.argmax(1)
        acc = float(np.mean(pred == y))
        mf1 = float(f1_score(y, pred, average="macro"))
        lignes.append({"modele": nom, "exactitude": acc, "macro_f1": mf1, "secondes": round(time.time() - t0)})
        print(f"  {nom:16s} exactitude {acc:.3f}  macro-F1 {mf1:.3f}  ({time.time() - t0:.0f} s)", flush=True)
    return lignes


# ---------------------------------------------------------------- encodeur affiné


def affiner_e5(textes_tr, Ytr, textes_te, textes_va=None, Yva=None, epoques=8, lot=8, max_len=256,
               lr_encodeur=2e-5, lr_tete=1e-3, appareil=None, geler_plongements=True, graine=0):
    """multilingual-e5-base + tête linéaire, perte BCE pondérée (positifs rares). La matrice de
    plongements des mots (192 M paramètres sur 278 M, vocabulaire multilingue) est gelée par
    défaut : mémoire divisée par ~3, et c'est la partie la moins utile à adapter sur ~1 000 textes.
    Arrêt précoce sur le micro-F1 de validation si elle est fournie. Retourne P(étiquette) sur test."""
    import torch
    from transformers import AutoModel, AutoTokenizer

    torch.manual_seed(graine)
    if appareil is None:
        appareil = "cuda" if torch.cuda.is_available() and C.gpu_libre_mo() >= 2500 else "cpu"
    chemin = C.chemin_modele(C.MODELES["e5b"])
    tok = AutoTokenizer.from_pretrained(chemin)
    encodeur = AutoModel.from_pretrained(chemin).to(appareil)
    if geler_plongements:
        encodeur.embeddings.word_embeddings.weight.requires_grad_(False)
    if appareil == "cuda":
        encodeur.gradient_checkpointing_enable()
    L = Ytr.shape[1]
    tete = torch.nn.Linear(encodeur.config.hidden_size, L).to(appareil)
    pos = torch.tensor(Ytr.sum(0), dtype=torch.float32)
    pos_weight = ((len(Ytr) - pos) / pos.clamp(min=1)).clamp(max=50).to(appareil)
    perte_fn = torch.nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    optim = torch.optim.AdamW([{"params": [p for p in encodeur.parameters() if p.requires_grad], "lr": lr_encodeur},
                               {"params": tete.parameters(), "lr": lr_tete}], weight_decay=0.01)
    amp = appareil == "cuda"
    echelle = torch.amp.GradScaler("cuda", enabled=amp)

    def encoder_lot(textes):
        e = tok(["passage: " + t for t in textes], padding=True, truncation=True, max_length=max_len,
                return_tensors="pt").to(appareil)
        with torch.autocast(appareil, dtype=torch.float16, enabled=amp):
            h = encodeur(**e).last_hidden_state
            m = e["attention_mask"].unsqueeze(-1).to(h.dtype)
            return tete(((h * m).sum(1) / m.sum(1)).float())

    def probas(textes):
        encodeur.eval()
        sorties = []
        with torch.inference_mode():
            for i in range(0, len(textes), lot * 2):
                sorties.append(torch.sigmoid(encoder_lot(textes[i:i + lot * 2])).float().cpu().numpy())
        encodeur.train()
        return np.concatenate(sorties) if sorties else np.zeros((0, L))

    Yt = torch.tensor(Ytr, dtype=torch.float32)
    meilleur, etat = -1.0, None
    rng = np.random.default_rng(graine)
    encodeur.train()
    for ep in range(epoques):
        ordre = rng.permutation(len(textes_tr))
        total = 0.0
        for i in range(0, len(ordre), lot):
            idx = ordre[i:i + lot]
            logits = encoder_lot([textes_tr[j] for j in idx])
            perte = perte_fn(logits, Yt[idx].to(appareil))
            optim.zero_grad()
            echelle.scale(perte).backward()
            echelle.step(optim)
            echelle.update()
            total += float(perte) * len(idx)
        msg = f"    époque {ep + 1}/{epoques} perte {total / len(ordre):.4f}"
        if textes_va is not None and len(textes_va):
            Pva = probas(textes_va)
            f = max(micro_f1(Yva, predire(Pva, t)) for t in GRILLE_TAU)
            msg += f"  micro-F1 val {f:.3f}"
            if f > meilleur:
                meilleur = f
                etat = ({k: v.detach().cpu().clone() for k, v in encodeur.state_dict().items()},
                        {k: v.detach().cpu().clone() for k, v in tete.state_dict().items()})
        print(msg, flush=True)
    if etat is not None:
        encodeur.load_state_dict(etat[0])
        tete.load_state_dict(etat[1])
    P = probas(textes_te)
    Pva = probas(textes_va) if textes_va is not None and len(textes_va) else None
    del encodeur, tete, optim
    if appareil == "cuda":
        torch.cuda.empty_cache()
    return P, Pva


def cv_affine(textes, Y, Ycle, fam_q, fam_l, groupes, smoke=False, n_plis=5, **kw) -> dict:
    """Même protocole que les autres modèles : τ choisi sur la validation interne du pli."""
    plis = C.plis_groupes(groupes, n_plis, 0)
    S_tout, P_tout = np.zeros(Y.shape), np.zeros(Y.shape, bool)
    evalues = np.zeros(len(Y), bool)
    for p in range(1 if smoke else n_plis):
        tr, te = np.flatnonzero(plis != p), np.flatnonzero(plis == p)
        if smoke:
            tr, te = tr[:24], te[:8]
        pi = C.plis_groupes(groupes[tr], 5, 17)
        itr, iva = tr[pi != 0], tr[pi == 0]
        Pte, Pva = affiner_e5([textes[i] for i in itr], Y[itr], [textes[i] for i in te],
                              [textes[i] for i in iva], Y[iva], **kw)
        Sva = masquer_famille(Pva, fam_q[iva], fam_l)
        tau = max(GRILLE_TAU, key=lambda t: micro_f1(Y[iva], predire(Sva, t)))
        S = masquer_famille(Pte, fam_q[te], fam_l)
        S_tout[te], P_tout[te] = S, predire(S, tau)
        evalues[te] = True
    m = metriques(Y[evalues], Ycle[evalues], S_tout[evalues], P_tout[evalues],
                  np.flatnonzero(Y.sum(0) >= MIN_MACRO))
    return {"modele": "e5b_affine" + ("_smoke" if smoke else ""), **m}


# ---------------------------------------------------------------- données


def charger_cible(chemin: Path, questions: dict):
    """Questions étiquetées -> (clés, Y, Ycle, identifiants, famille des identifiants).
    Les mentions « autre » (longue traîne) ne sont pas des classes."""
    etiq = json.loads(chemin.read_text(encoding="utf-8"))
    cles = sorted(c for c in etiq if c in questions)
    ids = sorted({e["id"] for c in cles for e in etiq[c] if e["id"] != "autre"})
    pos = {k: i for i, k in enumerate(ids)}
    Y = np.zeros((len(cles), len(ids)), bool)
    Ycle = np.zeros_like(Y)
    for r, c in enumerate(cles):
        for e in etiq[c]:
            if e["id"] in pos:
                Y[r, pos[e["id"]]] = True
                Ycle[r, pos[e["id"]]] |= e["role"] == "cle"
    fam_l = np.array([i.split("-")[0] for i in ids])
    return cles, Y, Ycle, ids, fam_l


def texte_e5(q: dict) -> str:
    """Exactement le texte de pipeline/plongements.py (dollars retirés), sans le préfixe."""
    return C.texte_enonce(q).replace("$", " ")


def plongements_questions(cles: list[str], questions: dict, avec_e5l: bool, solutions: dict | None = None):
    """e5-base : réutilise data/embeddings/questions.npz (mêmes textes, préfixe « passage: »).
    e5-large : encodé ici avec la même recette (GPU fp16 si libre), mis en cache."""
    d = np.load(C.NPZ_E5, allow_pickle=False)
    meta = json.loads(str(d["meta"]))
    index = {c: i for i, c in enumerate(meta["cles"])}
    manquantes = [c for c in cles if c not in index]
    if manquantes:
        raise SystemExit(f"{len(manquantes)} questions absentes de questions.npz : relancer pipeline/plongements.py")
    pl = {"e5b": d["vecteurs"][[index[c] for c in cles]].astype(np.float32),
          "e5b_matiere": np.array([meta["matieres"][index[c]] for c in cles])}
    if avec_e5l:
        pl["e5l"] = C.encoder([texte_e5(questions[c]) for c in cles], "e5l", "passage: ", max_len=512, lot=8,
                              etiquette="enonces")
    if solutions is not None:
        textes = [texte_e5(questions[c]) + " " + solutions.get(c, "").replace("$", " ") for c in cles]
        pl["e5b"] = C.encoder(textes, "e5b", "passage: ", max_len=512, lot=8, etiquette="enonces_solutions")
        pl.pop("e5l", None)
    return pl


def lire_gold_questions(chemin: Path) -> dict[str, set[str]]:
    brut = json.loads(Path(chemin).read_text(encoding="utf-8"))
    return {c: {e["id"] if isinstance(e, dict) else e for e in v} - {"autre"} for c, v in brut.items()}


def evaluer_gold(gold: dict[str, set[str]], cles, textes, plongements, latex, Y, Ycle, ids, fam_q, fam_l,
                 groupes, noms_modeles) -> list[dict]:
    """Entraîne sur toutes les étiquettes argent HORS questions de l'étalon (et hors leurs groupes),
    évalue sur l'étalon indépendant. Identifiants absents de la taxonomie ignorés."""
    pos = {k: i for i, k in enumerate(ids)}
    te = np.array([i for i, c in enumerate(cles) if c in gold])
    groupes_gold = set(groupes[te])
    tr = np.array([i for i in range(len(cles)) if groupes[i] not in groupes_gold])
    Yg = np.zeros((len(te), len(ids)), bool)
    for r, i in enumerate(te):
        for e in gold[cles[i]]:
            if e in pos:
                Yg[r, pos[e]] = True
    lignes = []
    for nom in noms_modeles:
        modele = MODELES[nom]
        if any(p not in ("tfidf", "latex") and p not in plongements for p in modele["rep"].split("+")):
            continue
        rep = Representation(modele["rep"], textes, plongements, latex)
        S, P, h, tau = ajuster_et_predire(modele, rep, tr, te, Y, fam_q, fam_l, groupes)
        lignes.append({"modele": nom, "jeu": "gold", **metriques(Yg, Yg & Ycle[te], S, P,
                                                                 np.flatnonzero(Yg.sum(0) >= MIN_MACRO))})
    return lignes


# ---------------------------------------------------------------- programme


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--etiquettes", type=Path, default=None,
                   help="défaut : data/astuces/etiquettes.json, sinon la taxonomie provisoire")
    p.add_argument("--modeles", default=",".join(MODELES))
    p.add_argument("--sans-e5l", action="store_true")
    p.add_argument("--avec-solution", action="store_true", help="borne haute (circulaire) : énoncé + corrigé")
    p.add_argument("--sans-chapitres", action="store_true")
    p.add_argument("--affiner", action="store_true", help="e5-base affiné (GPU conseillé)")
    p.add_argument("--smoke", action="store_true", help="avec --affiner : 24 questions, 1 époque, CPU")
    p.add_argument("--gold-questions", type=Path, help="étalon indépendant {clé: [identifiants]}")
    args = p.parse_args()
    t0 = time.time()

    chemin = args.etiquettes or (ETIQ_DEFAUT if ETIQ_DEFAUT.exists() else ETIQ_PROVISOIRES)
    questions = C.charger_questions()
    cles, Y, Ycle, ids, fam_l = charger_cible(chemin, questions)
    fam_q = np.array([C.famille(questions[c]["matiere"]) for c in cles])
    groupes = C.groupes_questions(cles, C.doublons_analyse(), {c: questions[c].get("groupe") or "" for c in cles})
    print(f"{chemin.relative_to(C.ROOT)} : {len(cles)} questions, {len(ids)} astuces, "
          f"{Y.sum(1).mean():.2f} astuces/question, {(Y.sum(0) >= MIN_MACRO).sum()} astuces à >= {MIN_MACRO} q., "
          f"{len(set(groupes))} groupes", flush=True)
    textes = [C.texte_enonce(questions[c]) for c in cles]

    if args.affiner:
        kw = dict(epoques=1, lot=4, max_len=64, appareil="cpu") if args.smoke else {}
        r = cv_affine(textes, Y, Ycle, fam_q, fam_l, groupes, smoke=args.smoke, **kw)
        print(r)
        C.ecrire_json(C.RESULTATS / f"classifieur_{r['modele']}.json", r)
        return

    suffixe = ""
    solutions = None
    if args.avec_solution:
        solutions = C.charger_solutions()
        textes = [t + " " + solutions.get(c, "") for t, c in zip(textes, cles)]
        suffixe = "_solution"
    plongements = plongements_questions(cles, questions, not args.sans_e5l, solutions)
    # Tous les encodages (torch) avant le moindre ajustement scikit-learn : sous Windows, l'ordre
    # inverse a déjà provoqué une erreur de segmentation (OpenMP).
    pl_t = None if (args.sans_chapitres or solutions) else plongements_questions(sorted(questions), questions,
                                                                               not args.sans_e5l)
    latex = np.stack([traits_latex(t) for t in textes])
    noms = [m for m in args.modeles.split(",") if m in MODELES]

    if args.gold_questions:
        gold = lire_gold_questions(args.gold_questions)
        lignes = evaluer_gold(gold, cles, textes, plongements, latex, Y, Ycle, ids, fam_q, fam_l, groupes, noms)
        C.ecrire_json(C.RESULTATS / "classifieur_gold.json", lignes)
        for l in lignes:
            print(l)
        return

    print("astuces (étiquettes argent, validation croisée groupée 5 plis) :", flush=True)
    lignes = validation_croisee(noms, textes, plongements, latex, Y, Ycle, fam_q, fam_l, groupes)
    resultat = {"etiquettes": str(chemin.relative_to(C.ROOT)), "questions": len(cles), "astuces": len(ids),
                "texte": "enonce+solution (circulaire)" if solutions else "enonce", "modeles": lignes}

    if not args.sans_chapitres and not solutions:
        print("chapitres (contrôle, toutes les questions) :", flush=True)
        toutes = sorted(questions)
        groupes_t = C.groupes_questions(toutes, C.doublons_analyse(),
                                        {c: questions[c].get("groupe") or "" for c in toutes})
        doubl = C.doublons_analyse()
        pos_t = {c: i for i, c in enumerate(toutes)}
        copies = np.zeros((len(toutes), len(toutes)), bool)
        for a, b in doubl:
            if a in pos_t and b in pos_t:
                copies[pos_t[a], pos_t[b]] = copies[pos_t[b], pos_t[a]] = True
        textes_t = [C.texte_enonce(questions[c]) for c in toutes]
        resultat["chapitres"] = banc_chapitres(
            toutes, textes_t, pl_t, np.stack([traits_latex(t) for t in textes_t]),
            [questions[c]["chapitre"] for c in toutes], np.array([C.famille(questions[c]["matiere"]) for c in toutes]),
            groupes_t, copies)
    resultat["secondes"] = round(time.time() - t0)
    C.ecrire_json(C.RESULTATS / f"classifieur{suffixe}.json", resultat)
    print(f"durée : {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
