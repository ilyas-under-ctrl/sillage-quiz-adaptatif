"""Apprentissage en ligne des difficultés dans le produit (quiz/difficultes.py, docs/demarrage_froid.md).

Ce qui est protégé : la règle du produit rejoue exactement celle de l'étude ; une réponse
d'entraînement comptée déplace b_en_ligne dans sa transaction sans toucher la b de référence ;
une réponse renvoyée ne compte qu'une fois et une auto-évaluation en attente pas encore ; le
compte de démonstration, les épreuves masquées, les mesures et les formes A/B ne déplacent rien ;
l'interrupteur à trois positions ; la calibration par lots absorbe l'état en ligne au lieu de le
combattre ; la remise à zéro.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from django.conf import settings as conf
from django.core.management import call_command

from banque.models import Question
from progression.regles import COMPTE_DEMO
from quiz import difficultes, ia, services
from quiz.difficulte_en_ligne import difficulte_apprise
from quiz.models import Reponse, Session

DOSSIER_IA = Path(conf.BASE_DIR).parent / "services" / "ia"
JUSTE, FAUX = "1", "0"  # QCM de la fabrique : bonne_reponse = 1


@pytest.fixture(autouse=True)
def melange(settings):
    settings.DIFFICULTE_EN_LIGNE = "melange"


def session_de(utilisateur, mode="entrainement", theta=0.3, **champs) -> Session:
    return Session.objects.create(utilisateur=utilisateur, mode=mode, matiere_id="mathematiques", theta=theta,
                                  **champs)


def etat(cle: str) -> tuple[float, float | None, int]:
    q = Question.objects.get(cle=cle)
    return q.b, q.b_en_ligne, q.nb_maj_en_ligne


def attendu(b_prior: float, observations, c: float = 0.25) -> float:
    return difficulte_apprise(b_prior, 1.0, c, observations)[0]


# ------------------------------------------------------------------ même règle que l'étude
def test_la_regle_du_produit_rejoue_exactement_celle_de_l_etude(monkeypatch):
    np = pytest.importorskip("numpy")
    monkeypatch.syspath_prepend(str(DOSSIER_IA))
    from app.politiques import DifficulteEnLigne

    rng = np.random.default_rng(2026)
    b_annotees = np.array([-2.0, 0.0, 1.0, 2.0, 6.5, -9.0])  # ±6,5 / 9 : a priori ramené dans [-4, 4]
    a = np.ones(6)
    c = np.array([0.25, 0.25, 0.2, 0.0, 0.25, 1 / 3])
    vrai_b = rng.normal(0.0, 1.5, 6)
    etude = DifficulteEnLigne(b_annotees, a, c)
    flux: dict[int, list] = {i: [] for i in range(6)}
    for i in range(6):  # avant toute réponse, même point de départ (a priori resserré par la grille)
        assert difficulte_apprise(b_annotees[i], a[i], c[i], [])[0] == pytest.approx(etude.b[i], abs=1e-9)
    for _ in range(400):
        i = int(rng.integers(6))
        theta = float(rng.normal(0.0, 1.0))
        p = c[i] + (1 - c[i]) / (1 + math.exp(-(theta - vrai_b[i])))
        y = math.nan if rng.random() < 0.1 else float(rng.random() < p)  # 10 % de « je ne sais pas »
        etude.observer(i, theta, y)
        flux[i].append((theta, None if math.isnan(y) else y))
        b, sd, n = difficulte_apprise(b_annotees[i], a[i], c[i], flux[i])
        assert b == pytest.approx(etude.b[i], abs=1e-9)
        assert n == etude.n[i]
        assert sd == pytest.approx(etude.ecart_type(i), abs=1e-9)
    assert etude.n.sum() > 300


def test_le_chemin_du_produit_rejoue_l_etude_reponse_apres_reponse(creer_utilisateur, creer_question, fake_ia,
                                                                   monkeypatch):
    """Même flux par services.repondre (base, transaction, theta_avant) et par DifficulteEnLigne."""
    np = pytest.importorskip("numpy")
    monkeypatch.syspath_prepend(str(DOSSIER_IA))
    from app.politiques import DifficulteEnLigne

    cles, b_ref, c = ["m1", "m2", "m3"], [-1.0, 0.0, 2.0], [0.25, 0.25, 0.0]
    for cle, b, ci in zip(cles, b_ref, c):
        creer_question(cle, b=b, c=ci)
    etude = DifficulteEnLigne(np.array(b_ref), np.ones(3), np.array(c))
    rng = np.random.default_rng(7)
    for e in range(12):                               # 12 élèves × 3 questions = 36 réponses
        eleve = creer_utilisateur(f"eleve{e}")
        for i in rng.permutation(3):
            theta = round(float(rng.normal(0.0, 1.0)), 4)
            juste = bool(rng.random() < 0.6)
            services.repondre(session_de(eleve, theta=theta), cles[i], JUSTE if juste else FAUX, None, None)
            etude.observer(int(i), theta, float(juste))
            _, b_en_ligne, n = etat(cles[i])
            assert b_en_ligne == pytest.approx(etude.b[i], abs=1e-6) and n == etude.n[i]


# ------------------------------------------------------------------ mise à jour dans la transaction
def test_une_reponse_d_entrainement_apprend_b_sans_toucher_la_reference(candidat, creer_question, fake_ia):
    creer_question("m1", b=1.0)
    services.repondre(session_de(candidat, theta=0.3), "m1", JUSTE, None, None)
    b, b_en_ligne, n = etat("m1")
    assert b == 1.0                                         # la b de référence (a priori) est préservée
    assert n == 1 and b_en_ligne == pytest.approx(attendu(1.0, [(0.3, 1.0)]), abs=1e-6)
    assert b_en_ligne < 1.0                                 # réussie par un élève plus faible : plus facile
    assert Reponse.objects.get().theta_avant == 0.3         # theta d'AVANT la réponse, comme l'étude


def test_renvoyer_la_reponse_ne_compte_qu_une_fois(candidat, creer_question, fake_ia):
    creer_question("m1")
    session = session_de(candidat)
    services.repondre(session, "m1", JUSTE, None, None)
    premier = etat("m1")
    services.repondre(session, "m1", JUSTE, None, None)
    assert etat("m1") == premier and premier[2] == 1
    services.repondre(session, "m1", FAUX, None, None)      # la note renvoyée remplace, sans s'ajouter
    assert etat("m1")[1:] == (pytest.approx(attendu(0.0, [(0.3, 0.0)]), abs=1e-6), 1)


def test_une_auto_evaluation_en_attente_ne_compte_qu_une_fois_jugee(candidat, creer_question, fake_ia):
    creer_question("rc", type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None, reponse=r"\sqrt{2}",
                   c=0.0)
    session = session_de(candidat)
    services.repondre(session, "rc", "racine de deux", None, None)
    assert etat("rc")[1:] == (None, 0)
    services.repondre(session, "rc", "racine de deux", None, True)
    assert etat("rc")[1:] == (pytest.approx(attendu(0.0, [(0.3, 1.0)], c=0.0), abs=1e-6), 1)


@pytest.mark.parametrize("cas", ["demo", "diagnostic_en_cours", "concours_blanc_en_cours", "adaptatif",
                                 "revision", "je_ne_sais_pas"])
def test_reponses_exclues_ne_deplacent_pas_b(cas, candidat, creer_utilisateur, creer_question, fake_ia):
    creer_question("m1")
    eleve = creer_utilisateur(COMPTE_DEMO) if cas == "demo" else creer_utilisateur("exclu")
    mode = {"diagnostic_en_cours": "diagnostic", "concours_blanc_en_cours": "concours_blanc",
            "adaptatif": "adaptatif", "revision": "revision"}.get(cas, "entrainement")
    services.repondre(session_de(eleve, mode=mode), "m1", None if cas == "je_ne_sais_pas" else JUSTE, None, None)
    assert etat("m1") == (0.0, None, 0)
    # Témoin : une réponse comptée ensuite ne voit que la sienne.
    services.repondre(session_de(candidat, theta=-0.2), "m1", FAUX, None, None)
    assert etat("m1")[1:] == (pytest.approx(attendu(0.0, [(-0.2, 0.0)]), abs=1e-6), 1)


def test_seule_la_premiere_reponse_d_un_eleve_compte(candidat, creer_question, fake_ia):
    creer_question("m1")
    services.repondre(session_de(candidat, theta=0.3), "m1", FAUX, None, None)
    services.repondre(session_de(candidat, theta=0.9), "m1", JUSTE, None, None)   # seconde session
    assert etat("m1")[1:] == (pytest.approx(attendu(0.0, [(0.3, 0.0)]), abs=1e-6), 1)


def test_une_b_apprise_sur_un_ancien_a_priori_n_est_pas_servie(candidat, creer_utilisateur, creer_question,
                                                                fake_ia):
    creer_question("m1")
    services.repondre(session_de(candidat), "m1", JUSTE, None, None)
    q = Question.objects.get(cle="m1")
    assert (q.b_a_priori_en_ligne, difficultes.pour_selection("entrainement", ["m1"])[1]["difficultes"]) == (
        0.0, {"m1": q.b_en_ligne})
    Question.objects.filter(cle="m1").update(b=1.0)        # un validateur change la difficulté
    assert difficultes.pour_selection("entrainement", ["m1"])[1]["difficultes"] == {}
    services.repondre(session_de(creer_utilisateur("autre"), theta=-0.4), "m1", FAUX, None, None)
    q.refresh_from_db()                                    # le calcul suivant repart de la nouvelle b
    assert q.b_en_ligne == pytest.approx(attendu(1.0, [(0.3, 1.0), (-0.4, 0.0)]), abs=1e-6)
    assert difficultes.pour_selection("entrainement", ["m1"])[1]["difficultes"] == {"m1": q.b_en_ligne}


def test_les_questions_des_formes_a_b_ne_bougent_jamais(candidat, creer_question, fake_ia):
    creer_question("fa1", forme="A")
    services.repondre(session_de(candidat), "fa1", JUSTE, None, None)
    assert etat("fa1") == (0.0, None, 0)


# ------------------------------------------------------------------ interrupteur
def _session_entrainement(client, fake_ia, mode="entrainement"):
    r = client.post("/api/sessions/", {"matiere": "mathematiques", "mode": mode}, format="json")
    assert r.status_code == 201, r.content
    sid, cle = r.json()["id"], r.json()["question_courante"]["cle"]
    r = client.post(f"/api/sessions/{sid}/repondre/", {"cle": cle, "reponse": JUSTE}, format="json")
    assert r.status_code == 200, r.content
    return cle, fake_ia.charges("/selection")[-1]


@pytest.mark.parametrize("position, politique, champs, apprend", [
    ("non", "entrainement", set(), False),
    ("en_ligne", "entrainement", {"difficultes"}, True),
    ("melange", "entrainement_melange", {"difficultes", "nb_reponses"}, True),
])
def test_interrupteur_a_trois_positions(position, politique, champs, apprend, settings, api_candidat,
                                        creer_question, fake_ia):
    settings.DIFFICULTE_EN_LIGNE = position
    for cle in ("m1", "m2", "m3"):
        creer_question(cle)
    cle, selection = _session_entrainement(api_candidat, fake_ia)
    base = {"politique", "session_ref", "deja_posees", "reponses", "candidats", "nb_max"}
    assert selection["politique"] == politique
    assert set(selection) - base - {"a_priori"} == champs   # « non » : requête d'avant, octet pour octet
    b, b_en_ligne, n = etat(cle)
    assert (n == 1 and b_en_ligne is not None) is apprend and b == 0.0
    if apprend:
        assert selection["difficultes"] == {cle: b_en_ligne}
    if position == "melange":
        assert selection["nb_reponses"] == {cle: 1}


def test_les_mesures_gardent_le_moteur_d_avant(api_candidat, creer_question, fake_ia):
    for cle in ("m1", "m2"):
        creer_question(cle, nb_maj_en_ligne=3, b_en_ligne=1.2)
    _, selection = _session_entrainement(api_candidat, fake_ia, mode="adaptatif")
    assert selection["politique"] == "adaptatif" and "difficultes" not in selection
    assert etat("m1")[1:] == (1.2, 3)                         # et leurs réponses ne déplacent rien


# ------------------------------------------------------------------ calibration par lots et remise à zéro
def test_calibrer_absorbe_l_en_ligne_puis_l_en_ligne_repart_de_b_calibree(candidat, creer_utilisateur,
                                                                        creer_question, fake_ia, monkeypatch):
    creer_question("m1", difficulte_estimee=3)
    services.repondre(session_de(candidat), "m1", JUSTE, None, None)
    masquee = session_de(creer_utilisateur("en-epreuve"), mode="diagnostic")
    Reponse.objects.create(session=masquee, question=Question.objects.get(cle="m1"), ordre=1, correcte=False)
    vus = {}

    def calibration(cles, matrice, b_prior, c):
        vus.update(cles=cles, matrice=matrice)
        return {"cles": cles, "b": [1.5] * len(cles), "se": [0.5] * len(cles), "confiance": [0.4] * len(cles)}

    monkeypatch.setattr(ia, "calibration", calibration)
    call_command("calibrer")
    assert vus == {"cles": ["m1"], "matrice": [[1.0]]}         # la réponse encore masquée n'entre pas
    q = Question.objects.get(cle="m1")
    assert (q.b, q.b_en_ligne, q.nb_maj_en_ligne, q.nb_reponses_calibrees) == (1.5, None, 0, 1)
    assert q.en_ligne_depuis is not None

    # L'en ligne repart de la b calibrée avec la seule réponse suivante (pas de retour vers l'annotation).
    services.repondre(session_de(creer_utilisateur("suivant"), theta=-0.5), "m1", FAUX, None, None)
    b, b_en_ligne, n = etat("m1")
    assert b == 1.5 and n == 1 and b_en_ligne == pytest.approx(attendu(1.5, [(-0.5, 0.0)]), abs=1e-6)
    assert difficultes.pour_selection("entrainement", ["m1"]) == (
        "entrainement_melange", {"difficultes": {"m1": b_en_ligne}, "nb_reponses": {"m1": 2}})


def test_reinitialiser_difficultes(candidat, creer_question, fake_ia):
    creer_question("m1", difficulte_estimee=5, b=0.7, nb_reponses_calibrees=4)
    services.repondre(session_de(candidat), "m1", JUSTE, None, None)
    call_command("reinitialiser_difficultes")
    q = Question.objects.get(cle="m1")
    assert (q.b, q.b_en_ligne, q.nb_maj_en_ligne, q.nb_reponses_calibrees) == (0.7, None, 0, 4)
    call_command("reinitialiser_difficultes", "--annotation")
    q.refresh_from_db()
    assert (q.b, q.nb_reponses_calibrees) == (2.0, 0)
    assert fake_ia.charges("/banque/synchroniser")[-1]["items"][0]["b"] == 2.0
