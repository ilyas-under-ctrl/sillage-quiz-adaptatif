"""Client HTTP du microservice IA (quiz/ia.py).

Le service IA peut tomber : la plateforme doit continuer à servir des questions
(mode dégradé signalé par « degrade »), et ne jamais renvoyer une erreur 500 au
candidat pour une panne du moteur. On ne simule que la frontière httpx.
"""

import math

import httpx
import pytest

from quiz import ia


def reponse_http(statut: int, corps=None, methode="POST", url="http://ia.test.invalid/x") -> httpx.Response:
    return httpx.Response(statut, json=corps if corps is not None else {}, request=httpx.Request(methode, url))


def test_appel_vise_le_service_configure_avec_le_delai(monkeypatch, settings):
    settings.IA_URL = "http://ia.exemple:8200"
    settings.IA_TIMEOUT = 1.5
    vus = []

    def requete(methode, url, **kw):
        vus.append((methode, url, kw))
        return reponse_http(200, {"theta": 0.3, "se": 0.4, "confiance": 0.84, "chapitres": {}}, methode, url)

    monkeypatch.setattr("quiz.ia.httpx.request", requete)
    est = ia.estimation(["q1"], [1.0])
    assert est["theta"] == 0.3 and "degrade" not in est
    methode, url, kw = vus[0]
    assert (methode, url) == ("POST", "http://ia.exemple:8200/estimation")
    assert kw["timeout"] == 1.5
    assert kw["json"] == {"cles": ["q1"], "reponses": [1.0]}


@pytest.mark.parametrize("panne", [
    lambda m, u, **kw: (_ for _ in ()).throw(httpx.ConnectError("refus", request=httpx.Request(m, u))),
    lambda m, u, **kw: (_ for _ in ()).throw(httpx.ReadTimeout("lent", request=httpx.Request(m, u))),
    lambda m, u, **kw: reponse_http(500, {"detail": "boum"}, m, u),
    lambda m, u, **kw: reponse_http(422, {"detail": "questions inconnues"}, m, u),
])
def test_toute_panne_http_devient_ia_indisponible(monkeypatch, panne):
    monkeypatch.setattr("quiz.ia.httpx.request", panne)
    with pytest.raises(ia.IAIndisponible):
        ia._appel("POST", "/selection", json={})


def test_selection_degradee_diagnostic_suit_l_ordre_impose(ia_hors_ligne):
    choix = ia.selection("diagnostic", "s", ["q1"], [1.0], ["q1", "q3", "q2"], 20)
    assert choix == {"cle": "q3", "termine": False, "theta": 0.0, "se": 1.0, "confiance": 0.0,
                     "politique": "diagnostic", "degrade": True}
    assert ia_hors_ligne, "le client doit d'abord tenter le service"


def test_selection_degradee_tire_une_question_non_posee(ia_hors_ligne):
    for _ in range(30):
        choix = ia.selection("adaptatif", "s", ["q1", "q2"], [1.0, 0.0], ["q1", "q2", "q3", "q4"], 20)
        assert choix["cle"] in {"q3", "q4"} and not choix["termine"] and choix["degrade"]


@pytest.mark.parametrize("deja, candidats, nb_max", [
    (["q1", "q2"], ["q1", "q2", "q3"], 2),     # nb_max atteint
    (["q1"], ["q1"], 20),                      # plus de candidate
    ([], [], 20),
])
def test_selection_degradee_termine(ia_hors_ligne, deja, candidats, nb_max):
    choix = ia.selection("adaptatif", "s", deja, [1.0] * len(deja), candidats, nb_max)
    assert choix["termine"] is True and choix["cle"] is None


def test_estimation_degradee_taux_de_reussite_lisse(ia_hors_ligne):
    est = ia.estimation(["q1", "q2", "q3", "q4"], [1.0, 1.0, 0.0, None])
    taux = (2 + 1) / (3 + 2)
    assert est["theta"] == pytest.approx(math.log(taux / (1 - taux)), abs=1e-3)
    assert est["se"] == 1.0 and est["chapitres"] == {} and est["degrade"] is True
    assert ia.estimation([], [])["theta"] == 0.0


def test_lectures_degradees_ne_cassent_pas(ia_hors_ligne):
    assert ia.similaires("q1") == []
    assert ia.decisions() == []
    assert ia.sante()["statut"] == "indisponible"


def test_ecritures_signalent_la_panne(ia_hors_ligne):
    with pytest.raises(ia.IAIndisponible):
        ia.synchroniser([])
    with pytest.raises(ia.IAIndisponible):
        ia.calibration(["q1"], [[1.0]], [0.0], [0.25])
