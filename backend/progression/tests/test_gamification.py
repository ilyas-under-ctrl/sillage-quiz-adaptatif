"""XP, série, objectif, révisions et badges gagnés en répondant (API, IA simulée à sa frontière).

Ce qui est protégé : les montants d'XP et de bonus du contrat ; aucune XP en
double (auto-évaluation en deux temps, session terminée) ; l'objectif « vient
d'être atteint » une seule fois par jour ; la série avec la règle d'hier et les
gels ; les boîtes de Leitner ; chaque badge.
"""

from datetime import timedelta

import pytest

from banque.models import Question
from progression import services
from progression.models import ActiviteJour, CarteRevision, ObtentionBadge, ProfilApprenant
from quiz import services as quiz_services
from quiz.models import Reponse, Session

from .conftest import AUJOURDHUI, demarrer, jouer, repondre


@pytest.fixture
def lecon_m01(creer_question):
    """Cinq questions de M01 (dont une difficile), une de M02."""
    for i in range(1, 6):
        creer_question(f"l{i}", difficulte_estimee=4 if i == 1 else 3)
    creer_question("autre", chapitre_id="M02")


def badges_de(utilisateur):
    return set(ObtentionBadge.objects.filter(utilisateur=utilisateur).values_list("code", flat=True))


def profil(utilisateur):
    return ProfilApprenant.objects.get(utilisateur=utilisateur)


# ------------------------------------------------------------------ leçon de bout en bout
def test_lecon_restreinte_au_chapitre_politique_entrainement_8_questions(api_candidat, lecon_m01, fake_ia):
    r = demarrer(api_candidat, mode="lecon", matiere="mathematiques", chapitre="M01")
    assert r.status_code == 201, r.content
    data = r.json()
    selection = fake_ia.charges("/selection")[-1]
    # Politique d'entraînement, servie en « mélange » par l'interrupteur par défaut (quiz/difficultes.py).
    assert selection["politique"] == "entrainement_melange"
    assert set(selection["candidats"]) == {"l1", "l2", "l3", "l4", "l5"}
    assert data["nb_max"] == 5 and data["chapitre"] == "M01"  # 8 au plus, ramené aux 5 questions du chapitre
    assert data["sujet"] == "" and data["duree_minutes"] is None and data["xp"] == 0


def test_lecon_sans_chapitre_ou_chapitre_d_une_autre_matiere_refusee(api_candidat, lecon_m01, fake_ia):
    assert demarrer(api_candidat, mode="lecon", matiere="mathematiques").status_code == 400
    assert demarrer(api_candidat, mode="lecon", matiere="mathematiques", chapitre="P01").status_code == 400
    assert Session.objects.count() == 0


def test_xp_par_reponse_et_bonus_de_fin_sans_faute(api_candidat, candidat, lecon_m01, fake_ia):
    r = demarrer(api_candidat, mode="lecon", matiere="mathematiques", chapitre="M01")
    sid = r.json()["id"]
    gains = []
    courante = "l1"
    for _ in range(5):
        corps = repondre(api_candidat, sid, courante, str(Question.objects.get(cle=courante).bonne_reponse)).json()
        gains.append(corps["gamification"])
        courante = (corps["session"]["question_courante"] or {}).get("cle")
    assert courante is None and corps["session"]["termine"] is True
    # l1 difficile : 15 ; les autres : 10 ; la dernière inclut le bonus 20 + 10 (100 %)
    assert [g["xp_gagne"] for g in gains] == [15, 10, 10, 10, 10 + 30]
    assert [g["bonus_fin"] for g in gains] == [0, 0, 0, 0, 30]
    assert gains[-1]["xp_session"] == 85 == gains[-1]["xp_total"] == gains[-1]["aujourdhui_xp"]
    assert Session.objects.get(pk=sid).xp == 85
    assert profil(candidat).xp_total == 85
    assert list(Reponse.objects.filter(session_id=sid).order_by("ordre").values_list("xp", flat=True)) == \
        [15, 10, 10, 10, 10]
    activite = ActiviteJour.objects.get(utilisateur=candidat, date=AUJOURDHUI)
    assert (activite.questions, activite.justes, activite.xp) == (5, 5, 85)
    assert {"premier_pas", "premiere_lecon", "sans_faute"} <= badges_de(candidat)
    noms = [b["code"] for g in gains for b in g["nouveaux_badges"]]
    assert noms.count("premier_pas") == 1
    assert {"premiere_lecon", "sans_faute"} <= {b["code"] for b in gains[-1]["nouveaux_badges"]}
    assert set(gains[0]) == {"xp_gagne", "xp_session", "xp_total", "niveau", "niveau_monte", "serie",
                             "aujourdhui_xp", "objectif", "objectif_atteint", "objectif_vient_d_etre_atteint",
                             "nouveaux_badges", "bonus_fin"}


def test_mauvaise_reponse_0_xp_et_bonus_de_fin_sans_les_10(api_candidat, candidat, lecon_m01, fake_ia):
    sid = demarrer(api_candidat, mode="lecon", matiere="mathematiques", chapitre="M01").json()["id"]
    corps, fin = jouer(api_candidat, sid, "l1", ["faux", None, "juste", "juste", "juste"])
    assert fin is None
    assert corps["gamification"]["bonus_fin"] == 20
    assert Session.objects.get(pk=sid).xp == 10 + 10 + 10 + 20
    assert "sans_faute" not in badges_de(candidat)


def test_lecon_abandonnee_pas_de_bonus_ni_lecon_terminee(api_candidat, candidat, lecon_m01, fake_ia):
    sid = demarrer(api_candidat, mode="lecon", matiere="mathematiques", chapitre="M01").json()["id"]
    jouer(api_candidat, sid, "l1", ["juste"])
    r = api_candidat.post(f"/api/sessions/{sid}/abandonner/")
    assert r.status_code == 200
    assert r.json()["gamification"]["bonus_fin"] == 0
    assert Session.objects.get(pk=sid).xp == 15 and Session.objects.get(pk=sid).abandonnee is True
    assert "premiere_lecon" not in badges_de(candidat)
    unite = api_candidat.get("/api/parcours/mathematiques/M01/").json()
    assert unite["lecons_terminees"] == 0


def test_test_de_chapitre_recoit_aussi_le_bonus(api_candidat, lecon_m01, fake_ia):
    sid = demarrer(api_candidat, mode="chapitre", matiere="mathematiques", chapitre="M02").json()["id"]
    corps, _ = jouer(api_candidat, sid, "autre", ["juste"])
    assert corps["gamification"]["bonus_fin"] == 30


def test_entrainement_libre_pas_de_bonus_de_fin(api_candidat, creer_question, fake_ia):
    creer_question("e1")
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    corps, _ = jouer(api_candidat, sid, "e1", ["juste"])
    assert corps["session"]["termine"] and corps["gamification"]["bonus_fin"] == 0
    assert corps["gamification"]["xp_gagne"] == 10


# ------------------------------------------------------------------ idempotence
def test_auto_evaluation_en_deux_temps_compte_une_seule_fois(api_candidat, candidat, creer_question, fake_ia):
    creer_question("s1", type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None, reponse="]0,+\\infty[")
    creer_question("s2")
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    r = repondre(api_candidat, sid, "s1", "x>0")
    assert r.json()["auto_evaluation_requise"] is True and "gamification" not in r.json()
    assert not ActiviteJour.objects.filter(utilisateur=candidat).exists()
    assert ProfilApprenant.objects.filter(utilisateur=candidat, xp_total__gt=0).count() == 0

    r = repondre(api_candidat, sid, "s1", "x>0", auto_evaluation=True)
    assert r.json()["gamification"]["xp_gagne"] == 10
    # Rejouer la même notation : la question n'est plus en cours (409), rien n'est recompté.
    assert repondre(api_candidat, sid, "s1", "x>0", auto_evaluation=True).status_code == 409
    reponse = Reponse.objects.get(session_id=sid, question__cle="s1")
    assert services.apres_reponse(Session.objects.get(pk=sid), reponse) is None     # déjà comptée
    assert profil(candidat).xp_total == 10
    assert ActiviteJour.objects.get(utilisateur=candidat).questions == 1


def test_aucune_xp_pour_une_reponse_dans_une_session_terminee(api_candidat, candidat, creer_question, fake_ia):
    creer_question("t1")
    creer_question("t2")
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    session = Session.objects.get(pk=sid)
    quiz_services.terminer(session, abandon=True)
    assert repondre(api_candidat, sid, "t1", "1").status_code == 409
    reponse, _ = quiz_services.repondre(session, "t1", "1", None, None)          # appel direct du service
    assert reponse.gain is None and reponse.xp is None
    assert not ActiviteJour.objects.filter(utilisateur=candidat, questions__gt=0).exists()
    assert not ProfilApprenant.objects.filter(utilisateur=candidat, xp_total__gt=0).exists()


# ------------------------------------------------------------------ objectif et niveau
def test_objectif_vient_d_etre_atteint_une_seule_fois(api_candidat, candidat, creer_question, fake_ia):
    for i in range(4):
        creer_question(f"o{i}")
    api_candidat.patch("/api/apprenant/", {"objectif_xp_jour": 20}, format="json")
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques", nb_max=5).json()["id"]
    courante, drapeaux, atteints = "o0", [], []
    for _ in range(4):
        corps = repondre(api_candidat, sid, courante, "1").json()
        drapeaux.append(corps["gamification"]["objectif_vient_d_etre_atteint"])
        atteints.append(corps["gamification"]["objectif_atteint"])
        courante = (corps["session"]["question_courante"] or {}).get("cle")
    assert drapeaux == [False, True, False, False]
    assert atteints == [False, True, True, True]
    assert ActiviteJour.objects.get(utilisateur=candidat).objectif_atteint is True


def test_niveau_monte(api_candidat, candidat, creer_question, fake_ia):
    creer_question("n1")
    services.profil_de(candidat)
    ProfilApprenant.objects.filter(utilisateur=candidat).update(xp_total=45)
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    g = repondre(api_candidat, sid, "n1", "1").json()["gamification"]
    assert g["xp_total"] == 55 and g["niveau"] == 2 and g["niveau_monte"] is True


# ------------------------------------------------------------------ série
def test_serie_continue_depuis_hier(api_candidat, candidat, creer_question, activite, fake_ia):
    creer_question("r1")
    activite(candidat, 1, 2)
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    assert repondre(api_candidat, sid, "r1", None).json()["gamification"]["serie"] == 3   # « je ne sais pas » compte


def test_gel_comble_hier_et_est_consomme(api_candidat, candidat, creer_question, activite, fake_ia):
    creer_question("r1")
    activite(candidat, 2, 3)                      # hier manqué
    services.profil_de(candidat)                  # 1 gel au départ
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    assert repondre(api_candidat, sid, "r1", "1").json()["gamification"]["serie"] == 3
    p = profil(candidat)
    assert p.gels == 0 and p.serie_record == 3
    gel = ActiviteJour.objects.get(utilisateur=candidat, date=AUJOURDHUI - timedelta(days=1))
    assert gel.gel is True and gel.questions == 0
    serie = api_candidat.get("/api/apprenant/").json()["serie"]
    assert serie == {"actuelle": 3, "record": 3, "aujourdhui_fait": True, "gels": 0}
    assert [a["date"] for a in api_candidat.get("/api/activite/").json()] == [
        str(AUJOURDHUI - timedelta(days=3)), str(AUJOURDHUI - timedelta(days=2)), str(AUJOURDHUI)]


def test_sans_gel_la_serie_repart(api_candidat, candidat, creer_question, activite, fake_ia):
    creer_question("r1")
    activite(candidat, 2, 3)
    services.profil_de(candidat)
    ProfilApprenant.objects.filter(utilisateur=candidat).update(gels=0)
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    assert repondre(api_candidat, sid, "r1", "1").json()["gamification"]["serie"] == 1
    assert not ActiviteJour.objects.filter(utilisateur=candidat, gel=True).exists()


def test_gels_recharges_chaque_lundi(candidat, jour, db):
    p = services.profil_de(candidat)
    assert p.gels == 1 and p.semaine_gel == AUJOURDHUI - timedelta(days=2)
    jour.aller(AUJOURDHUI + timedelta(days=5))             # lundi suivant
    assert services.profil_de(candidat).gels == 2
    jour.aller(AUJOURDHUI + timedelta(days=30))
    assert services.profil_de(candidat).gels == 2          # jamais plus de 2


# ------------------------------------------------------------------ révisions (Leitner)
def test_cartes_de_leitner(candidat, creer_question, jour):
    q = creer_question("k1")
    services.noter_carte(candidat, q, True)
    assert not CarteRevision.objects.exists()               # juste du premier coup : pas de carte
    services.noter_carte(candidat, q, False)
    carte = CarteRevision.objects.get()
    assert (carte.boite, carte.prochaine, carte.vues, carte.derniere_correcte) == (
        1, AUJOURDHUI + timedelta(days=1), 1, False)
    attendus = [(2, 2), (3, 4), (4, 8), (5, 16), (5, 16)]
    for boite, jours in attendus:
        services.noter_carte(candidat, q, True)
        carte.refresh_from_db()
        assert (carte.boite, carte.prochaine) == (boite, AUJOURDHUI + timedelta(days=jours))
    services.noter_carte(candidat, q, None)                 # « je ne sais pas » : retour en boîte 1
    carte.refresh_from_db()
    assert (carte.boite, carte.prochaine, carte.vues) == (1, AUJOURDHUI + timedelta(days=1), 7)


def test_question_de_forme_diagnostique_jamais_en_carte(candidat, creer_question, jour):
    services.noter_carte(candidat, creer_question("f1", forme="A"), False)
    assert not CarteRevision.objects.exists()


def test_reponse_fausse_en_session_cree_une_carte(api_candidat, candidat, creer_question, fake_ia):
    creer_question("w1")
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    repondre(api_candidat, sid, "w1", "0")
    assert CarteRevision.objects.get(utilisateur=candidat).question.cle == "w1"


def test_revision_404_quand_rien_n_est_du(api_candidat, candidat, creer_question, fake_ia):
    q = creer_question("v1")
    assert demarrer(api_candidat, mode="revision", matiere="mathematiques").status_code == 404
    CarteRevision.objects.create(utilisateur=candidat, question=q, boite=2, prochaine=AUJOURDHUI + timedelta(days=1))
    assert demarrer(api_candidat, mode="revision", matiere="toutes").status_code == 404
    assert Session.objects.count() == 0 and fake_ia.appels == []


def test_revision_sur_les_cartes_dues_au_plus_10(api_candidat, candidat, creer_question, fake_ia):
    for i in range(12):
        q = creer_question(f"v{i:02d}")
        CarteRevision.objects.create(utilisateur=candidat, question=q, boite=1,
                                     prochaine=AUJOURDHUI - timedelta(days=12 - i))
    pas_due = creer_question("v-futur")
    CarteRevision.objects.create(utilisateur=candidat, question=pas_due, prochaine=AUJOURDHUI + timedelta(days=3))
    p = creer_question("v-phys", matiere_id="physique", chapitre_id="P01")
    CarteRevision.objects.create(utilisateur=candidat, question=p, prochaine=AUJOURDHUI)

    r = demarrer(api_candidat, mode="revision", matiere="mathematiques")
    assert r.status_code == 201, r.content
    selection = fake_ia.charges("/selection")[-1]
    assert selection["politique"] == "aleatoire"
    assert selection["candidats"] == [f"v{i:02d}" for i in range(10)]      # les plus en retard d'abord
    assert r.json()["nb_max"] == 10

    r = demarrer(api_candidat, mode="revision", matiere="physique-chimie")
    assert fake_ia.charges("/selection")[-1]["candidats"] == ["v-phys"] and r.json()["nb_max"] == 1
    sid = r.json()["id"]
    corps = repondre(api_candidat, sid, "v-phys", "1").json()
    assert corps["gamification"]["bonus_fin"] == 30                         # révision terminée à 100 %
    carte = CarteRevision.objects.get(question=p)
    assert (carte.boite, carte.prochaine) == (2, AUJOURDHUI + timedelta(days=2))
    # une révision ne sert pas d'estimation du niveau
    assert not Session.objects.get(pk=sid).profilniveau_set.exists()


def test_revision_toutes_matieres(api_candidat, candidat, creer_question, fake_ia):
    for cle, matiere, chapitre in [("a", "mathematiques", "M01"), ("b", "physique", "P01")]:
        q = creer_question(cle, matiere_id=matiere, chapitre_id=chapitre)
        CarteRevision.objects.create(utilisateur=candidat, question=q, prochaine=AUJOURDHUI)
    r = demarrer(api_candidat, mode="revision", matiere="toutes")
    assert r.status_code == 201
    assert set(fake_ia.charges("/selection")[-1]["candidats"]) == {"a", "b"}
    assert r.json()["sujet"] == "toutes"
    assert demarrer(api_candidat, mode="lecon", matiere="toutes", chapitre="M01").status_code == 400


# ------------------------------------------------------------------ badges
def test_badges_de_serie(api_candidat, candidat, creer_question, activite, fake_ia):
    creer_question("b1")
    activite(candidat, *range(1, 30))             # 29 jours avant aujourd'hui
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    nouveaux = {b["code"] for b in repondre(api_candidat, sid, "b1", "1").json()["gamification"]["nouveaux_badges"]}
    assert {"serie_3", "serie_7", "serie_30", "premier_pas"} <= nouveaux


def test_badge_serie_3_seulement_a_3_jours(api_candidat, candidat, creer_question, activite, fake_ia):
    creer_question("b1")
    activite(candidat, 1)
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    repondre(api_candidat, sid, "b1", "1")
    assert "serie_3" not in badges_de(candidat)


def test_badge_cent_questions(api_candidat, candidat, creer_question, passe, fake_ia):
    q = creer_question("c0")
    for _ in range(99):
        passe(candidat, [q], [False])
    creer_question("c1")
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    courante = Session.objects.get(pk=sid).question_courante.cle
    codes = {b["code"] for b in repondre(api_candidat, sid, courante, "0").json()["gamification"]["nouveaux_badges"]}
    assert "cent_questions" in codes


def test_badge_objectif_7(api_candidat, candidat, creer_question, activite, fake_ia):
    creer_question("b1")
    activite(candidat, 1, 2, 3, 4, 5, 6, xp=100, objectif_atteint=True)
    api_candidat.patch("/api/apprenant/", {"objectif_xp_jour": 20}, format="json")
    ProfilApprenant.objects.filter(utilisateur=candidat).update(xp_total=0)
    ActiviteJour.objects.create(utilisateur=candidat, date=AUJOURDHUI, xp=10, questions=1)
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    g = repondre(api_candidat, sid, "b1", "1").json()["gamification"]
    assert g["objectif_vient_d_etre_atteint"] is True
    assert "objectif_7" in {b["code"] for b in g["nouveaux_badges"]}


def test_badge_chapitre_maitrise(api_candidat, candidat, creer_question, passe, fake_ia):
    questions = [creer_question(f"h{i}", b=2.0) for i in range(14)]
    passe(candidat, questions, [True] * 14)
    creer_question("h-der", b=2.0)
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    g = repondre(api_candidat, sid, "h-der", "1").json()["gamification"]
    assert "chapitre_maitrise" in {b["code"] for b in g["nouveaux_badges"]}


def test_badge_revision_10(api_candidat, candidat, creer_question, fake_ia):
    for i in range(9):
        CarteRevision.objects.create(utilisateur=candidat, question=creer_question(f"m{i}"), boite=5,
                                     prochaine=AUJOURDHUI + timedelta(days=10))
    q = creer_question("m-der")
    CarteRevision.objects.create(utilisateur=candidat, question=q, boite=4, prochaine=AUJOURDHUI)
    sid = demarrer(api_candidat, mode="revision", matiere="mathematiques").json()["id"]
    g = repondre(api_candidat, sid, "m-der", "1").json()["gamification"]
    assert "revision_10" in {b["code"] for b in g["nouveaux_badges"]}


def test_un_badge_n_est_obtenu_qu_une_fois(api_candidat, candidat, creer_question, fake_ia):
    creer_question("u1")
    creer_question("u2")
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    premier = repondre(api_candidat, sid, "u1", "1").json()["gamification"]["nouveaux_badges"]
    second = repondre(api_candidat, sid, "u2", "1").json()["gamification"]["nouveaux_badges"]
    assert [b["code"] for b in premier] == ["premier_pas"]
    assert premier[0] == {"code": "premier_pas", "nom": "Premier pas", "icone": "footprints"}
    assert second == []
    assert ObtentionBadge.objects.filter(utilisateur=candidat, code="premier_pas").count() == 1
