"""Boucle de corrections : les chapitres corrigés par les validateurs reviennent dans l'entraînement.

1. Réentraînement réel (`python -m ml.chapitres.reentrainer`) :
   - lit data/registre/corrections.jsonl (une correction JSON par ligne, produite par l'export du
     registre de validation : {"cle", "champ": "chapitre", "avant", "apres", "date", "validateur"}) ;
   - applique les corrections aux étiquettes (la plus récente gagne pour une même question) ;
   - réentraîne le modèle retenu et compare AVANT (étiquettes d'origine) et APRÈS (étiquettes
     corrigées) sur une séparation de test FIXE, notée avec les étiquettes corrigées ;
   - réajuste le modèle sur toutes les questions et écrit le point de contrôle
     ml/sorties/modeles/chapitres/<modèle>.joblib (lu par ml.chapitres.predire).
   La séparation de test est enregistrée (ml/sorties/resultats/chapitres_separation.json) pour que
   deux réentraînements successifs soient comparés sur les mêmes questions.

2. SIMULATION (`--simulation`), pour montrer la boucle sans validateurs humains : on remplace une
   fraction connue des étiquettes d'entraînement par un mauvais chapitre de la même matière, puis
   on « relit » les questions par lots, (a) dans un ordre aléatoire, (b) en commençant par celles
   où le modèle croit le moins à l'étiquette actuelle (probabilité hors pli de l'étiquette, recalculée
   après chaque lot). Une question relue retrouve son étiquette d'origine. L'axe horizontal est le
   nombre de questions RELUES (pas de corrections faites) : c'est le coût pour les validateurs.
   Le test reste propre (jamais bruité). Plusieurs graines.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ml.chapitres import donnees as D
from ml.chapitres import metriques as M
from ml.chapitres import modeles as K

# Modèle retenu (docs/classifieur_chapitres.md) : régression logistique sur les plongements e5 gelés
# que pipeline/plongements.py calcule déjà. Exactitude non distinguable des meilleurs (McNemar), la
# confiance la mieux calibrée (ECE 0,02), réentraînable en quelques secondes sur CPU.
# Hyperparamètres : le choix le plus fréquent des 5 plis de la validation croisée.
MODELE_RETENU = "lr_e5"
HYPER_RETENU = {"C": 100.0, "poids": None}
SEPARATION = D.RESULTATS / "chapitres_separation.json"
GRAINE_SEPARATION = 2026


# ---------------------------------------------------------------- corrections


def lire_corrections(chemin: Path, codes: list[str], cles_connues: set[str] | None = None) -> tuple[dict, list[str]]:
    """{clé: correction retenue} et la liste des avertissements. Seules les lignes champ = « chapitre »
    comptent ; pour une même question, la date la plus récente gagne. Les codes hors référentiel et
    les clés inconnues sont ignorés avec un avertissement."""
    retenues: dict[str, dict] = {}
    alertes = []
    for n, ligne in enumerate(Path(chemin).read_text(encoding="utf-8").splitlines(), 1):
        if not ligne.strip():
            continue
        try:
            c = json.loads(ligne)
        except json.JSONDecodeError:
            alertes.append(f"ligne {n} : JSON illisible, ignorée")
            continue
        if c.get("champ") != "chapitre":
            continue
        if c.get("apres") not in codes:
            alertes.append(f"ligne {n} : chapitre « {c.get('apres')} » hors référentiel, ignorée")
            continue
        if cles_connues is not None and c.get("cle") not in cles_connues:
            alertes.append(f"ligne {n} : question « {c.get('cle')} » inconnue, ignorée")
            continue
        avant = retenues.get(c["cle"])
        if avant is None or str(c.get("date", "")) >= str(avant.get("date", "")):
            retenues[c["cle"]] = c
    return retenues, alertes


def appliquer(etiquettes: dict[str, str], corrections: dict[str, dict]) -> tuple[dict[str, str], list[str]]:
    """Nouvelles étiquettes {clé: code}. Avertit quand « avant » ne correspond pas à l'étiquette
    actuelle (la question a pu être réannotée entre-temps) ; la correction s'applique quand même."""
    nouvelles = dict(etiquettes)
    alertes = []
    for cle, c in corrections.items():
        if cle not in nouvelles:
            continue
        if c.get("avant") and c["avant"] != nouvelles[cle]:
            alertes.append(f"{cle} : « avant » = {c['avant']} mais l'étiquette actuelle est {nouvelles[cle]}")
        nouvelles[cle] = c["apres"]
    return nouvelles, alertes


# ---------------------------------------------------------------- séparation fixe


def separation_fixe(jeu: D.Jeu) -> np.ndarray:
    """Masque booléen « test ». Lu dans chapitres_separation.json s'il existe (les questions
    ajoutées depuis vont à l'entraînement), sinon tiré une fois (1/5 des groupes, stratifié)."""
    if SEPARATION.exists():
        test = set(json.loads(SEPARATION.read_text(encoding="utf-8"))["test"])
        return np.array([c in test for c in jeu.cles])
    est_test = D.plis(jeu.y, jeu.groupes, D.N_PLIS, GRAINE_SEPARATION) == 0
    D.ecrire_json(SEPARATION, {"graine": GRAINE_SEPARATION, "test": [c for c, t in zip(jeu.cles, est_test) if t]})
    return est_test


def noter(modele, E, y, masque, idx) -> dict:
    P = M.masquer(modele.predict_proba(E[idx]), masque[idx])
    return {"exactitude": M.exactitude(y[idx], P), "macro_f1": M.macro_f1(y[idx], P.argmax(1)),
            "top3": M.top_k(y[idx], P, 3)}


def entrees_pour(jeu: D.Jeu, nom: str) -> K.Entrees:
    variante, requis = K.CATALOGUE[nom][3], K.CATALOGUE[nom][4]
    e5 = D.plongements_pipeline(jeu.cles) if "e5" in requis else None
    return K.entrees(jeu.textes(variante), jeu.matieres, e5=e5)


def version_de(nom: str, date_iso: str) -> str:
    """Tampon de version d'un point de contrôle : « lr_e5-20261214T031009Z »."""
    return f"{nom}-{datetime.fromisoformat(date_iso).astimezone(timezone.utc):%Y%m%dT%H%M%SZ}"


def reentrainer(chemin: Path = D.CORRECTIONS, nom: str = MODELE_RETENU, hyper: dict | None = None,
                ecrire: bool = True, dossier: Path = D.MODELES) -> dict | None:
    """`dossier` reçoit le point de contrôle et le rapport : un dossier temporaire pour un essai à
    blanc, pour ne pas remplacer le vrai point de contrôle (ml/sorties/modeles/chapitres)."""
    hyper = HYPER_RETENU if hyper is None else hyper
    origine = D.Jeu()
    if Path(chemin).exists():
        corrections, alertes = lire_corrections(chemin, origine.codes, set(origine.cles))
    else:
        print(f"Aucune correction : {chemin} n'existe pas encore (l'export du registre de validation le "
              f"produit). Entraînement sur les étiquettes d'origine (avant = après).")
        corrections, alertes = {}, []
    etiquettes, alertes2 = appliquer({c: origine.codes[i] for c, i in zip(origine.cles, origine.y)}, corrections)
    for a in alertes + alertes2:
        print("  attention :", a)
    corrige = D.Jeu(origine.questions, etiquettes)
    modifiees = int(np.sum(corrige.y != origine.y))
    est_test = separation_fixe(origine)
    tr, te = np.flatnonzero(~est_test), np.flatnonzero(est_test)
    E = entrees_pour(origine, nom)
    masque = origine.masque_matiere()
    avant = noter(K.fabriquer(nom, **hyper).fit(E[tr], origine.y[tr]), E, corrige.y, masque, te)
    apres = noter(K.fabriquer(nom, **hyper).fit(E[tr], corrige.y[tr]), E, corrige.y, masque, te)
    date = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rapport = {"date": date, "version": version_de(nom, date), "modele": nom, "hyper": hyper,
               "etiquettes": len(origine), "corrections_lues": len(corrections), "etiquettes_modifiees": modifiees,
               "modifiees_dans_test": int(np.sum((corrige.y != origine.y) & est_test)),
               "test": len(te), "avant": avant, "apres": apres}
    print(json.dumps(rapport, ensure_ascii=False, indent=1))
    if ecrire:
        import joblib
        final = K.fabriquer(nom, **hyper).fit(E, corrige.y)
        dossier = Path(dossier)
        dossier.mkdir(parents=True, exist_ok=True)
        # les étiquettes corrigées et le rapport voyagent avec le modèle : ml.chapitres.exporter_service
        # en tire les probabilités hors pli et le score de test affichés par le service IA
        joblib.dump({"modele": final, "nom": nom, "hyper": hyper, "codes": origine.codes,
                     "variante": K.CATALOGUE[nom][3], "date": rapport["date"], "version": rapport["version"],
                     "corrections": len(corrections), "etiquettes": etiquettes, "rapport": rapport},
                    dossier / f"{nom}.joblib")
        sortie = D.RESULTATS if dossier == D.MODELES else dossier
        D.ecrire_json(sortie / "chapitres_reentrainement.json", rapport)
    return rapport


# ---------------------------------------------------------------- simulation


def bruiter(y: np.ndarray, idx: np.ndarray, fraction: float, presents_par_matiere: dict, matieres: np.ndarray,
            codes: list[str], rng, proches: np.ndarray | None = None) -> np.ndarray:
    """Copie de y où `fraction` des indices `idx` reçoivent un autre chapitre de la même matière :
    tiré uniformément parmi les chapitres présents (bruit « uniforme »), ou, si `proches` est donné
    (probabilités hors pli d'un modèle propre), le chapitre le plus probable après le bon (bruit
    « proche » : l'erreur plausible d'un annotateur, P09 pris pour P12 plutôt que pour P03)."""
    yb = y.copy()
    for i in rng.choice(idx, int(round(fraction * len(idx))), replace=False):
        autres = [c for c in presents_par_matiere[matieres[i]] if c != y[i]]
        yb[i] = autres[int(np.argmax(proches[i, autres]))] if proches is not None else rng.choice(autres)
    return yb


def confiance_hors_pli(nom, hyper, E, y, grp, idx, graine) -> np.ndarray:
    """Probabilité hors pli (5 plis groupés sur `idx`) de l'étiquette ACTUELLE de chaque question :
    un modèle noté sur ses propres étiquettes d'entraînement les aurait mémorisées."""
    p = D.plis(y[idx], grp[idx], D.N_PLIS, graine)
    conf = np.zeros(len(idx))
    for k in range(D.N_PLIS):
        a, b = idx[p != k], idx[p == k]
        P = K.fabriquer(nom, **hyper).fit(E[a], y[a]).predict_proba(E[b])
        conf[p == k] = P[np.arange(len(b)), y[b]]
    return conf


def simuler(nom: str = "lr_e5", hyper: dict | None = None, fraction: float = 0.2, lot: int = 100,
            budget: int = 800, graines=(0, 1, 2), bruit: str = "uniforme") -> list[dict]:
    # tolérance relâchée (1e-3) : ~4x plus rapide, la simulation réentraîne ~200 fois
    hyper = hyper or {"C": 10.0, "poids": None, "tol": 1e-3}
    jeu = D.Jeu()
    E = entrees_pour(jeu, nom)
    masque = jeu.masque_matiere()
    est_test = separation_fixe(jeu)
    tr, te = np.flatnonzero(~est_test), np.flatnonzero(est_test)
    presents = {m: sorted(set(jeu.y[jeu.matieres == m])) for m in set(jeu.matieres)}
    propre = noter(K.fabriquer(nom, **hyper).fit(E[tr], jeu.y[tr]), E, jeu.y, masque, te)["exactitude"]
    proches = None
    if bruit == "proche":  # probabilités hors pli (plis groupés de l'entraînement) d'un modèle propre
        proches = np.zeros((len(jeu), len(jeu.codes)))
        p = D.plis(jeu.y[tr], jeu.groupes[tr], D.N_PLIS, 99)
        for k in range(D.N_PLIS):
            a, b = tr[p != k], tr[p == k]
            proches[b] = M.masquer(K.fabriquer(nom, **hyper).fit(E[a], jeu.y[a]).predict_proba(E[b]), masque[b])
    lignes = []
    for g in graines:
        rng = np.random.default_rng(g)
        yb0 = bruiter(jeu.y, tr, fraction, presents, jeu.matieres, jeu.codes, rng, proches)
        for strategie in ("aleatoire", "confiance"):
            yb = yb0.copy()
            relues = np.zeros(len(jeu), bool)
            ordre_aleatoire = rng.permutation(tr)
            n = 0
            while True:
                acc = noter(K.fabriquer(nom, **hyper).fit(E[tr], yb[tr]), E, jeu.y, masque, te)["exactitude"]
                restantes = int(np.sum(yb[tr] != jeu.y[tr]))
                lignes.append({"bruit": bruit, "graine": g, "strategie": strategie, "relues": n, "erreurs_restantes": restantes,
                               "corrigees": int(np.sum(yb0[tr] != jeu.y[tr])) - restantes, "exactitude_test": acc,
                               "exactitude_propre": propre})
                print(f"  graine {g} {strategie:9s} relues {n:4d} erreurs restantes {restantes:4d} "
                      f"exactitude test {acc:.3f}", flush=True)
                if n >= budget:
                    break
                candidats = tr[~relues[tr]]
                if strategie == "aleatoire":
                    choix = [i for i in ordre_aleatoire if not relues[i]][:lot]
                else:
                    conf = confiance_hors_pli(nom, hyper, E, yb, jeu.groupes, tr, g + n)
                    pos = {i: k for k, i in enumerate(tr)}
                    choix = sorted(candidats, key=lambda i: conf[pos[i]])[:lot]
                choix = np.array(choix)
                relues[choix] = True
                yb[choix] = jeu.y[choix]  # le validateur rétablit le bon chapitre
                n += len(choix)
    return lignes


def ecrire_simulation(lignes: list[dict], fraction: float, nom: str, bruit: str = "uniforme") -> None:
    D.RESULTATS.mkdir(parents=True, exist_ok=True)
    with (D.RESULTATS / f"chapitres_simulation_{bruit}.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]))
        w.writeheader()
        for l in lignes:
            w.writerow({k: round(v, 4) if isinstance(v, float) else v for k, v in l.items()})
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for strategie, couleur, libelle in (("aleatoire", "#888888", "ordre aléatoire"),
                                        ("confiance", "#3b5bdb", "confiance la plus basse d'abord")):
        sous = [l for l in lignes if l["strategie"] == strategie]
        xs = sorted({l["relues"] for l in sous})
        for ax, cle in ((axes[0], "exactitude_test"), (axes[1], "erreurs_restantes")):
            moy = [np.mean([l[cle] for l in sous if l["relues"] == x]) for x in xs]
            ax.plot(xs, moy, marker="o", ms=3, color=couleur, label=libelle)
    axes[0].axhline(lignes[0]["exactitude_propre"], ls="--", color="#2b8a3e", lw=1, label="sans bruit")
    axes[0].set_ylabel("exactitude dans la matière (test propre)")
    axes[1].set_ylabel("étiquettes fausses restantes (entraînement)")
    for ax in axes:
        ax.set_xlabel("questions relues par les validateurs")
        ax.grid(alpha=0.3)
    axes[0].legend(fontsize=8)
    fig.suptitle(f"SIMULATION — {fraction:.0%} des étiquettes d'entraînement faussées, bruit {bruit} ({nom}, "
                 f"{len({l['graine'] for l in lignes})} graines)", fontsize=10)
    fig.tight_layout()
    fig.savefig(D.RESULTATS / f"chapitres_simulation_{bruit}.png", dpi=110)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--corrections", type=Path, default=D.CORRECTIONS)
    ap.add_argument("--sortie", type=Path, default=D.MODELES,
                    help="dossier du point de contrôle (défaut ml/sorties/modeles/chapitres ; un dossier temporaire "
                         "pour un essai à blanc)")
    ap.add_argument("--simulation", action="store_true")
    ap.add_argument("--modele-simulation", default="lr_e5")
    ap.add_argument("--fraction", type=float, default=0.2)
    ap.add_argument("--lot", type=int, default=100)
    ap.add_argument("--budget", type=int, default=800)
    ap.add_argument("--graines", default="0,1,2")
    ap.add_argument("--bruit", choices=("uniforme", "proche"), default="uniforme")
    args = ap.parse_args()
    t0 = time.time()
    if args.simulation:
        graines = tuple(int(g) for g in args.graines.split(","))
        lignes = simuler(args.modele_simulation, None, args.fraction, args.lot, args.budget, graines, args.bruit)
        ecrire_simulation(lignes, args.fraction, args.modele_simulation, args.bruit)
    else:
        reentrainer(args.corrections, dossier=args.sortie)
    print(f"durée : {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
