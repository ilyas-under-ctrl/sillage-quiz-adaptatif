"""Sessions de quiz de bout en bout (API), avec le service IA simulé à sa frontière.

Ce qui est protégé : un candidat peut démarrer une session et répondre jusqu'au
bilan ; il ne voit jamais une question rejetée, dépendante, en double ou
réservée aux tests diagnostiques pendant l'entraînement ; les deux diagnostics
sont contrebalancés (A/B) ; la plateforme reste utilisable quand l'IA tombe.
"""

import pytest

from banque.models import Question
from quiz import services
from quiz.models import ProfilNiveau, Reponse, Session

ENTRAINEMENT = {"m1", "m2", "m3"}
FORME_A = ["fa1", "fa2"]
FORME_B = ["fb1", "fb2"]


@pytest.fixture
def quiz_maths(creer_question):
    creer_question("m1")
    creer_question("m2", statut=Question.Statut.VALIDE)
    creer_question("m3", chapitre_id="M02")
    for cle in FORME_A:
        creer_question(cle, forme="A", statut=Question.Statut.VALIDE)
    for cle in FORME_B:
        creer_question(cle, forme="B", statut=Question.Statut.VALIDE)
    creer_question("x-rejetee", statut=Question.Statut.REJETE)
    creer_question("x-brouillon", statut=Question.Statut.BROUILLON)
    creer_question("x-dependante", depend_de="m1")
    creer_question("x-doublon", doublon_de="m1")
    creer_question("x-forme-rejetee", forme="A", statut=Question.Statut.REJETE)
    creer_question("p1", matiere_id="physique", chapitre_id="P01")
    creer_question("c1", matiere_id="chimie", chapitre_id="C01", concours="ENSAM")


def demarrer(client, **donnees):
    return client.post("/api/sessions/", {"matiere": "mathematiques", **donnees}, format="json")


def repondre(client, session_id, cle, reponse=None, **extra):
    return client.post(f"/api/sessions/{session_id}/repondre/", {"cle": cle, "reponse": reponse, **extra},
                       format="json")


def bonne(cle):
    return str(Question.objects.get(cle=cle).bonne_reponse)


def candidats_envoyes(fake_ia):
    return fake_ia.charges("/selection")[-1]["candidats"]


# ------------------------------------------------------------------ démarrage et filtrage
def test_adaptatif_demarre_avec_une_question_d_entrainement_sans_la_reponse(api_candidat, quiz_maths, fake_ia):
    r = demarrer(api_candidat, mode="adaptatif")
    assert r.status_code == 201, r.content
    data = r.json()
    assert set(candidats_envoyes(fake_ia)) == ENTRAINEMENT
    assert data["question_courante"]["cle"] in ENTRAINEMENT
    # Longueur annoncée = min(30, questions disponibles).
    assert data["degrade"] is False and data["termine"] is False and data["nb_max"] == len(ENTRAINEMENT)
    for secret in ("bonne_reponse", "reponse", "reponse_numerique", "explication"):
        assert secret not in data["question_courante"]
    selection = fake_ia.charges("/selection")[0]
    assert selection["politique"] == "adaptatif"
    assert selection["session_ref"] == f"session-{data['id']}"
    assert Session.objects.get(pk=data["id"]).question_courante.cle == data["question_courante"]["cle"]


@pytest.mark.parametrize("mode", ["entrainement", "aleatoire", "staircase"])
def test_entrainement_exclut_formes_rejetees_dependantes_doublons_brouillons(api_candidat, api_validateur, quiz_maths,
                                                                           fake_ia, mode):
    client = api_candidat if mode == "entrainement" else api_validateur   # baselines : équipe seulement
    assert demarrer(client, mode=mode).status_code == 201
    assert set(candidats_envoyes(fake_ia)) == ENTRAINEMENT


def test_en_production_seules_les_questions_validees_sont_proposees(api_candidat, quiz_maths, fake_ia, monkeypatch):
    monkeypatch.setattr(services, "INCLURE_A_VALIDER", False)
    assert demarrer(api_candidat, mode="entrainement").status_code == 201
    assert candidats_envoyes(fake_ia) == ["m2"]


def test_physique_chimie_regroupe_les_deux_matieres_et_filtre_le_concours(api_candidat, quiz_maths, fake_ia):
    assert demarrer(api_candidat, mode="entrainement", matiere="physique-chimie").status_code == 201
    assert set(candidats_envoyes(fake_ia)) == {"p1", "c1"}
    assert demarrer(api_candidat, mode="entrainement", matiere="physique-chimie", concours="ENSAM").status_code == 201
    assert candidats_envoyes(fake_ia) == ["c1"]


def test_revision_de_chapitre(api_candidat, quiz_maths, fake_ia):
    r = demarrer(api_candidat, mode="chapitre", chapitre="M02")
    assert r.status_code == 201
    assert candidats_envoyes(fake_ia) == ["m3"]
    assert fake_ia.charges("/selection")[-1]["politique"] == "chapitre"


def test_revision_sans_chapitre_refusee_sans_creer_de_session(api_candidat, quiz_maths, fake_ia):
    r = demarrer(api_candidat, mode="chapitre")
    assert r.status_code == 400
    assert Session.objects.count() == 0


def test_aucune_question_disponible_404_et_pas_de_session_fantome(api_candidat, banque, fake_ia):
    r = demarrer(api_candidat, mode="adaptatif")
    assert r.status_code == 404
    assert Session.objects.count() == 0
    assert fake_ia.appels == []


def test_demarrer_exige_une_connexion(api, quiz_maths, fake_ia):
    assert demarrer(api, mode="adaptatif").status_code == 401
    assert Session.objects.count() == 0


# ------------------------------------------------------------------ déroulement complet
def test_session_adaptative_complete_jusqu_au_bilan(api_candidat, candidat, creer_question, fake_ia):
    for cle in ("q1", "q2", "q3"):
        creer_question(cle)
    r = demarrer(api_candidat, mode="adaptatif")
    sid = r.json()["id"]
    reponses = [bonne, lambda cle: "0", lambda cle: None]   # juste, faux, « je ne sais pas »
    points = []
    courante = r.json()["question_courante"]["cle"]
    for saisie in reponses:
        r = repondre(api_candidat, sid, courante, saisie(courante), temps_ms=1200)
        assert r.status_code == 200, r.content
        corps = r.json()
        points.append(corps["points"])
        assert corps["question"]["cle"] == courante
        assert "bonne_reponse" in corps["question"]          # la correction est montrée après la réponse
        assert corps["degrade"] is False
        courante = (corps["session"]["question_courante"] or {}).get("cle")
    assert points == [2, -1, 0]
    assert corps["session"]["termine"] is True and courante is None

    session = Session.objects.get(pk=sid)                       # relecture en base
    assert session.termine and session.fin is not None and session.question_courante is None
    assert session.score == pytest.approx(33.3)
    assert session.score_bareme == 1
    assert list(session.reponses.order_by("ordre").values_list("ordre", "correcte")) == [
        (1, True), (2, False), (3, None)]
    assert fake_ia.charges("/estimation")[-1]["reponses"] == [1.0, 0.0, None]
    niveaux = ProfilNiveau.objects.filter(utilisateur=candidat, session=session)
    assert niveaux.filter(chapitre__isnull=True).count() == 1
    assert niveaux.get(chapitre_id="M01").theta == pytest.approx(0.4)
    assert Question.objects.get(cle="q1").nb_reponses == 1

    r = repondre(api_candidat, sid, "q1", "1")
    assert r.status_code == 409                                 # session terminée


def test_mode_degrade_l_ia_hors_ligne_sert_quand_meme_des_questions(api_candidat, creer_question, ia_hors_ligne):
    for cle in ("q1", "q2"):
        creer_question(cle)
    r = demarrer(api_candidat, mode="adaptatif")
    assert r.status_code == 201, r.content
    assert r.json()["degrade"] is True
    sid, courante = r.json()["id"], r.json()["question_courante"]["cle"]
    assert courante in {"q1", "q2"}
    vues = [courante]
    while courante:
        r = repondre(api_candidat, sid, courante, bonne(courante))
        assert r.status_code == 200, r.content
        assert r.json()["degrade"] is True and r.json()["correcte"] is True
        assert isinstance(r.json()["theta"], float)
        courante = (r.json()["session"]["question_courante"] or {}).get("cle")
        if courante:
            vues.append(courante)
    assert sorted(vues) == ["q1", "q2"]
    session = Session.objects.get()
    assert session.termine and session.score == 100.0 and session.score_bareme == 4
    assert ia_hors_ligne, "le service a bien été tenté avant le repli"


def test_reponse_symbolique_auto_evaluation_en_deux_temps(api_candidat, creer_question, fake_ia):
    creer_question("s1", type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None,
                   reponse="]0,+\\infty[")
    creer_question("s2")
    sid = demarrer(api_candidat, mode="entrainement").json()["id"]
    r = repondre(api_candidat, sid, "s1", "x>0")
    assert r.status_code == 200
    assert r.json()["auto_evaluation_requise"] is True and r.json()["correcte"] is None
    assert r.json()["question"]["reponse"] == "]0,+\\infty["
    assert Session.objects.get(pk=sid).question_courante.cle == "s1"   # on ne passe pas encore à la suite
    assert fake_ia.charges("/estimation") == []

    r = repondre(api_candidat, sid, "s1", "x>0", auto_evaluation=True)
    assert r.status_code == 200
    assert r.json()["correcte"] is True and r.json()["points"] == 2
    assert Reponse.objects.get(session_id=sid, question__cle="s1").auto_evaluee is True
    assert Session.objects.get(pk=sid).question_courante.cle == "s2"


def test_ordre_des_reponses_reste_1_a_n_apres_une_auto_evaluation(api_candidat, creer_question, fake_ia):
    creer_question("s1", type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None, reponse="A")
    creer_question("s2")
    sid = demarrer(api_candidat, mode="entrainement").json()["id"]
    repondre(api_candidat, sid, "s1", "B")
    repondre(api_candidat, sid, "s1", "B", auto_evaluation=False)
    repondre(api_candidat, sid, "s2", "1")
    ordres = dict(Reponse.objects.filter(session_id=sid).values_list("question__cle", "ordre"))
    assert ordres == {"s1": 1, "s2": 2}


def test_saisie_invalide_400_sans_enregistrer_de_reponse(api_candidat, creer_question, fake_ia):
    creer_question("n1", type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None,
                   reponse="0.5", reponse_numerique=0.5)
    sid = demarrer(api_candidat, mode="entrainement").json()["id"]
    r = repondre(api_candidat, sid, "n1", "__import__('os')")
    assert r.status_code == 400
    assert Reponse.objects.count() == 0
    assert Session.objects.get(pk=sid).question_courante.cle == "n1"
    r = repondre(api_candidat, sid, "n1", "\\frac{1}{2}")                # contrôle : saisie valide
    assert r.status_code == 200 and r.json()["correcte"] is True




def test_puissance_complexe_renvoie_400_et_pas_500(api_candidat, creer_question, fake_ia):
    creer_question("n1", type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None,
                   reponse="-2", reponse_numerique=-2.0)
    sid = demarrer(api_candidat, mode="entrainement").json()["id"]
    assert repondre(api_candidat, sid, "n1", "(-8)^(1/3)").status_code == 400


def test_repondre_a_une_autre_question_que_la_courante_409(api_candidat, quiz_maths, fake_ia):
    r = demarrer(api_candidat, mode="entrainement")
    autre = next(iter(ENTRAINEMENT - {r.json()["question_courante"]["cle"]}))
    assert repondre(api_candidat, r.json()["id"], autre, "1").status_code == 409
    assert Reponse.objects.count() == 0


def test_la_session_d_un_autre_candidat_est_invisible(api_candidat, client_de, creer_utilisateur, quiz_maths, fake_ia):
    r = demarrer(api_candidat, mode="entrainement")
    sid, cle = r.json()["id"], r.json()["question_courante"]["cle"]
    intrus = client_de(creer_utilisateur("intrus"))
    assert repondre(intrus, sid, cle, bonne(cle)).status_code == 404
    assert intrus.get(f"/api/sessions/{sid}/").status_code == 404
    assert intrus.post(f"/api/sessions/{sid}/abandonner/").status_code == 404
    assert intrus.post(f"/api/sessions/{sid}/retour/", {"niveau": "adapte"}).status_code == 404
    assert intrus.get("/api/sessions/").json() == []
    assert Reponse.objects.count() == 0
    s = Session.objects.get(pk=sid)
    assert not s.termine and s.retour_adaptation == ""
    # contrôle : le propriétaire, lui, peut répondre
    assert repondre(api_candidat, sid, cle, bonne(cle)).status_code == 200


def test_similaires_proposes_apres_la_reponse_sans_correction(api_candidat, quiz_maths, fake_ia):
    fake_ia.similaires = [{"cle": "m3", "score": 0.91}, {"cle": "absente-de-la-base", "score": 0.8}]
    r = demarrer(api_candidat, mode="entrainement")
    cle = r.json()["question_courante"]["cle"]
    corps = repondre(api_candidat, r.json()["id"], cle, bonne(cle)).json()
    assert [s["cle"] for s in corps["similaires"]] == ["m3"]
    assert corps["similaires"][0]["score"] == 0.91
    assert "bonne_reponse" not in corps["similaires"][0]


def test_abandonner_termine_la_session_une_seule_fois(api_candidat, quiz_maths, fake_ia):
    r = demarrer(api_candidat, mode="entrainement")
    sid, cle = r.json()["id"], r.json()["question_courante"]["cle"]
    repondre(api_candidat, sid, cle, bonne(cle))
    r = api_candidat.post(f"/api/sessions/{sid}/abandonner/")
    assert r.status_code == 200 and r.json()["termine"] is True
    s = Session.objects.get(pk=sid)
    assert s.termine and s.score == 100.0 and s.score_bareme == 2
    assert api_candidat.post(f"/api/sessions/{sid}/abandonner/").status_code == 404


def test_retour_sur_l_adaptation(api_candidat, quiz_maths, fake_ia):
    sid = demarrer(api_candidat, mode="adaptatif").json()["id"]
    assert api_candidat.post(f"/api/sessions/{sid}/retour/", {"niveau": "n_importe"}).status_code == 400
    assert api_candidat.post(f"/api/sessions/{sid}/retour/", {"niveau": "trop_facile"}).status_code == 200
    assert Session.objects.get(pk=sid).retour_adaptation == "trop_facile"


# ------------------------------------------------------------------ diagnostics A / B
def terminer_diagnostic(client, fake_ia):
    r = demarrer(client, mode="diagnostic")
    assert r.status_code == 201, r.content
    forme, sid = r.json()["forme"], r.json()["id"]
    assert fake_ia.charges("/selection")[-1]["politique"] == "diagnostic"
    envoyes = candidats_envoyes(fake_ia)
    courante = r.json()["question_courante"]["cle"]
    while courante:
        corps = repondre(client, sid, courante, bonne(courante)).json()
        courante = (corps["session"]["question_courante"] or {}).get("cle")
    return forme, envoyes


def test_diagnostic_premiere_forme_puis_l_autre_puis_409(api_candidat, candidat, quiz_maths, fake_ia):
    premiere = "A" if candidat.pk % 2 == 0 else "B"
    autre = {"A": "B", "B": "A"}[premiere]
    forme, envoyes = terminer_diagnostic(api_candidat, fake_ia)
    assert forme == premiere
    assert envoyes == {"A": FORME_A, "B": FORME_B}[premiere]     # forme fixe, ordre stable, sans rejetée
    forme, envoyes = terminer_diagnostic(api_candidat, fake_ia)
    assert forme == autre
    assert envoyes == {"A": FORME_A, "B": FORME_B}[autre]

    avant = Session.objects.count()
    r = demarrer(api_candidat, mode="diagnostic")
    assert r.status_code == 409
    assert Session.objects.count() == avant


def test_diagnostic_contrebalance_entre_candidats(client_de, creer_utilisateur, quiz_maths, fake_ia):
    formes = set()
    for i in range(2):                       # deux identifiants consécutifs : un pair, un impair
        u = creer_utilisateur(f"cand{i}")
        formes.add(demarrer(client_de(u), mode="diagnostic").json()["forme"])
    assert formes == {"A", "B"}


def test_diagnostic_inacheve_ne_compte_pas(api_candidat, quiz_maths, fake_ia):
    premiere = demarrer(api_candidat, mode="diagnostic").json()["forme"]
    assert demarrer(api_candidat, mode="diagnostic").json()["forme"] == premiere


# ------------------------------------------------------------------ épreuve sans canal caché
def _xp_et_cartes(client, candidat):
    from progression.models import CarteRevision

    return client.get("/api/apprenant/").json()["xp_total"], CarteRevision.objects.filter(utilisateur=candidat).count()


def test_diagnostic_ni_xp_ni_carte_avant_la_fin(api_candidat, candidat, quiz_maths, fake_ia):
    """Pendant un diagnostic, les XP du profil (affichés dans l'en-tête) et les cartes de révision
    ne bougent pas : ils trahiraient la justesse de chaque réponse. Tout est compté au bilan."""
    r = demarrer(api_candidat, mode="diagnostic")
    sid, courante = r.json()["id"], r.json()["question_courante"]["cle"]
    saisies, i = [], 0
    while courante:
        juste = i % 2 == 0
        saisies.append(juste)
        corps = repondre(api_candidat, sid, courante, bonne(courante) if juste else "0").json()
        courante = (corps["session"]["question_courante"] or {}).get("cle")
        if courante:  # épreuve encore en cours
            assert _xp_et_cartes(api_candidat, candidat) == (0, 0)
            assert corps["gamification"] is None and corps["correcte"] is None
        i += 1
    # Copie rendue : les réponses justes rapportent leurs XP, dans la réponse finale et le profil.
    xp, _ = _xp_et_cartes(api_candidat, candidat)
    assert xp > 0 and corps["gamification"]["xp_total"] == xp
    assert Reponse.objects.filter(session_id=sid, xp__isnull=True).count() == 0


def test_diagnostic_abandonne_ne_rapporte_rien(api_candidat, candidat, quiz_maths, fake_ia):
    """Un diagnostic interrompu ne compte pas et sa correction reste cachée : aucun XP ne la trahit."""
    r = demarrer(api_candidat, mode="diagnostic")
    sid, cle = r.json()["id"], r.json()["question_courante"]["cle"]
    assert repondre(api_candidat, sid, cle, bonne(cle)).status_code == 200
    assert api_candidat.post(f"/api/sessions/{sid}/abandonner/").status_code == 200
    assert _xp_et_cartes(api_candidat, candidat) == (0, 0)
