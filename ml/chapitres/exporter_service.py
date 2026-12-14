"""Exporte le point de contrôle du classifieur de chapitre pour le microservice IA.

Le point de contrôle joblib (ml.chapitres.reentrainer) contient un objet Python de ml.chapitres :
le service IA (image légère, NumPy seulement) ne peut pas le lire. Le modèle retenu (lr_e5) est une
régression logistique multinomiale sur les plongements e5 de data/embeddings/questions.npz, donc
p = softmax(W·x + b) : on exporte W, b et les métadonnées dans un .npz sans pickle.

On y joint les probabilités HORS PLI (5 plis groupés, mêmes hyperparamètres, étiquettes corrigées)
de chaque question d'entraînement : le modèle final a mémorisé ses étiquettes (98,5 % d'accord),
il ne peut pas servir de second avis sur une question qu'il a apprise. Le service et l'import de la
banque (suggestions.json) montrent aux validateurs la prédiction hors pli.

    python -m ml.chapitres.exporter_service                       # point par défaut -> data/modeles/chapitres
    python -m ml.chapitres.exporter_service --point X.joblib --sortie DOSSIER

Écrit (fichier temporaire puis remplacement atomique) :
    <sortie>/lr_e5.npz         poids, biais, classes, hors pli, méta (version, date, score de test…)
    <sortie>/suggestions.json  chapitre suggéré (hors pli) et confiance de chaque question
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from ml.chapitres import donnees as D
from ml.chapitres import metriques as M
from ml.chapitres import modeles as K
from ml.chapitres.reentrainer import version_de

SORTIE = D.ROOT / "data" / "modeles" / "chapitres"
GRAINE_PLIS = 0


def softmax(Z: np.ndarray) -> np.ndarray:
    Z = Z - Z.max(axis=1, keepdims=True)
    e = np.exp(Z)
    return e / e.sum(axis=1, keepdims=True)


def hors_pli(nom: str, hyper: dict, jeu: D.Jeu, E: K.Entrees) -> np.ndarray:
    """(n, 37) : probabilités hors pli, restreintes à la matière et renormalisées."""
    P = np.zeros((len(jeu), len(jeu.codes)))
    plis = D.plis(jeu.y, jeu.groupes, D.N_PLIS, GRAINE_PLIS)
    for k in range(D.N_PLIS):
        a, b = np.flatnonzero(plis != k), np.flatnonzero(plis == k)
        P[b] = K.fabriquer(nom, **hyper).fit(E[a], jeu.y[a]).predict_proba(E[b])
    return M.masquer(P, jeu.masque_matiere())


def _ecrire_atomique(chemin: Path, ecrire) -> None:
    tmp = chemin.with_name(chemin.name + ".tmp")
    ecrire(tmp)
    os.replace(tmp, chemin)


def exporter(point_chemin: Path, sortie: Path = SORTIE) -> dict:
    import joblib

    point = joblib.load(point_chemin)
    nom, hyper = point["nom"], point["hyper"]
    if K.CATALOGUE[nom][1].get("blocs") != ("e5",):
        raise SystemExit(f"{nom} : seul un modèle linéaire sur les seuls plongements e5 s'exporte vers le service")
    version = point.get("version") or version_de(nom, point["date"])
    rapport = point.get("rapport")
    if rapport is None:  # point écrit avant le tampon de version : rapport à côté, s'il est le sien
        r = D.RESULTATS / "chapitres_reentrainement.json"
        rapport = json.loads(r.read_text(encoding="utf-8")) if r.exists() else {}
        if rapport.get("date") != point["date"]:
            rapport = {}
    jeu = D.Jeu(etiquettes=point.get("etiquettes"))
    E = K.entrees(jeu.textes("complet"), jeu.matieres, e5=D.plongements_pipeline(jeu.cles))

    clf = point["modele"].clf
    W, b = clf.coef_.astype(np.float64), clf.intercept_.astype(np.float64)
    # contrôle : la formule NumPy du service redonne predict_proba de scikit-learn
    echantillon = np.arange(0, len(jeu), 37)
    attendu = clf.predict_proba(E["e5"][echantillon])
    ecart = float(np.abs(softmax(E["e5"][echantillon].astype(np.float64) @ W.T + b) - attendu).max())
    if ecart > 1e-5:
        raise SystemExit(f"softmax NumPy ≠ predict_proba (écart {ecart:.2e}) : modèle non multinomial ?")

    t0 = time.time()
    P = hors_pli(nom, hyper, jeu, E)
    acc_hors_pli = float(np.mean(P.argmax(1) == jeu.y))

    precedente = None
    npz = Path(sortie) / f"{nom}.npz"
    if npz.exists():
        ancien = json.loads(str(np.load(npz, allow_pickle=False)["meta"]))
        precedente = {"version": ancien["version"], "test": ancien.get("test")}
    meta = {
        "version": version, "modele": nom, "date": point["date"], "hyper": hyper, "codes": point["codes"],
        "plongements": "intfloat/multilingual-e5-base (data/embeddings/questions.npz)",
        "dimension": int(W.shape[1]), "etiquettes": len(jeu), "corrections": point.get("corrections", 0),
        "test": {k: rapport.get(k) for k in ("test", "avant", "apres", "etiquettes_modifiees", "modifiees_dans_test")}
        if rapport else None,
        "exactitude_hors_pli": round(acc_hors_pli, 4), "precedente": precedente,
    }
    sortie = Path(sortie)
    sortie.mkdir(parents=True, exist_ok=True)

    def ecrire_npz(tmp: Path) -> None:
        with tmp.open("wb") as f:
            np.savez_compressed(f, coef=W.astype(np.float32), intercept=b.astype(np.float32),
                                classes=clf.classes_.astype(np.int16), hors_pli=P.astype(np.float32),
                                hors_pli_cles=np.array(jeu.cles), meta=np.array(json.dumps(meta, ensure_ascii=False)))

    _ecrire_atomique(npz, ecrire_npz)
    suggestions = {c: {"chapitre": jeu.codes[int(P[i].argmax())], "confiance": round(float(P[i].max()), 3)}
                   for i, c in enumerate(jeu.cles)}
    _ecrire_atomique(sortie / "suggestions.json", lambda tmp: tmp.write_text(json.dumps(
        {"version": version, "source": "hors_pli", "suggestions": suggestions}, ensure_ascii=False), encoding="utf-8"))
    differentes = sum(s["chapitre"] != jeu.codes[i] for i, s in zip(jeu.y, suggestions.values()))
    print(json.dumps({"version": version, "npz": str(npz), "taille_ko": round(npz.stat().st_size / 1024),
                      "ecart_softmax": ecart, "exactitude_hors_pli": round(acc_hors_pli, 4),
                      "suggestion_differente_de_l_annotation": differentes, "precedente": precedente,
                      "test": meta["test"], "duree_s": round(time.time() - t0)}, ensure_ascii=False, indent=1))
    return meta


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--point", type=Path, default=D.MODELES / "lr_e5.joblib")
    ap.add_argument("--sortie", type=Path, default=SORTIE)
    args = ap.parse_args()
    exporter(args.point, args.sortie)


if __name__ == "__main__":
    main()
