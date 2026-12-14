"""API du microservice IA (FastAPI).

Le service ne connaît que les paramètres IRT des questions, synchronisés par
l'API principale (POST /banque/synchroniser). Les règles métier (concours,
statut, formes A/B réservées) restent dans l'API principale, qui transmet à
chaque appel la liste des questions candidates.

Chaque décision temps réel (choix de question) est journalisée avec un score de
confiance, puis contrôlée a posteriori (section 5.7 du cahier des charges).
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

import numpy as np
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from irt_engine import (
    ItemBank,
    calibrate_rasch,
    chapter_mastery,
    estimate_eap,
    select_max_information,
    select_random,
    select_staircase,
    select_training,
)

from . import chapitres as classifieur_chapitres
from . import modele_apprenant, stockage
from .politiques import SD_PRIOR_MIN, select_training_multi, select_training_robuste
from .similarite import Index

SE_ARRET = 0.5  # critère d'arrêt de l'évaluation adaptative (F-13)
PRIOR_SD = 1.0
# Seules les politiques d'entraînement utilisent l'a priori inter-sessions ; les politiques de
# mesure (adaptatif, diagnostic) et les baselines restent des mesures indépendantes.
POLITIQUES_A_PRIORI = frozenset({"entrainement", "entrainement_multi", "entrainement_chapitre",
                                 "entrainement_robuste", "entrainement_melange"})

_items: dict[str, dict] = {}
_index = Index()
_rng = np.random.default_rng()


@asynccontextmanager
async def demarrer(_: FastAPI):
    global _index
    _items.update({it["cle"]: it for it in stockage.charger_items()})
    _index = Index.charger()
    yield


app = FastAPI(
    title="Microservice IA — moteur IRT",
    description="Sélection adaptative, estimation du niveau, calibration, exercices similaires.",
    version="1.0.0",
    lifespan=demarrer,
)
app.include_router(classifieur_chapitres.routeur)  # avant /classement/{cle} plus bas : le classifieur entraîné le remplace


# --------------------------------------------------------------- modèles d'API
class Item(BaseModel):
    cle: str
    matiere: str
    chapitre: str
    a: float = 1.0
    b: float = 0.0
    c: float = Field(0.25, ge=0, lt=1)


class Synchronisation(BaseModel):
    items: list[Item]


class PrioriChapitre(BaseModel):
    theta: float
    sd: float = Field(..., gt=0)


class APriori(BaseModel):
    """Niveau tiré des sessions PRÉCÉDENTES (POST /apprenant/etat), jamais de la session en cours."""

    theta: float
    se: float = Field(..., gt=0)
    chapitres: dict[str, PrioriChapitre] = {}


class DemandeSelection(BaseModel):
    politique: Literal["adaptatif", "entrainement", "entrainement_multi", "entrainement_chapitre", "aleatoire",
                       "staircase", "chapitre", "diagnostic", "entrainement_robuste", "entrainement_melange"]
    session_ref: str | None = None
    deja_posees: list[str] = []
    reponses: list[float | None] = Field([], description="1 juste, 0 faux, null « je ne sais pas »")
    candidats: list[str] = Field(..., description="Questions autorisées par l'API principale")
    nb_max: int = 20
    probabilite_cible: float = 0.7
    a_priori: APriori | None = Field(None, description="Facultatif ; utilisé par les seules politiques d'entraînement")
    # Apprentissage en ligne (docs/demarrage_froid.md, « Dans le produit ») : l'API principale envoie
    # les b apprises avec la requête ; la banque synchronisée garde la b de référence.
    difficultes: dict[str, float] = Field({}, description="b apprises en ligne, par clé ; politiques "
                                          "d'entraînement seulement (les mesures gardent la b synchronisée)")
    nb_reponses: dict[str, float] = Field({}, description="Réponses qui soutiennent la b de chaque clé "
                                          "(absente = 0) ; poids IRT de entrainement_melange")


class Selection(BaseModel):
    cle: str | None
    termine: bool
    theta: float
    se: float
    confiance: float
    politique: str
    decision_id: int | None = None


class DemandeEstimation(BaseModel):
    cles: list[str]
    reponses: list[float | None]


class Estimation(BaseModel):
    theta: float
    se: float
    confiance: float
    chapitres: dict[str, float]


class ReponseDatee(BaseModel):
    cle: str
    note: float | None = Field(..., ge=0, le=1, description="1 juste, 0 faux, null « je ne sais pas » (= faux)")
    horodatage: datetime


class DemandeEtat(BaseModel):
    historique: list[ReponseDatee]
    maintenant: datetime | None = Field(None, description="Date de l'état ; défaut : maintenant (UTC)")
    matiere: str | None = Field(None, description="Ne garder que cette matière (un niveau global par matière)")


class NiveauChapitre(BaseModel):
    theta: float
    sd: float
    n: int
    derniere: datetime | None


class NiveauGlobal(BaseModel):
    theta: float
    sd: float
    n: int


class EtatApprenant(BaseModel):
    globale: NiveauGlobal
    chapitres: dict[str, NiveauChapitre]
    a_priori: APriori
    ignorees: int
    maintenant: datetime
    reglages: dict[str, float]


class DemandeCalibration(BaseModel):
    cles: list[str]
    matrice: list[list[float | None]] = Field(..., description="candidats x questions : 1, 0 ou null")
    b_prior: list[float]
    c: list[float]
    b_prior_sd: float = 1.0


# --------------------------------------------------------------- utilitaires
def _banque(cles: list[str]) -> tuple[ItemBank, list[str], dict[str, int]]:
    """Construit une banque NumPy à partir des clés (dans l'ordre donné)."""
    inconnues = [c for c in cles if c not in _items]
    if inconnues:
        raise HTTPException(422, f"questions inconnues du service IA (synchroniser la banque) : {inconnues[:5]}")
    chapitres = sorted({_items[c]["chapitre"] for c in cles})
    code = {ch: i for i, ch in enumerate(chapitres)}
    bank = ItemBank(
        a=np.array([_items[c]["a"] for c in cles], float),
        b=np.array([_items[c]["b"] for c in cles], float),
        c=np.array([_items[c]["c"] for c in cles], float),
        chapter=np.array([code[_items[c]["chapitre"]] for c in cles], np.int64),
    )
    return bank, chapitres, {c: i for i, c in enumerate(cles)}


def _vers_tableau(reponses: list[float | None]) -> np.ndarray:
    return np.array([np.nan if r is None else float(r) for r in reponses], float)


def _confiance(se: float) -> float:
    """Part de la variance a priori levée par les réponses, dans [0, 1]."""
    return float(np.clip(1.0 - (se / PRIOR_SD) ** 2, 0.0, 1.0))


# --------------------------------------------------------------- routes
@app.get("/sante")
def sante() -> dict:
    return {"statut": "ok", "items": len(_items), "plongements": len(_index), "modele_plongements": _index.modele}


@app.post("/banque/synchroniser")
def synchroniser(donnees: Synchronisation) -> dict:
    items = [it.model_dump() for it in donnees.items]
    if len({it["cle"] for it in items}) != len(items):
        raise HTTPException(422, "clés en double dans la banque envoyée")
    stockage.remplacer_items(items)
    _items.clear()
    _items.update({it["cle"]: it for it in items})
    return {"items": len(_items)}


@app.post("/selection", response_model=Selection)
def selection(d: DemandeSelection) -> Selection:
    if len(d.deja_posees) != len(d.reponses):
        raise HTTPException(422, "deja_posees et reponses doivent avoir la même longueur")
    candidats = [c for c in dict.fromkeys(d.candidats) if c not in set(d.deja_posees)]
    cles = list(d.deja_posees) + candidats
    if not cles:
        raise HTTPException(422, "aucune question")
    bank, chapitres, position = _banque(cles)
    administrees = [position[c] for c in d.deja_posees]
    reponses = _vers_tableau(d.reponses)
    utilise = d.a_priori is not None and d.politique in POLITIQUES_A_PRIORI
    trace = {} if d.a_priori is None else {"a_priori": "utilise" if utilise else "ignore"}
    if d.difficultes and d.politique in POLITIQUES_A_PRIORI:  # entraînement : b apprises en ligne
        bank = ItemBank(a=bank.a, b=np.array([d.difficultes.get(c, b) for c, b in zip(cles, bank.b)], float),
                        c=bank.c, chapter=bank.chapter)
        trace["b_en_ligne"] = sum(c in d.difficultes for c in cles)
    priors_chapitres = None
    if utilise:
        est = estimate_eap(bank, administrees, reponses, prior_mean=d.a_priori.theta,
                           prior_sd=max(d.a_priori.se, SD_PRIOR_MIN))
        code = {ch: i for i, ch in enumerate(chapitres)}
        priors_chapitres = {code[ch]: (p.theta, p.sd) for ch, p in d.a_priori.chapitres.items() if ch in code}
        trace["a_priori_chapitres"] = len(priors_chapitres)
    else:
        est = estimate_eap(bank, administrees, reponses)

    n = len(d.deja_posees)
    fini = n >= d.nb_max or not candidats or (d.politique == "adaptatif" and n > 0 and est.sd <= SE_ARRET)
    if fini:
        decision = stockage.journaliser(d.politique, d.session_ref, None, est.theta, est.sd,
                                        _confiance(est.sd), len(candidats), {"arret": True, "n": n, **trace})
        return Selection(cle=None, termine=True, theta=est.theta, se=est.sd, confiance=_confiance(est.sd),
                         politique=d.politique, decision_id=decision)

    if d.politique == "adaptatif":
        choix = select_max_information(bank, administrees, est.theta, _rng, top_k=3)
    elif d.politique in ("entrainement", "entrainement_multi"):
        # Défaut depuis la simulation de docs/simulation_apprentissage.md (section 7) : trois chapitres
        # faibles (app/politiques.py). « entrainement_chapitre » garde l'ancienne politique (un seul chapitre).
        choix = select_training_multi(bank, administrees, reponses, est.theta, _rng,
                                      target_probability=d.probabilite_cible, chapter_prior=priors_chapitres)
    elif d.politique == "entrainement_chapitre" and utilise:
        # Même choix que select_training (un seul chapitre), mais à partir des a priori de chapitre.
        choix = select_training_multi(bank, administrees, reponses, est.theta, _rng,
                                      target_probability=d.probabilite_cible, n_chapters=1,
                                      chapter_prior=priors_chapitres)
    elif d.politique == "entrainement_chapitre":
        choix = select_training(bank, administrees, reponses, est.theta, _rng,
                                target_probability=d.probabilite_cible)
    elif d.politique == "entrainement_robuste":
        # Démarrage à froid (docs/demarrage_froid.md) : chapitres faibles classés par taux de réussite,
        # sans les difficultés. Sans compteurs de réponses par question, pas de passage vers l'IRT.
        choix = select_training_robuste(bank, administrees, reponses, est.theta, _rng,
                                        target_probability=d.probabilite_cible, chapter_prior=priors_chapitres)
    elif d.politique == "entrainement_melange":
        # Meilleur bras de docs/demarrage_froid.md : classement des chapitres qui passe du taux de
        # réussite à l'IRT à mesure que les questions accumulent des réponses (poids n̄ / (n̄ + 10)).
        n_reponses = np.array([d.nb_reponses.get(c, 0.0) for c in cles], float)
        choix = select_training_robuste(bank, administrees, reponses, est.theta, _rng,
                                        target_probability=d.probabilite_cible, chapter_prior=priors_chapitres,
                                        n_reponses=n_reponses)
    elif d.politique == "staircase":
        choix = select_staircase(bank, administrees, reponses, _rng)
    elif d.politique == "diagnostic":
        choix = position[candidats[0]]  # forme fixe : ordre imposé par l'API principale
    else:  # aleatoire, chapitre
        choix = select_random(bank, administrees, _rng)

    cle = cles[choix]
    decision = stockage.journaliser(
        d.politique, d.session_ref, cle, est.theta, est.sd, _confiance(est.sd), len(candidats),
        {"n": n, "b": float(bank.b[choix]), "chapitre": _items[cle]["chapitre"], **trace},
    )
    return Selection(cle=cle, termine=False, theta=est.theta, se=est.sd, confiance=_confiance(est.sd),
                     politique=d.politique, decision_id=decision)


@app.post("/estimation", response_model=Estimation)
def estimation(d: DemandeEstimation) -> Estimation:
    if len(d.cles) != len(d.reponses):
        raise HTTPException(422, "cles et reponses doivent avoir la même longueur")
    if not d.cles:
        return Estimation(theta=0.0, se=PRIOR_SD, confiance=0.0, chapitres={})
    bank, chapitres, _ = _banque(d.cles)
    administrees = list(range(len(d.cles)))
    reponses = _vers_tableau(d.reponses)
    est = estimate_eap(bank, administrees, reponses)
    maitrise = chapter_mastery(bank, administrees, reponses, est.theta)
    return Estimation(theta=est.theta, se=est.sd, confiance=_confiance(est.sd),
                      chapitres={chapitres[i]: round(v, 3) for i, v in maitrise.items()})


def _date(jours: float) -> datetime:
    return datetime.fromtimestamp(jours * modele_apprenant.SECONDES_PAR_JOUR, tz=timezone.utc)


@app.post("/apprenant/etat", response_model=EtatApprenant)
def apprenant_etat(d: DemandeEtat) -> EtatApprenant:
    """Niveau persistant de l'élève (global et par chapitre) sur tout son historique horodaté.

    Pour /selection, l'API principale calcule cet état au DÉBUT de la session (historique
    des sessions précédentes seulement) et renvoie son bloc a_priori, inchangé, à chaque
    appel de la session : les réponses de la session sont ajoutées par /selection.
    """
    maintenant = d.maintenant or datetime.now(timezone.utc)
    if d.matiere is not None:
        matieres = {d.matiere}
    else:
        matieres = {_items[r.cle]["matiere"] for r in d.historique if r.cle in _items}
    items = {c: (it["a"], it["b"], it["c"], it["chapitre"]) for c, it in _items.items() if it["matiere"] in matieres}
    historique = [(r.cle, r.note, r.horodatage) for r in d.historique
                  if r.cle not in _items or _items[r.cle]["matiere"] in matieres]
    e = modele_apprenant.etat(items, historique, maintenant)
    chapitres = {ch: NiveauChapitre(theta=round(v["theta"], 4), sd=round(v["sd"], 4), n=v["n"],
                                    derniere=None if v["derniere"] is None else _date(v["derniere"]))
                 for ch, v in e["chapitres"].items()}
    g = e["globale"]
    return EtatApprenant(
        globale=NiveauGlobal(theta=round(g["theta"], 4), sd=round(g["sd"], 4), n=g["n"]),
        chapitres=chapitres,
        a_priori=APriori(theta=round(g["theta"], 4), se=round(g["sd"], 4),
                         chapitres={ch: PrioriChapitre(theta=v.theta, sd=v.sd) for ch, v in chapitres.items()}),
        ignorees=e["ignorees"],
        maintenant=maintenant,
        reglages=e["reglages"],
    )


@app.post("/calibration")
def calibration(d: DemandeCalibration) -> dict:
    n = len(d.cles)
    if any(len(ligne) != n for ligne in d.matrice) or len(d.b_prior) != n or len(d.c) != n:
        raise HTTPException(422, "matrice, b_prior et c doivent avoir une colonne par question")
    if not d.matrice:
        raise HTTPException(422, "matrice vide")
    x = np.array([[np.nan if v is None else v for v in ligne] for ligne in d.matrice], float)
    res = calibrate_rasch(x, c=d.c, b_prior_mean=d.b_prior, b_prior_sd=d.b_prior_sd)
    return {"cles": d.cles, "b": res.b.round(4).tolist(), "se": res.se.round(4).tolist(),
            "confiance": res.confidence.round(4).tolist(), "iterations": res.n_iter}


@app.get("/similaires/{cle}")
def similaires(cle: str, k: int = 5) -> dict:
    if not len(_index):
        return {"cle": cle, "similaires": [], "disponible": False}
    return {"cle": cle, "disponible": True,
            "similaires": [{"cle": c, "score": round(s, 4)} for c, s in _index.voisins(cle, k=k, autres_sujets=True)]}


@app.get("/classement/{cle}")
def classement(cle: str) -> dict:
    return {"cle": cle, **_index.classer(cle)}


@app.post("/plongements/recharger")
def recharger_plongements() -> dict:
    global _index
    _index = Index.charger()
    return {"plongements": len(_index), "modele": _index.modele}


@app.get("/decisions")
def journal(limite: int = 100, session_ref: str | None = None) -> list[dict]:
    """Journal des décisions temps réel, pour le contrôle a posteriori (HITL)."""
    return stockage.decisions(limite, session_ref)
