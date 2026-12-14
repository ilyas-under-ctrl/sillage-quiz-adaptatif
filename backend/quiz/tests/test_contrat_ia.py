"""Contrat API principale <-> microservice IA, sans serveur : httpx est routé vers l'app FastAPI en mémoire.

Protège contre une dérive des deux côtés (nom de politique, forme des
réponses) qui ferait basculer silencieusement toutes les sessions en mode
dégradé. La base du service IA est un fichier temporaire.
"""

from pathlib import Path

import pytest
from django.conf import settings

from banque.models import Question
from quiz.models import ProfilNiveau, Session

pytest.importorskip("fastapi")
pytest.importorskip("numpy")
DOSSIER_IA = Path(settings.BASE_DIR).parent / "services" / "ia"


@pytest.fixture
def vraie_ia(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(DOSSIER_IA))
    from fastapi.testclient import TestClient

    from app import main, stockage
    from app.similarite import Index

    monkeypatch.setattr(stockage, "CHEMIN", tmp_path / "ia.sqlite3")
    monkeypatch.setattr(main, "_index", Index())
    main._items.clear()
    client = TestClient(main.app)

    def requete(methode, url, timeout=None, **kw):
        assert url.startswith(settings.IA_URL)
        return client.request(methode, url[len(settings.IA_URL):], **kw)

    monkeypatch.setattr("quiz.ia.httpx.request", requete)
    yield client
    main._items.clear()


def test_session_adaptative_complete_avec_le_vrai_moteur(api_validateur, api_candidat, creer_question, vraie_ia):
    for i, (chapitre, difficulte) in enumerate([("M01", 1), ("M01", 3), ("M02", 2), ("M02", 4), ("M01", 5),
                                                ("M02", 3)]):
        creer_question(f"q{i}", chapitre_id=chapitre, difficulte_estimee=difficulte, b=difficulte - 3.0)
    assert api_validateur.post("/api/validation/synchroniser-ia/").json() == {"items": 6}

    r = api_candidat.post("/api/sessions/", {"mode": "adaptatif", "matiere": "mathematiques", "nb_max": 5},
                          format="json")
    assert r.status_code == 201 and r.json()["degrade"] is False
    sid, courante = r.json()["id"], r.json()["question_courante"]["cle"]
    n = 0
    while courante:
        q = Question.objects.get(cle=courante)
        corps = api_candidat.post(f"/api/sessions/{sid}/repondre/",
                                  {"cle": courante, "reponse": str(q.bonne_reponse if n % 2 else 0)},
                                  format="json").json()
        assert corps["degrade"] is False, corps
        n += 1
        courante = (corps["session"]["question_courante"] or {}).get("cle")
    assert n == 5                                                # nb_max respecté par le moteur
    session = Session.objects.get(pk=sid)
    assert session.termine and 0 < session.se < 1
    assert set(ProfilNiveau.objects.filter(session=session, chapitre__isnull=False)
               .values_list("chapitre_id", flat=True)) <= {"M01", "M02"}
    journal = vraie_ia.get("/decisions", params={"session_ref": f"session-{sid}"}).json()
    assert len(journal) == 6 and journal[0]["details"].get("arret") is True


def test_entrainement_melange_et_b_apprises_avec_le_vrai_moteur(api_validateur, api_candidat, creer_question,
                                                                vraie_ia, settings):
    """Interrupteur « melange » : le vrai service accepte la politique et les champs en ligne."""
    settings.DIFFICULTE_EN_LIGNE = "melange"
    for i, chapitre in enumerate(["M01", "M01", "M02", "M02"]):
        creer_question(f"q{i}", chapitre_id=chapitre)
    assert api_validateur.post("/api/validation/synchroniser-ia/").json() == {"items": 4}
    r = api_candidat.post("/api/sessions/", {"mode": "entrainement", "matiere": "mathematiques"},
                          format="json")
    assert r.status_code == 201 and r.json()["degrade"] is False
    sid, courante = r.json()["id"], r.json()["question_courante"]["cle"]
    corps = api_candidat.post(f"/api/sessions/{sid}/repondre/", {"cle": courante, "reponse": "1"},
                              format="json").json()
    assert corps["degrade"] is False, corps
    q = Question.objects.get(cle=courante)
    assert q.nb_maj_en_ligne == 1 and q.b_en_ligne is not None and q.b == 0.0
    journal = vraie_ia.get("/decisions", params={"session_ref": f"session-{sid}"}).json()
    assert {d["politique"] for d in journal} == {"entrainement_melange"}
    assert journal[0]["details"]["b_en_ligne"] == 1                 # la b apprise a voyagé avec la requête
