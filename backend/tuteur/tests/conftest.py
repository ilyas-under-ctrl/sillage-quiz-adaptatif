"""Fixtures du tuteur : aucun appel réseau, un faux client Anthropic qui garde les requêtes."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from banque.models import Question

SOLUTION = ("On pose $u = x - 1$.\n\nAlors $f(u) = u^2$ et la limite se lit directement.\n\n"
            "Donc la limite vaut $1$, réponse **B**.")
DERNIER_PARAGRAPHE = "Donc la limite vaut $1$, réponse **B**."


def pytest_configure(config):
    config.addinivalue_line("markers", "reel: appelle la vraie API (TUTEUR_SMOKE=1 et ANTHROPIC_API_KEY requis)")


class AccesAnthropicInterdit(AssertionError):
    pass


@pytest.fixture(autouse=True)
def _anthropic_coupe(request, monkeypatch):
    """Par défaut : pas de clé, et toute création de client échoue (le test doit le simuler)."""
    if request.node.get_closest_marker("reel"):
        return
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    for nom in ("TUTEUR_QUOTA_JOUR", "TUTEUR_PLAFOND_JOUR_USD", "TUTEUR_MODELE", "TUTEUR_ACTIF"):
        monkeypatch.delenv(nom, raising=False)

    def interdit(cle):
        raise AccesAnthropicInterdit("client Anthropic non simulé")

    monkeypatch.setattr("tuteur.services.creer_client", interdit)


class FauxClient:
    """Imite client.messages.create : garde chaque appel, renvoie une réponse configurable."""

    def __init__(self):
        self.appels: list[dict] = []
        self.texte = "Regarde le comportement de $f$ près de $1$."
        self.stop_reason = "end_turn"
        self.usage = {"input_tokens": 1000, "output_tokens": 200, "cache_creation_input_tokens": 0,
                      "cache_read_input_tokens": 800}
        self.erreur: Exception | None = None
        self.messages = self

    def create(self, **kwargs):
        self.appels.append(kwargs)
        if self.erreur is not None:
            raise self.erreur
        contenu = [SimpleNamespace(type="text", text=self.texte)] if self.texte else []
        return SimpleNamespace(content=contenu, stop_reason=self.stop_reason, usage=SimpleNamespace(**self.usage))

    @property
    def dernier(self) -> dict:
        return self.appels[-1]


@pytest.fixture
def faux_client(monkeypatch) -> FauxClient:
    faux = FauxClient()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "cle-de-test")
    monkeypatch.setattr("tuteur.services.creer_client", lambda cle: faux)
    return faux


@pytest.fixture
def qcm(creer_question):
    return creer_question("m1", options=["0", "1", "2", "3"], bonne_reponse=1, explication="EXPLICATION-STOCKEE",
                          solution=SOLUTION, solution_reponse="1", verification_solution="accord",
                          contexte="Soit $f(x) = x^2$.", figure_description="Courbe de f.")


def demarrer(client, **donnees):
    return client.post("/api/sessions/", {"matiere": "mathematiques", **donnees}, format="json")


def repondre(client, session_id, cle, reponse=None):
    return client.post(f"/api/sessions/{session_id}/repondre/", {"cle": cle, "reponse": reponse}, format="json")


def indice(client, session_id, cle, niveau):
    return client.post("/api/tuteur/indice/", {"session": session_id, "cle": cle, "niveau": niveau}, format="json")


def expliquer(client, session_id, cle, message="Pourquoi ma réponse est fausse ?"):
    return client.post("/api/tuteur/expliquer/", {"session": session_id, "cle": cle, "message": message},
                       format="json")


def requete_texte(kwargs: dict) -> str:
    """Tout ce qui part vers le modèle (system + messages), en un texte."""
    morceaux = [b["text"] for b in kwargs["system"]]
    morceaux += [m["content"] if isinstance(m["content"], str) else str(m["content"]) for m in kwargs["messages"]]
    return "\n".join(morceaux)


__all__ = ["DERNIER_PARAGRAPHE", "SOLUTION", "Question", "demarrer", "expliquer", "indice", "repondre",
           "requete_texte"]
