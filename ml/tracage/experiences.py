"""Point d'entrée des expériences (reprenable : une ligne de registre par exécution terminée).

Cadre « standard » : un pli de validation (0..4), test officiel par fenêtres glissantes.
    python -m ml.tracage.experiences --jeu xes3g5m --cadre standard --modeles dkt,sakt,akt --plis 0,1,2,3,4

Cadre « froid » (XES3G5M seulement) : 20 % des questions mises de côté pour le test et
10 % pour la validation (tirage selon --graines) ; toutes leurs interactions sont retirées
de l'entraînement. Arrêt précoce sur l'AUC des questions de validation mises de côté.
Le test note séparément les positions dont la question cible est inédite (« test_froid »)
et celles dont la question a été vue (« test_vu »).
    python -m ml.tracage.experiences --jeu xes3g5m --cadre froid --modeles pfa_item,akt,akt_texte --graines 0,1,2

Registre : ml/sorties/resultats/registre_<jeu>_<cadre>.csv
Journal  : ml/sorties/logs/<jeu>_<cadre>.log
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import os
import time
from pathlib import Path

import numpy as np
import torch

from . import donnees as D
from .entrainement import Config, SurGPU, entrainer, fixer_graines, predire
from .metriques import auc, toutes
from .modeles import creer, source_texte
from .textes import plongements

RESULTATS = D.SORTIES / "resultats"
LOGS = D.SORTIES / "logs"
MODELES = D.SORTIES / "modeles"

# (taille de lot, taux d'apprentissage) : réglages fixes, non optimisés (budget de calcul)
REGLAGES = {
    "constante": (256, 1e-2), "item": (64, 2e-2), "pfa": (64, 2e-2), "pfa_item": (64, 2e-2),
    "pfa_texte": (64, 2e-2), "pfa_texte_xes": (64, 2e-2), "bkt": (512, 5e-2),
    "dkt": (128, 1e-3), "sakt": (128, 1e-3),
    "akt": (32, 2e-4), "akt_texte": (32, 2e-4), "akt_texte_xes": (32, 2e-4), "akt_id_texte": (32, 2e-4),
    "simplekt": (32, 2e-4),
}
ID_DROP_FROID = 0.15
K_VOISINS = 10
CHAMPS = ["jeu", "cadre", "modele", "pli", "graine", "partie", "auc", "exactitude", "perte_log", "ece", "n",
          "auc_val", "meilleure_epoque", "epoques", "secondes", "date"]


def _registre(jeu: str, cadre: str) -> Path:
    return RESULTATS / f"registre_{jeu}_{cadre}.csv"


def deja_fait(jeu: str, cadre: str, modele: str, pli: int, graine: int) -> bool:
    f = _registre(jeu, cadre)
    if not f.exists():
        return False
    with open(f, encoding="utf-8") as h:
        return any(l["modele"] == modele and int(l["pli"]) == pli and int(l["graine"]) == graine
                   for l in csv.DictReader(h))


def ecrire(jeu: str, cadre: str, lignes: list[dict]) -> None:
    RESULTATS.mkdir(parents=True, exist_ok=True)
    f = _registre(jeu, cadre)
    nouveau = not f.exists()
    with open(f, "a", encoding="utf-8", newline="") as h:
        w = csv.DictWriter(h, fieldnames=CHAMPS)
        if nouveau:
            w.writeheader()
        for l in lignes:
            w.writerow({k: l.get(k, "") for k in CHAMPS})


def _ligne(base: dict, partie: str, y, p) -> dict:
    m = toutes(y, p)
    return {**base, "partie": partie, **{k: (round(v, 5) if isinstance(v, float) else v) for k, v in m.items()}}


def _banque(jeu, app, val_froid, test_froid) -> np.ndarray:
    """Questions vues à l'entraînement (hors questions mises de côté)."""
    vues = np.unique(np.concatenate([s.q for s in app]))
    return np.setdiff1d(vues, np.concatenate([val_froid, test_froid]))


def _lignes_froid(base, y, p, qc, val_froid, test_froid, jeu, app, journal) -> list[dict]:
    froid = np.isin(qc, test_froid)
    vu = ~froid & ~np.isin(qc, val_froid)
    lignes = [_ligne(base, "test_froid", y[froid], p[froid]), _ligne(base, "test_vu", y[vu], p[vu])]
    # proximité textuelle (e5) de chaque question inédite à la question vue la plus proche
    e5 = plongements("e5", jeu.n_questions)
    banque = _banque(jeu, app, val_froid, test_froid)
    sim = (torch.from_numpy(e5[test_froid]) @ torch.from_numpy(e5[banque]).T).max(1).values.numpy()
    seuils = np.quantile(sim, [1 / 3, 2 / 3])
    tranche = dict(zip(test_froid.tolist(), np.digitize(sim, seuils).tolist()))  # 0 : la moins proche
    tr = np.array([tranche.get(int(x), -1) for x in qc[froid]])
    for k in range(3):
        lignes.append(_ligne(base, f"test_froid_proximite_t{k + 1}", y[froid][tr == k], p[froid][tr == k]))
    journal(f"  seuils de similarité cosinus (tiers) : {seuils.round(3).tolist()}")
    return lignes


def _imputer_voisins(modele, inconnues: np.ndarray, banque: np.ndarray, k: int = K_VOISINS) -> bool:
    """Repli « par le contenu » sans réentraîner : la difficulté μ d'une question inconnue
    devient la moyenne des μ appris de ses k plus proches voisines (cosinus e5) parmi les
    questions vues. Ne s'applique qu'aux modèles à paramètre de difficulté par ID."""
    diff = getattr(modele, "diff", None)
    if diff is None or not diff.avec_id:
        return False
    e5 = torch.from_numpy(plongements("e5"))
    proches = (e5[inconnues] @ e5[banque].T).topk(k, dim=1).indices  # [n, k]
    with torch.no_grad():
        w = diff.mu.weight
        voisins = (torch.from_numpy(banque)[proches] + 1).to(w.device)
        w[torch.from_numpy(inconnues).to(w.device) + 1] = w[voisins].mean(1)
    return True


def reevaluer_voisins(jeu_nom: str, modele_nom: str, graine: int, chemin: Path, journal, appareil: str) -> None:
    """Applique _imputer_voisins à un modèle froid déjà entraîné (point de contrôle) et l'évalue."""
    jeu = D.charger(jeu_nom)
    pli = graine % D.N_PLIS
    app, _ = jeu.plis(pli)
    vues = np.unique(np.concatenate([s.q for s in jeu.entrainement + jeu.test]))
    val_froid, test_froid = D.separer_questions(vues, graine)
    app = D.retirer_questions(app, np.concatenate([val_froid, test_froid]))
    modele = creer(modele_nom, jeu.n_questions, jeu.n_kc).to(appareil)
    modele.load_state_dict(torch.load(chemin, map_location=appareil))
    bf16 = modele_nom.startswith(("akt", "simplekt"))
    g_test = SurGPU(D.fenetres(jeu.test, jeu.k_max), appareil)
    _imputer_voisins(modele, np.concatenate([val_froid, test_froid]), _banque(jeu, app, val_froid, test_froid))
    y, p, qc = predire(modele, g_test, bf16=bf16)
    base = {"jeu": jeu_nom, "cadre": "froid", "modele": f"{modele_nom}_voisins", "pli": pli, "graine": graine,
            "date": f"{dt.datetime.now():%Y-%m-%d %H:%M}"}
    journal(f"[{dt.datetime.now():%H:%M:%S}] réévaluation {modele_nom}_voisins graine={graine} ({chemin.name})")
    lignes = _lignes_froid(base, y, p, qc, val_froid, test_froid, jeu, app, journal)
    for l in lignes:
        journal(f"  {l['partie']:<28} AUC {l['auc']:.4f}  exact. {l['exactitude']:.4f}  "
                f"log {l['perte_log']:.4f}  ECE {l['ece']:.4f}  n={l['n']}")
    ecrire(jeu_nom, "froid", lignes)


def lancer(jeu_nom: str, cadre: str, modele_nom: str, pli: int, graine: int, cfg_base: dict, journal,
           appareil: str, jeu=None, max_seq: int | None = None) -> None:
    jeu = jeu or D.charger(jeu_nom)
    lot, lr = REGLAGES[modele_nom]
    if modele_nom == "bkt" and jeu_nom == "xes3g5m":
        lot = 2048  # BKT boucle sur les 200 positions : de gros lots amortissent le coût par pas
    bf16 = modele_nom.startswith(("akt", "simplekt"))
    cfg = Config(lr=lr, lot=lot, bf16=bf16, **cfg_base)
    src = source_texte(modele_nom)
    texte = plongements(src, jeu.n_questions) if src else None
    app, val = jeu.plis(pli)
    test_seqs = jeu.test
    id_drop = 0.0
    val_froid = test_froid = None
    if cadre == "froid":
        vues = np.unique(np.concatenate([s.q for s in jeu.entrainement + jeu.test]))
        val_froid, test_froid = D.separer_questions(vues, graine)
        app = D.retirer_questions(app, np.concatenate([val_froid, test_froid]))
        val = D.retirer_questions(val, test_froid)
        id_drop = ID_DROP_FROID
    if max_seq:  # essai rapide
        app, val, test_seqs = app[:max_seq], val[: max_seq // 4], test_seqs[: max_seq // 4]
    t_app = D.vers_tenseurs(app, jeu.k_max)
    t_val = D.vers_tenseurs(val, jeu.k_max)
    if cadre == "froid":
        t_val = D.restreindre_evaluation(t_val, val_froid)
    t_test = D.fenetres(test_seqs, jeu.k_max)

    fixer_graines(graine)
    modele = creer(modele_nom, jeu.n_questions, jeu.n_kc, texte=texte, id_drop=id_drop).to(appareil)
    journal(f"[{dt.datetime.now():%H:%M:%S}] {jeu_nom}/{cadre} {modele_nom} pli={pli} graine={graine} "
            f"({len(app)} séq. app., {len(val)} val., {len(t_test)} fenêtres test, "
            f"{sum(p.numel() for p in modele.parameters())} paramètres)")
    g_app, g_val = SurGPU(t_app, appareil), SurGPU(t_val, appareil)
    if modele_nom == "constante":  # taux de réussite moyen de l'entraînement, sans optimisation
        moy = float(t_app.r[t_app.evalue].mean())
        with torch.no_grad():
            modele.b.fill_(float(np.log(moy / (1 - moy))))
        y_v, p_v, _ = predire(modele, g_val)
        info = {"auc_val": auc(y_v, p_v), "meilleure_epoque": 0, "epoques": 0, "secondes": 0.0}
    else:
        info = entrainer(modele, g_app, g_val, cfg, journal, graine)
    del g_app
    g_test = SurGPU(t_test, appareil)
    y, p, qc = predire(modele, g_test, bf16=bf16)
    base = {"jeu": jeu_nom, "cadre": cadre, "modele": modele_nom, "pli": pli, "graine": graine,
            "auc_val": round(info["auc_val"], 5), "meilleure_epoque": info["meilleure_epoque"],
            "epoques": info["epoques"], "secondes": info["secondes"], "date": f"{dt.datetime.now():%Y-%m-%d %H:%M}"}
    lignes = []
    if cadre == "standard":
        lignes.append(_ligne(base, "test", y, p))
    else:
        lignes += _lignes_froid(base, y, p, qc, val_froid, test_froid, jeu, app, journal)
        if _imputer_voisins(modele, np.concatenate([val_froid, test_froid]), _banque(jeu, app, val_froid, test_froid)):
            y2, p2, qc2 = predire(modele, g_test, bf16=bf16)
            base2 = {**base, "modele": f"{modele_nom}_voisins"}
            lignes += _lignes_froid(base2, y2, p2, qc2, val_froid, test_froid, jeu, app, journal)
    for l in lignes:
        journal(f"  {l['partie']:<28} AUC {l['auc']:.4f}  exact. {l['exactitude']:.4f}  "
                f"log {l['perte_log']:.4f}  ECE {l['ece']:.4f}  n={l['n']}")
    if not max_seq:
        ecrire(jeu_nom, cadre, lignes)
        MODELES.mkdir(parents=True, exist_ok=True)
        suffixe = f"_g{graine}" if cadre == "froid" else ""  # le tirage froid change la banque vue
        torch.save(modele.state_dict(), MODELES / f"{jeu_nom}_{cadre}_{modele_nom}{suffixe}.pt")
    del g_test, modele
    torch.cuda.empty_cache()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jeu", default="xes3g5m", choices=["xes3g5m", "assist09"])
    ap.add_argument("--cadre", default="standard", choices=["standard", "froid"])
    ap.add_argument("--modeles", required=True)
    ap.add_argument("--plis", default="0")
    ap.add_argument("--graines", default="0", help="cadre froid : graines du tirage des questions")
    ap.add_argument("--epoques", type=int, default=30)
    ap.add_argument("--patience", type=int, default=4)
    ap.add_argument("--minutes", type=float, default=60.0, help="limite par exécution")
    ap.add_argument("--essai", type=int, default=0, help="essai rapide sur N séquences (rien n'est écrit)")
    ap.add_argument("--reevaluer", default="", help="cadre froid : point de contrôle à réévaluer avec le repli "
                                                    "par voisins (modèle = --modeles, graine = --graines)")
    a = ap.parse_args()
    if a.cadre == "froid" and a.jeu != "xes3g5m":
        raise SystemExit("le démarrage à froid demande le texte des questions (XES3G5M)")
    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True
    appareil = "cuda" if torch.cuda.is_available() else "cpu"
    LOGS.mkdir(parents=True, exist_ok=True)
    log = open(LOGS / f"{a.jeu}_{a.cadre}.log", "a", encoding="utf-8")

    def journal(m: str) -> None:
        print(m, flush=True)
        log.write(m + "\n")
        log.flush()

    if a.reevaluer:
        reevaluer_voisins(a.jeu, a.modeles, int(a.graines), Path(a.reevaluer), journal, appareil)
        return
    jeu = D.charger(a.jeu)
    cfg = {"epoques_max": a.epoques if not a.essai else 2, "patience": a.patience, "minutes_max": a.minutes}
    for modele in a.modeles.split(","):
        if a.cadre == "standard":
            couples = [(int(p), int(p)) for p in a.plis.split(",")]
        else:  # pli de validation = graine, pour varier aussi les élèves
            couples = [(int(g) % D.N_PLIS, int(g)) for g in a.graines.split(",")]
        for pli, graine in couples:
            if not a.essai and deja_fait(a.jeu, a.cadre, modele, pli, graine):
                journal(f"déjà fait : {modele} pli={pli} graine={graine}")
                continue
            lancer(a.jeu, a.cadre, modele, pli, graine, cfg, journal, appareil, jeu, a.essai or None)


if __name__ == "__main__":
    main()
