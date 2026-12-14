"""Classifieur de chapitre servi par le microservice IA (docs/classifieur_chapitres.md).

Modèle : régression logistique multinomiale sur les plongements multilingual-e5-base gelés que le
service charge déjà (data/embeddings/questions.npz). Le point de contrôle est un .npz sans pickle
écrit par `python -m ml.chapitres.exporter_service` : p = softmax(W·x + b), en NumPy seulement
(ni scikit-learn ni PyTorch dans l'image). IA_CLASSIFIEUR le déplace (monté en lecture seule
dans Docker, rechargé à chaud par POST /chapitres/recharger après un réentraînement).

Honnêteté hors pli : pour une question qui a servi à l'entraînement, la suggestion est la
prédiction HORS PLI jointe au point de contrôle (le modèle final a mémorisé ces étiquettes) ;
le modèle final ne sert qu'aux questions nouvelles. Sans plongement, pas de prédiction.

Chaque prédiction est écrite dans le journal des décisions du service (politique
« classement_chapitre », confiance = probabilité calibrée du premier chapitre).
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from fastapi import APIRouter

from . import stockage

CHEMIN = Path(os.environ.get(
    "IA_CLASSIFIEUR", Path(__file__).resolve().parents[3] / "data" / "modeles" / "chapitres" / "lr_e5.npz"
))
POLITIQUE = "classement_chapitre"
MATIERE_DU_PREFIXE = {"M": "mathematiques", "P": "physique", "C": "chimie"}


@dataclass
class Classifieur:
    coef: np.ndarray
    intercept: np.ndarray
    classes: np.ndarray
    codes: list[str]
    meta: dict
    hors_pli: dict[str, np.ndarray] = field(default_factory=dict)

    @classmethod
    def charger(cls, chemin: Path) -> "Classifieur | None":
        if not chemin.exists():
            return None
        d = np.load(chemin, allow_pickle=False)
        meta = json.loads(str(d["meta"]))
        hors_pli = {str(c): ligne for c, ligne in zip(d["hors_pli_cles"], d["hors_pli"])}
        return cls(coef=d["coef"].astype(np.float64), intercept=d["intercept"].astype(np.float64),
                   classes=d["classes"].astype(int), codes=list(meta["codes"]), meta=meta, hors_pli=hors_pli)

    @property
    def version(self) -> str:
        return self.meta["version"]

    def probabilites(self, vecteur: np.ndarray, matiere: str) -> np.ndarray:
        """(37,) : softmax sur les classes apprises, restreint aux chapitres de la matière, renormalisé."""
        z = self.coef @ vecteur.astype(np.float64) + self.intercept
        e = np.exp(z - z.max())
        p = np.zeros(len(self.codes))
        p[self.classes] = e / e.sum()
        p *= np.array([MATIERE_DU_PREFIXE.get(c[0]) == matiere for c in self.codes])
        return p / p.sum() if p.sum() > 0 else p

    def info(self) -> dict:
        m = self.meta
        return {"disponible": True, "version": m["version"], "modele": m["modele"], "date_entrainement": m["date"],
                "etiquettes_entrainement": m["etiquettes"], "corrections": m.get("corrections", 0),
                "exactitude_test": (m.get("test") or {}).get("apres", {}).get("exactitude"),
                "test": m.get("test"), "exactitude_hors_pli": m.get("exactitude_hors_pli"),
                "precedente": m.get("precedente"), "plongements": m.get("plongements"),
                "questions_hors_pli": len(self.hors_pli)}


_verrou = threading.Lock()
_etat: dict = {"charge": False, "modele": None}


def modele() -> Classifieur | None:
    """Chargé au premier appel (le démarrage du service n'en dépend pas)."""
    with _verrou:
        if not _etat["charge"]:
            _etat["modele"], _etat["charge"] = Classifieur.charger(CHEMIN), True
        return _etat["modele"]


def recharger() -> Classifieur | None:
    with _verrou:
        _etat["modele"], _etat["charge"] = Classifieur.charger(CHEMIN), True
        return _etat["modele"]


def _index():
    from . import main  # au moment de l'appel : /plongements/recharger remplace main._index
    return main._index


def predire(cle: str, k: int = 3) -> dict:
    """Top-k chapitres de la matière de la question, journalisé. Sans modèle ou sans plongement :
    disponible = False et la raison."""
    clf, index = modele(), _index()
    if clf is None:
        return {"cle": cle, "disponible": False, "raison": f"aucun point de contrôle ({CHEMIN.name} absent)"}
    i = index.position.get(cle)
    if i is None:
        return {"cle": cle, "disponible": False, "version": clf.version,
                "raison": "pas de plongement pour cette question : relancer pipeline/plongements.py"}
    if index.vecteurs.shape[1] != clf.coef.shape[1]:
        return {"cle": cle, "disponible": False, "version": clf.version,
                "raison": f"plongements de dimension {index.vecteurs.shape[1]}, modèle {clf.coef.shape[1]}"}
    matiere = index.matieres[i]
    if cle in clf.hors_pli:
        p, source = clf.hors_pli[cle].astype(np.float64), "hors_pli"
    else:
        p, source = clf.probabilites(index.vecteurs[i], matiere), "modele"
    top = [{"chapitre": clf.codes[j], "probabilite": round(float(p[j]), 4)} for j in np.argsort(-p)[:k] if p[j] > 0]
    confiance = top[0]["probabilite"] if top else 0.0
    annote = index.chapitres[i]
    decision = stockage.journaliser(
        POLITIQUE, None, cle, None, None, confiance,
        sum(MATIERE_DU_PREFIXE.get(c[0]) == matiere for c in clf.codes),
        {"version": clf.version, "source": source, "top": top, "chapitre_annote": annote},
    )
    return {"cle": cle, "disponible": True, "version": clf.version, "source": source, "matiere": matiere,
            "chapitre_annote": annote, "chapitre": top[0]["chapitre"] if top else None, "confiance": confiance,
            "top": top, "decision_id": decision}


routeur = APIRouter(tags=["chapitres"])


@routeur.get("/chapitres/predire/{cle}")
def route_predire(cle: str, k: int = 3) -> dict:
    """Top-k (3 par défaut) chapitres de la matière de la question, probabilités calibrées."""
    return predire(cle, max(1, min(k, 16)))


@routeur.get("/chapitres/modele")
def route_modele() -> dict:
    clf = modele()
    return clf.info() if clf else {"disponible": False, "raison": f"aucun point de contrôle ({CHEMIN})"}


@routeur.post("/chapitres/recharger")
def route_recharger() -> dict:
    """À appeler après `ml.chapitres.reentrainer` + `ml.chapitres.exporter_service`."""
    avant = _etat["modele"].version if _etat["modele"] else None
    clf = recharger()
    return {**(clf.info() if clf else {"disponible": False}), "version_avant_rechargement": avant}


@routeur.get("/classement/{cle}")
def classement(cle: str) -> dict:
    """Même forme qu'avant (cle, chapitre, confiance, votes) : le classifieur entraîné s'il a un
    point de contrôle et un plongement pour la question, sinon le vote des 7 plus proches voisins.
    Enregistré avant la route historique de main.py, qu'il remplace."""
    d = predire(cle)
    if d["disponible"]:
        return {"cle": cle, "chapitre": d["chapitre"], "confiance": d["confiance"],
                "votes": {t["chapitre"]: t["probabilite"] for t in d["top"]},
                "source": d["source"], "version": d["version"], "decision_id": d["decision_id"]}
    return {"cle": cle, **_index().classer(cle), "source": "knn"}
