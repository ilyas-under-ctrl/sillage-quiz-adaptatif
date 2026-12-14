"""Validation humaine (HITL) : accès réservé, registre d'erreurs, décisions.

Ce qui est protégé : un candidat ne peut ni lire la file (réponses comprises) ni
modifier la banque ; chaque correction d'un validateur laisse une ligne par
champ réellement modifié dans le registre ; une décision change le statut et
clôt les signalements.
"""

import pytest

from banque.models import Question, Signalement
from validation.models import CorrectionValidation

ROUTES_VALIDATEUR = [
    ("get", "/api/validation/file/", None),
    ("get", "/api/validation/questions/q1/", None),
    ("patch", "/api/validation/questions/q1/", {"enonce": "Piraté", "bonne_reponse": 3}),
    ("post", "/api/validation/questions/q1/decision/", {"decision": "rejete"}),
    ("get", "/api/validation/registre/", None),
    ("get", "/api/validation/signalements/", None),
    ("get", "/api/validation/decisions-ia/", None),
    ("get", "/api/validation/statistiques/", None),
    ("post", "/api/validation/synchroniser-ia/", None),
]


@pytest.fixture
def q1(creer_question):
    return creer_question("q1", confiance_extraction=0.9, confiance_classement=0.7)


def appeler(client, methode, url, donnees):
    return getattr(client, methode)(url, donnees, format="json") if donnees is not None else \
        getattr(client, methode)(url)


def instantane():
    return (list(Question.objects.order_by("cle").values("cle", "statut", "enonce", "bonne_reponse", "b")),
            CorrectionValidation.objects.count(), list(Signalement.objects.values_list("traite", flat=True)))


@pytest.mark.parametrize("methode, url, donnees", ROUTES_VALIDATEUR)
def test_candidat_refuse_403_sans_rien_modifier(api_candidat, candidat, q1, fake_ia, methode, url, donnees):
    Signalement.objects.create(question=q1, utilisateur=candidat, message="faux")
    avant = instantane()
    r = appeler(api_candidat, methode, url, donnees)
    assert r.status_code == 403
    assert "bonne_reponse" not in r.content.decode()
    assert instantane() == avant
    assert fake_ia.appels == []                       # pas de synchronisation déclenchée


@pytest.mark.parametrize("methode, url, donnees", ROUTES_VALIDATEUR)
def test_anonyme_refuse_401(api, q1, methode, url, donnees):
    avant = instantane()
    assert appeler(api, methode, url, donnees).status_code == 401
    assert instantane() == avant


@pytest.mark.parametrize("methode, url, donnees", [r for r in ROUTES_VALIDATEUR if r[0] == "get"])
def test_validateur_accede_aux_lectures(api_validateur, q1, fake_ia, methode, url, donnees):
    assert appeler(api_validateur, methode, url, donnees).status_code == 200


def test_admin_et_staff_sont_validateurs(client_de, creer_utilisateur, q1):
    assert client_de(creer_utilisateur("adm", role="admin")).get("/api/validation/file/").status_code == 200
    staff = creer_utilisateur("staff", is_staff=True)
    assert client_de(staff).get("/api/validation/file/").status_code == 200


# ------------------------------------------------------------------ file
def test_file_les_signalees_puis_les_plus_douteuses_d_abord(api_validateur, candidat, creer_question):
    creer_question("sure", confiance_extraction=0.95)
    creer_question("douteuse", confiance_extraction=0.3)
    creer_question("desaccord", confiance_extraction=0.95, reponse_corrige="B")
    signalee = creer_question("signalee", confiance_extraction=0.99)
    creer_question("deja-validee", statut=Question.Statut.VALIDE)
    Signalement.objects.create(question=signalee, utilisateur=candidat, message="erreur")
    r = api_validateur.get("/api/validation/file/")
    assert r.json()["total"] == 4
    assert [q["cle"] for q in r.json()["questions"]] == ["signalee", "desaccord", "douteuse", "sure"]
    assert r.json()["questions"][0]["bonne_reponse"] == 1           # le validateur voit la réponse
    assert [q["cle"] for q in api_validateur.get("/api/validation/file/?filtre=signalees").json()["questions"]] == [
        "signalee"]
    assert api_validateur.get("/api/validation/file/?statut=tous").json()["total"] == 5
    assert api_validateur.get("/api/validation/file/?limite=2").json()["total"] == 4
    assert len(api_validateur.get("/api/validation/file/?limite=2").json()["questions"]) == 2


def test_file_limite_invalide_400(api_validateur, q1):
    assert api_validateur.get("/api/validation/file/?limite=abc").status_code == 400


# ------------------------------------------------------------------ corrections (PATCH)
def test_patch_une_ligne_de_registre_par_champ_modifie(api_validateur, validateur, q1):
    r = api_validateur.patch("/api/validation/questions/q1/", {
        "enonce": "Énoncé corrigé",
        "options": ["0", "1", "2", "4"],
        "bonne_reponse": 1,                 # envoyé mais identique : pas de ligne
        "chapitre": "M02",
        "commentaire": "coquille",
    }, format="json")
    assert r.status_code == 200, r.content
    q = Question.objects.get(cle="q1")
    assert (q.enonce, q.options, q.chapitre_id) == ("Énoncé corrigé", ["0", "1", "2", "4"], "M02")
    lignes = {c.champ: c for c in CorrectionValidation.objects.all()}
    assert set(lignes) == {"enonce", "options", "chapitre"}
    e = lignes["enonce"]
    assert (e.decision, e.validateur, e.valeur_proposee, e.valeur_corrigee) == (
        "corrige", validateur, "Énoncé q1", "Énoncé corrigé")
    assert (e.source_decision, e.confiance, e.commentaire) == ("extraction", 0.9, "coquille")
    assert (lignes["chapitre"].source_decision, lignes["chapitre"].confiance) == ("classement", 0.7)
    assert (lignes["chapitre"].valeur_proposee, lignes["chapitre"].valeur_corrigee) == ("M01", "M02")
    assert lignes["options"].valeur_proposee == ["0", "1", "2", "3"]


def test_patch_sans_changement_n_ecrit_rien_au_registre(api_validateur, q1):
    r = api_validateur.patch("/api/validation/questions/q1/", {"enonce": "Énoncé q1"}, format="json")
    assert r.status_code == 200
    assert CorrectionValidation.objects.count() == 0


def test_patch_difficulte_recale_b(api_validateur, q1):
    r = api_validateur.patch("/api/validation/questions/q1/", {"difficulte_estimee": 5}, format="json")
    assert r.status_code == 200
    q = Question.objects.get(cle="q1")
    assert (q.difficulte_estimee, q.b) == (5, 2.0)
    assert CorrectionValidation.objects.get().source_decision == "calibration"


@pytest.mark.parametrize("difficulte", [0, 7])
def test_patch_difficulte_hors_echelle_400_sans_modification(api_validateur, q1, difficulte):
    r = api_validateur.patch("/api/validation/questions/q1/", {"difficulte_estimee": difficulte}, format="json")
    assert r.status_code == 400
    assert Question.objects.get(cle="q1").difficulte_estimee == 3
    assert CorrectionValidation.objects.count() == 0


@pytest.mark.parametrize("donnees", [
    {"chapitre": "P01"},                            # chapitre d'une autre matière
    {"options": ["seule"]},                         # un QCM a de 2 à 6 options
    {"bonne_reponse": 4},                           # indice hors des options
])
def test_patch_incoherent_400_sans_modification(api_validateur, q1, donnees):
    avant = instantane()
    assert api_validateur.patch("/api/validation/questions/q1/", donnees, format="json").status_code == 400
    assert instantane() == avant


def test_patch_ne_touche_pas_aux_champs_non_corrigeables(api_validateur, q1):
    r = api_validateur.patch("/api/validation/questions/q1/",
                             {"statut": "valide", "b": 3.0, "cle": "autre", "nb_reponses": 99}, format="json")
    assert r.status_code == 200
    q = Question.objects.get(pk=q1.pk)
    assert (q.cle, q.statut, q.b, q.nb_reponses) == ("q1", "a_valider", 0.0, 0)
    assert CorrectionValidation.objects.count() == 0


# ------------------------------------------------------------------ décisions
@pytest.mark.parametrize("decision, statut", [("confirme", "valide"), ("rejete", "rejete")])
def test_decision_change_le_statut_et_clot_les_signalements(api_validateur, validateur, candidat, q1,
                                                           decision, statut):
    Signalement.objects.create(question=q1, utilisateur=candidat, message="erreur")
    r = api_validateur.post("/api/validation/questions/q1/decision/", {"decision": decision, "commentaire": "ok"},
                            format="json")
    assert r.status_code == 200
    assert Question.objects.get(cle="q1").statut == statut
    c = CorrectionValidation.objects.get()
    assert (c.decision, c.validateur, c.valeur_corrigee, c.commentaire) == (decision, validateur,
                                                                             {"statut": statut}, "ok")
    assert list(Signalement.objects.values_list("traite", flat=True)) == [True]


def test_decision_inconnue_400(api_validateur, q1):
    avant = instantane()
    r = api_validateur.post("/api/validation/questions/q1/decision/", {"decision": "peut-etre"}, format="json")
    assert r.status_code == 400
    assert instantane() == avant
    assert api_validateur.post("/api/validation/questions/absente/decision/",
                               {"decision": "confirme"}).status_code == 404


def test_registre_liste_les_corrections(api_validateur, q1):
    api_validateur.patch("/api/validation/questions/q1/", {"enonce": "Nouveau"}, format="json")
    api_validateur.post("/api/validation/questions/q1/decision/", {"decision": "confirme"}, format="json")
    r = api_validateur.get("/api/validation/registre/")
    assert [(c["question"], c["decision"], c["champ"]) for c in r.json()] == [
        ("q1", "confirme", ""), ("q1", "corrige", "enonce")]


# ------------------------------------------------------------------ statistiques et service IA
def test_statistiques_forme_de_la_reponse(api_validateur, q1, creer_question, fake_ia):
    creer_question("q2", statut=Question.Statut.VALIDE, reponse_corrige="C")
    api_validateur.patch("/api/validation/questions/q1/", {"enonce": "Nouveau"}, format="json")
    data = api_validateur.get("/api/validation/statistiques/").json()
    assert data["questions"] == 2
    assert data["par_statut"] == {"a_valider": 1, "valide": 1}
    assert data["desaccords_corrige"] == 1
    assert (data["questions_relues"], data["questions_corrigees"], data["taux_correction_humaine"]) == (1, 1, 1.0)
    assert data["corrections_par_champ"] == {"enonce": 1}
    assert data["gain_moyen_diagnostic"] is None and data["service_ia"] == {"statut": "ok", "items": 0}


def test_statistiques_repondent_meme_si_l_ia_est_hors_ligne(api_validateur, q1, ia_hors_ligne):
    r = api_validateur.get("/api/validation/statistiques/")
    assert r.status_code == 200 and r.json()["service_ia"]["statut"] == "indisponible"


def test_synchroniser_ia_envoie_la_banque_sans_les_rejetees(api_validateur, q1, creer_question, fake_ia):
    creer_question("q-rejetee", statut=Question.Statut.REJETE)
    r = api_validateur.post("/api/validation/synchroniser-ia/")
    assert r.status_code == 200 and r.json() == {"items": 1}
    assert fake_ia.charges("/banque/synchroniser")[0]["items"] == [
        {"cle": "q1", "matiere": "mathematiques", "chapitre": "M01", "a": 1.0, "b": 0.0, "c": 0.25}]


def test_synchroniser_ia_hors_ligne_503(api_validateur, q1, ia_hors_ligne):
    assert api_validateur.post("/api/validation/synchroniser-ia/").status_code == 503
