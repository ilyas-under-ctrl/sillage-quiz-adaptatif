"""Outils des tests de progression : date du jour maîtrisée, réponses passées fabriquées."""

from datetime import date, timedelta

import pytest

from banque.models import Question
from progression import services
from progression.models import ActiviteJour
from quiz.models import Reponse, Session

AUJOURDHUI = date(2026, 11, 25)  # mercredi ; semaine du lundi 23 au dimanche 29


@pytest.fixture(autouse=True)
def jour(monkeypatch):
    """Date du jour (Africa/Casablanca) fixée ; jour.aller(d) la change en cours de test."""

    class Jour:
        valeur = AUJOURDHUI

        def aller(self, d: date) -> None:
            self.valeur = d

    j = Jour()
    monkeypatch.setattr(services, "aujourdhui", lambda: j.valeur)
    return j


@pytest.fixture
def passe(db):
    """Fabrique des réponses déjà comptées dans une session terminée (historique de l'élève)."""

    def fabrique(utilisateur, questions: list[Question], correctes: list[bool | None], mode="entrainement"):
        session = Session.objects.create(utilisateur=utilisateur, mode=mode, matiere_id="mathematiques",
                                         termine=True)
        for i, (q, c) in enumerate(zip(questions, correctes), start=1):
            Reponse.objects.create(session=session, question=q, ordre=i, correcte=c, xp=0)
        return session

    return fabrique


@pytest.fixture
def activite(db):
    def fabrique(utilisateur, *jours_avant: int, xp=10, questions=1, **champs):
        for k in jours_avant:
            ActiviteJour.objects.create(utilisateur=utilisateur, date=AUJOURDHUI - timedelta(days=k), xp=xp,
                                        questions=questions, **champs)

    return fabrique


def demarrer(client, **donnees):
    return client.post("/api/sessions/", donnees, format="json")


def repondre(client, sid, cle, reponse=None, **extra):
    return client.post(f"/api/sessions/{sid}/repondre/", {"cle": cle, "reponse": reponse, **extra}, format="json")


def bonne(cle):
    return str(Question.objects.get(cle=cle).bonne_reponse)


def jouer(client, sid, premiere, saisies):
    """Répond à la suite ; saisies : liste de « juste », « faux » ou None (je ne sais pas)."""
    courante, corps = premiere, None
    for s in saisies:
        valeur = bonne(courante) if s == "juste" else ("0" if s == "faux" else None)
        r = repondre(client, sid, courante, valeur)
        assert r.status_code == 200, r.content
        corps = r.json()
        courante = (corps["session"]["question_courante"] or {}).get("cle")
    return corps, courante
