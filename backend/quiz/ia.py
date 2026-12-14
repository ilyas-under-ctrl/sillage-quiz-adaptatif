"""Client du microservice IA.

Si le service ne répond pas, la plateforme reste utilisable : la sélection se
replie sur un tirage aléatoire et l'estimation sur le taux de réussite. Le
repli est signalé dans la réponse (champ "degrade") et dans les journaux.
"""

from __future__ import annotations

import logging
import math
import random

import httpx
from django.conf import settings

journal = logging.getLogger(__name__)


class IAIndisponible(RuntimeError):
    pass


def _appel(methode: str, chemin: str, **kwargs) -> dict | list:
    try:
        reponse = httpx.request(methode, f"{settings.IA_URL}{chemin}", timeout=settings.IA_TIMEOUT, **kwargs)
        reponse.raise_for_status()
        return reponse.json()
    except httpx.HTTPError as exc:
        journal.warning("service IA indisponible (%s %s) : %s", methode, chemin, exc)
        raise IAIndisponible(str(exc)) from exc


def synchroniser(items: list[dict]) -> int:
    return _appel("POST", "/banque/synchroniser", json={"items": items})["items"]


def selection(politique: str, session_ref: str, deja_posees: list[str], reponses: list[float | None],
              candidats: list[str], nb_max: int, a_priori: dict | None = None,
              options: dict | None = None) -> dict:
    """options : champs facultatifs de /selection (difficultes, nb_reponses ; quiz/difficultes.py)."""
    corps = {"politique": politique, "session_ref": session_ref, "deja_posees": deja_posees,
             "reponses": reponses, "candidats": candidats, "nb_max": nb_max}
    if a_priori:
        corps["a_priori"] = a_priori
    corps.update(options or {})
    try:
        return _appel("POST", "/selection", json=corps)
    except IAIndisponible:
        restants = [c for c in candidats if c not in set(deja_posees)]
        fini = len(deja_posees) >= nb_max or not restants
        if politique == "diagnostic":
            cle = None if fini else restants[0]
        else:
            cle = None if fini else random.choice(restants)
        return {"cle": cle, "termine": fini, "theta": 0.0, "se": 1.0, "confiance": 0.0,
                "politique": politique, "degrade": True}


def etat_apprenant(historique: list[dict], matiere: str) -> dict | None:
    """État de l'apprenant (niveau global et par chapitre) ; None si le service ne répond pas."""
    try:
        return _appel("POST", "/apprenant/etat", json={"historique": historique, "matiere": matiere})
    except IAIndisponible:
        return None


def estimation(cles: list[str], reponses: list[float | None]) -> dict:
    try:
        return _appel("POST", "/estimation", json={"cles": cles, "reponses": reponses})
    except IAIndisponible:
        notes = [r for r in reponses if r is not None]
        taux = (sum(notes) + 1) / (len(notes) + 2)
        return {"theta": round(math.log(taux / (1 - taux)), 3), "se": 1.0, "confiance": 0.0,
                "chapitres": {}, "degrade": True}


def similaires(cle: str, k: int = 5) -> list[dict]:
    try:
        return _appel("GET", f"/similaires/{cle}", params={"k": k}).get("similaires", [])
    except IAIndisponible:
        return []


def classement(cle: str) -> dict:
    return _appel("GET", f"/classement/{cle}")


def calibration(cles: list[str], matrice: list[list[float | None]], b_prior: list[float], c: list[float]) -> dict:
    return _appel("POST", "/calibration", json={"cles": cles, "matrice": matrice, "b_prior": b_prior, "c": c})


def decisions(limite: int = 100) -> list[dict]:
    try:
        return _appel("GET", "/decisions", params={"limite": limite})
    except IAIndisponible:
        return []


def sante() -> dict:
    try:
        return _appel("GET", "/sante")
    except IAIndisponible as exc:
        return {"statut": "indisponible", "erreur": str(exc)}
