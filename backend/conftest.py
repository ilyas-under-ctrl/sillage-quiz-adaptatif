"""Fixtures partagées des tests de l'API.

Isolation :
- aucun test ne parle au vrai microservice IA (port 8200) : httpx est coupé par
  défaut ; un test choisit soit le faux service (`fake_ia`), soit la panne
  (`ia_hors_ligne`) ;
- les dossiers de données (figures, pages, référentiel) pointent vers tmp_path ;
- le cache (limitation de débit de la connexion) est vidé à chaque test.
"""

from __future__ import annotations

import httpx
import pytest
from rest_framework.test import APIClient

from banque.models import Chapitre, Matiere, Question


class AccesReseauInterdit(AssertionError):
    """Levée si un test appelle le vrai service IA sans l'avoir simulé."""


@pytest.fixture(autouse=True)
def _reseau_coupe(monkeypatch):
    def interdit(methode, url, **kwargs):
        raise AccesReseauInterdit(f"appel réseau non simulé : {methode} {url}")

    monkeypatch.setattr("quiz.ia.httpx.request", interdit)


@pytest.fixture(autouse=True)
def _donnees_isolees(settings, tmp_path):
    settings.DATA_DIR = tmp_path / "data"
    settings.FIGURES_DIR = settings.DATA_DIR / "figures"
    settings.PAGES_DIR = settings.DATA_DIR / "pages"
    settings.FIGURES_DIR.mkdir(parents=True)
    settings.PAGES_DIR.mkdir(parents=True)
    settings.IA_URL = "http://ia.test.invalid"
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # vitesse uniquement


@pytest.fixture(autouse=True)
def _cache_vide():
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


# ------------------------------------------------------------------ banque
@pytest.fixture
def banque(db):
    """Les quatre matières (dont la portée « physique-chimie ») et quelques chapitres."""
    for code, nom in {"mathematiques": "Mathématiques", "physique": "Physique", "chimie": "Chimie",
                      "physique-chimie": "Physique-chimie"}.items():
        Matiere.objects.create(code=code, nom=nom)
    for code, nom, matiere in [("M01", "Limites", "mathematiques"), ("M02", "Dérivation", "mathematiques"),
                               ("P01", "Ondes", "physique"), ("C01", "Cinétique", "chimie")]:
        Chapitre.objects.create(code=code, nom=nom, matiere_id=matiere)


@pytest.fixture
def creer_question(banque):
    """Fabrique de questions : QCM de maths à valider par défaut."""

    def fabrique(cle: str, **champs) -> Question:
        valeurs = {
            "concours": "ENSA", "matiere_id": "mathematiques", "chapitre_id": "M01", "annee": 2024,
            "enonce": f"Énoncé {cle}", "options": ["0", "1", "2", "3"], "bonne_reponse": 1,
            "explication": f"Correction {cle}", "statut": Question.Statut.A_VALIDER, "c": 0.25,
        }
        valeurs.update(champs)
        return Question.objects.create(cle=cle, **valeurs)

    return fabrique


# ------------------------------------------------------------------ comptes
@pytest.fixture
def creer_utilisateur(db, django_user_model):
    def fabrique(username: str, role: str = "candidat", **champs):
        return django_user_model.objects.create_user(username=username, password="MotDePasse-tres-sur-42",
                                                     role=role, **champs)

    return fabrique


@pytest.fixture
def candidat(creer_utilisateur):
    return creer_utilisateur("candidat1")


@pytest.fixture
def validateur(creer_utilisateur):
    return creer_utilisateur("validateur1", role="validateur")


def _client(utilisateur=None) -> APIClient:
    # raise_request_exception=False : une erreur 500 devient une réponse que le
    # test peut affirmer (utile pour les bogues marqués xfail).
    client = APIClient(raise_request_exception=False)
    if utilisateur is not None:
        client.force_authenticate(utilisateur)
    return client


@pytest.fixture
def api():
    return _client()


@pytest.fixture
def api_candidat(candidat):
    return _client(candidat)


@pytest.fixture
def api_validateur(validateur):
    return _client(validateur)


@pytest.fixture
def client_de():
    return _client


# ------------------------------------------------------------------ service IA
class FauxServiceIA:
    """Remplace quiz.ia._appel : un moteur déterministe et un journal des appels.

    /selection renvoie la première candidate pas encore posée ; la session se
    termine quand il n'en reste plus ou que nb_max est atteint.
    """

    def __init__(self):
        self.appels: list[tuple[str, str, dict]] = []
        self.chapitres = {"M01": 0.4}
        self.similaires: list[dict] = []
        self.sante = {"statut": "ok", "items": 0}

    def charges(self, chemin: str) -> list[dict]:
        return [kw.get("json") for _, c, kw in self.appels if c == chemin]

    def __call__(self, methode: str, chemin: str, **kw):
        self.appels.append((methode, chemin, kw))
        d = kw.get("json") or {}
        if chemin == "/selection":
            deja = d["deja_posees"]
            restants = [c for c in d["candidats"] if c not in deja]
            fini = len(deja) >= d["nb_max"] or not restants
            return {"cle": None if fini else restants[0], "termine": fini, "theta": 0.1 * len(deja),
                    "se": round(1.0 - 0.05 * len(deja), 3), "confiance": 0.5, "politique": d["politique"],
                    "decision_id": len(self.appels)}
        if chemin == "/apprenant/etat":
            chapitres = {c: {"theta": t, "sd": 0.5} for c, t in self.chapitres.items()}
            return {"globale": {"theta": 0.2, "sd": 0.8, "n": len(d["historique"])}, "chapitres": {},
                    "a_priori": {"theta": 0.2, "se": 0.8, "chapitres": chapitres}, "ignorees": 0}
        if chemin == "/estimation":
            notes = [r for r in d["reponses"] if r is not None]
            return {"theta": float(sum(notes)) - len(notes) / 2, "se": 0.6, "confiance": 0.64,
                    "chapitres": dict(self.chapitres)}
        if chemin.startswith("/similaires/"):
            return {"similaires": list(self.similaires)}
        if chemin == "/banque/synchroniser":
            return {"items": len(d["items"])}
        if chemin == "/decisions":
            return [{"id": 1, "politique": "adaptatif"}]
        if chemin == "/sante":
            return dict(self.sante)
        raise AssertionError(f"route IA inattendue : {methode} {chemin}")


@pytest.fixture
def fake_ia(monkeypatch) -> FauxServiceIA:
    faux = FauxServiceIA()
    monkeypatch.setattr("quiz.ia._appel", faux)
    return faux


@pytest.fixture
def ia_hors_ligne(monkeypatch):
    """Le service IA ne répond pas : la vraie fonction _appel reçoit une erreur réseau."""
    tentatives = []

    def panne(methode, url, **kwargs):
        tentatives.append((methode, url))
        raise httpx.ConnectError("connexion refusée", request=httpx.Request(methode, url))

    monkeypatch.setattr("quiz.ia.httpx.request", panne)
    return tentatives
