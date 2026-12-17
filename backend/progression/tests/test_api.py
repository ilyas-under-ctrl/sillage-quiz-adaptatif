"""Routes de l'application élève (docs/produit_etudiant.md, section 5).

Ce qui est protégé : les formes JSON du contrat, la validation du profil, les
couronnes / maîtrise / unité recommandée, les concours blancs (ordre, durée,
classement sur la meilleure tentative), la confidentialité et les bornes du
classement hebdomadaire, l'idempotence des favoris, la fiche de cours.
"""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from banque.models import Chapitre, Question
from progression.models import ActiviteJour, CarteRevision, Favori, ObtentionBadge, ProfilApprenant
from quiz.models import ProfilNiveau, Session

from .conftest import AUJOURDHUI, demarrer, jouer, repondre


# ------------------------------------------------------------------ profil d'apprentissage
def test_apprenant_nouveau_compte(api_candidat, candidat, banque):
    r = api_candidat.get("/api/apprenant/")
    assert r.status_code == 200
    data = r.json()
    assert data == {
        "objectif_xp_jour": 50, "date_concours": None, "jours_avant_concours": None, "concours_cible": "",
        "onboarding_fait": False, "xp_total": 0, "niveau": 1, "xp_niveau_actuel": 0, "xp_niveau_suivant": 50,
        "serie": {"actuelle": 0, "record": 0, "aujourdhui_fait": False, "gels": 1},
        "aujourdhui": {"xp": 0, "objectif": 50, "questions": 0, "justes": 0, "objectif_atteint": False},
        "revisions_dues": 0, "recommandation": None,
    }


def test_apprenant_exige_une_connexion(api, db):
    assert api.get("/api/apprenant/").status_code == 401
    assert api.get("/api/parcours/mathematiques/").status_code == 401
    assert api.get("/api/classement/").status_code == 401


def test_patch_apprenant(api_candidat, candidat, banque):
    r = api_candidat.patch("/api/apprenant/", {"objectif_xp_jour": 100, "date_concours": "2027-07-20",
                                               "concours_cible": "ENSAM", "onboarding_fait": True}, format="json")
    assert r.status_code == 200, r.content
    data = r.json()
    assert (data["objectif_xp_jour"], data["date_concours"], data["concours_cible"], data["onboarding_fait"]) == (
        100, "2027-07-20", "ENSAM", True)
    assert data["jours_avant_concours"] == (date(2027, 7, 20) - AUJOURDHUI).days
    assert data["aujourdhui"]["objectif"] == 100
    r = api_candidat.patch("/api/apprenant/", {"date_concours": None, "concours_cible": ""}, format="json")
    assert r.json()["date_concours"] is None and r.json()["concours_cible"] == ""
    assert r.json()["objectif_xp_jour"] == 100                         # champs absents inchangés


@pytest.mark.parametrize("donnees", [{"objectif_xp_jour": 30}, {"objectif_xp_jour": "beaucoup"},
                                     {"concours_cible": "ENCG"}, {"date_concours": "demain"}])
def test_patch_apprenant_refuse_les_valeurs_hors_contrat(api_candidat, candidat, banque, donnees):
    r = api_candidat.patch("/api/apprenant/", donnees, format="json")
    assert r.status_code == 400
    data = api_candidat.get("/api/apprenant/").json()
    assert (data["objectif_xp_jour"], data["concours_cible"], data["date_concours"]) == (50, "", None)


def test_apprenant_compte_les_revisions_dues_et_recommande_une_lecon(api_candidat, candidat, creer_question):
    for i in range(3):
        creer_question(f"q{i}")
    CarteRevision.objects.create(utilisateur=candidat, question=Question.objects.get(cle="q0"), prochaine=AUJOURDHUI)
    data = api_candidat.get("/api/apprenant/").json()
    assert data["revisions_dues"] == 1
    assert data["recommandation"] == {"matiere": "mathematiques", "chapitre": "M01", "nom": "Limites", "lecon": 1}


# ------------------------------------------------------------------ parcours
@pytest.fixture
def chapitres_maths(banque):
    for code, nom in [("M03", "Réciproques"), ("M04", "Suites")]:
        Chapitre.objects.create(code=code, nom=nom, matiere_id="mathematiques")


def test_parcours_unites_couronnes_maitrise_et_recommandation(api_candidat, candidat, creer_question,
                                                               chapitres_maths, passe):
    m01 = [creer_question(f"a{i}") for i in range(15)]
    m02 = [creer_question(f"b{i}", chapitre_id="M02") for i in range(3)]
    for i in range(4):
        creer_question(f"c{i}", chapitre_id="M03")
    creer_question("d0", chapitre_id="M04")               # moins de 3 questions : jamais recommandée
    passe(candidat, m01, [True] * 15)                       # M01 : 5 couronnes
    passe(candidat, m02, [False, False])                    # M02 : 2 réponses -> 0 couronne

    r = api_candidat.get("/api/parcours/mathematiques/")
    assert r.status_code == 200
    data = r.json()
    unites = {u["code"]: u for u in data["unites"]}
    assert [u["code"] for u in data["unites"]] == ["M01", "M02", "M03", "M04"]
    assert [u["ordre"] for u in data["unites"]] == [1, 2, 3, 4]
    a = unites["M01"]
    assert set(a) == {"code", "nom", "matiere", "ordre", "nb_questions", "repondues", "justes", "theta", "maitrise",
                      "couronnes", "lecons_terminees", "lecons_total", "statut", "recommandee", "fiche"}
    assert (a["nb_questions"], a["repondues"], a["justes"], a["couronnes"], a["statut"]) == (15, 15, 15, 5, "maitrisee")
    assert a["theta"] > 1.5 and a["maitrise"] == round(100 / (1 + 2.718281828 ** -a["theta"]))
    assert a["matiere"] == "mathematiques" and a["lecons_total"] == 5 and a["fiche"] is False
    b = unites["M02"]
    assert (b["repondues"], b["justes"], b["couronnes"], b["statut"]) == (2, 0, 0, "en_cours")
    assert b["maitrise"] is not None
    assert unites["M03"]["statut"] == "a_commencer" and unites["M03"]["theta"] is None
    assert unites["M03"]["maitrise"] is None
    # recommandée : la première avec ≥ 3 questions et < 3 couronnes
    assert [u["code"] for u in data["unites"] if u["recommandee"]] == ["M02"]
    # progression : moyenne des couronnes / 5 sur les unités qui ont des questions
    assert data["progression"] == round((5 + 0 + 0 + 0) / 20 * 100)


def test_parcours_physique_chimie_physique_puis_chimie_et_unites_sans_question(api_candidat, banque):
    Chapitre.objects.create(code="P02", nom="Mécanique", matiere_id="physique")
    data = api_candidat.get("/api/parcours/physique-chimie/").json()
    assert [u["code"] for u in data["unites"]] == ["P01", "P02", "C01"]
    assert all(u["nb_questions"] == 0 and u["matiere"] == "physique-chimie" for u in data["unites"])
    assert data["progression"] == 0
    assert api_candidat.get("/api/parcours/physique/").status_code == 404


def test_lecons_terminees_plafonnees_a_5(api_candidat, candidat, creer_question, fake_ia):
    creer_question("x1")
    for _ in range(6):
        sid = demarrer(api_candidat, mode="lecon", matiere="mathematiques", chapitre="M01").json()["id"]
        jouer(api_candidat, sid, "x1", ["juste"])
    unite = api_candidat.get("/api/parcours/mathematiques/M01/").json()
    assert unite["lecons_terminees"] == 5
    assert Session.objects.filter(mode="lecon", termine=True).count() == 6


def test_unite_detail_annales_et_historique(api_candidat, candidat, creer_question, passe):
    q1 = creer_question("ensa-2024-maths-q01", annee=2024)
    creer_question("ensa-2023-maths-q02", annee=2023)
    creer_question("var-1", origine=Question.Origine.VARIANTE)
    creer_question("autre", chapitre_id="M02")
    passe(candidat, [q1], [True])
    passe(candidat, [q1], [False])                          # la dernière réponse fait foi
    r = api_candidat.get("/api/parcours/mathematiques/M01/")
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == "M01" and data["repondues"] == 2
    assert [a["cle"] for a in data["annales"]] == ["ensa-2024-maths-q01", "ensa-2023-maths-q02"]
    assert data["annales"][0] == {"cle": "ensa-2024-maths-q01", "annee": 2024, "concours": "ENSA",
                                  "enonce": "Énoncé ensa-2024-maths-q01", "difficulte_estimee": 3,
                                  "repondue": True, "correcte": False}
    assert data["annales"][1]["repondue"] is False and data["annales"][1]["correcte"] is None
    # historique : même θ que l'unité (EAP cumulé), à la fin de chaque jour actif
    assert data["historique"] == [{"date": str(timezone.localdate()), "theta": data["theta"]}]
    assert api_candidat.get("/api/parcours/mathematiques/P01/").status_code == 404


# ------------------------------------------------------------------ fiches de cours
def ecrire_fiche(settings, code, texte):
    dossier = settings.DATA_DIR / "cours"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / f"{code}.md").write_bytes(texte.encode("utf-8"))


def test_fiche_de_chapitre_avec_en_tete(api_candidat, banque, settings):
    ecrire_fiche(settings, "M01", "﻿---\r\nchapitre: M01\r\ntitre: \"Limites : l'essentiel\"\r\n"
                                  "statut: a_valider\r\nauteur: agent-claude\r\n---\r\n\r\n# Cours\r\n\r\n$\\lim$ ---\r\n")
    r = api_candidat.get("/api/chapitres/M01/fiche/")
    assert r.status_code == 200
    assert r.json() == {"code": "M01", "nom": "Limites", "matiere": "mathematiques",
                        "titre": "Limites : l'essentiel", "statut": "a_valider", "auteur": "agent-claude",
                        "contenu": "# Cours\n\n$\\lim$ ---\n"}
    assert api_candidat.get("/api/parcours/mathematiques/").json()["unites"][0]["fiche"] is True


def test_fiche_sans_en_tete_et_physique(api_candidat, banque, settings):
    ecrire_fiche(settings, "P01", "Juste du texte.")
    data = api_candidat.get("/api/chapitres/P01/fiche/").json()
    assert (data["titre"], data["matiere"], data["statut"], data["contenu"]) == (
        "Ondes", "physique-chimie", "", "Juste du texte.")


@pytest.mark.parametrize("code", ["M02", "Z99", "..%2Fsecret", "m01"])
def test_fiche_absente_404(api_candidat, banque, settings, code):
    ecrire_fiche(settings, "M01", "x")
    assert api_candidat.get(f"/api/chapitres/{code}/fiche/").status_code == 404


# ------------------------------------------------------------------ activité, badges, révisions
def test_activite_omet_les_jours_vides_et_gels_du_plus_ancien_au_plus_recent(api_candidat, candidat, activite):
    activite(candidat, 0, 3, 200)
    ActiviteJour.objects.create(utilisateur=candidat, date=AUJOURDHUI - timedelta(days=1), gel=True)
    data = api_candidat.get("/api/activite/").json()
    assert [d["date"] for d in data] == [str(AUJOURDHUI - timedelta(days=3)), str(AUJOURDHUI)]
    assert set(data[0]) == {"date", "xp", "questions", "justes", "objectif_atteint"}
    assert len(api_candidat.get("/api/activite/?jours=1").json()) == 1
    assert len(api_candidat.get("/api/activite/?jours=365").json()) == 3
    assert api_candidat.get("/api/activite/?jours=0").status_code == 400


def test_liste_des_badges(api_candidat, candidat, activite, banque):
    activite(candidat, 0, 1, 2, 3)
    ObtentionBadge.objects.create(utilisateur=candidat, code="serie_3", date=AUJOURDHUI)
    data = api_candidat.get("/api/badges/").json()
    assert len(data) == 11
    par_code = {b["code"]: b for b in data}
    assert par_code["serie_7"] == {"code": "serie_7", "nom": "Une semaine", "description": "7 jours d'entraînement de suite",
                                   "icone": "flame", "obtenu": False, "date": None,
                                   "progression": {"actuel": 4, "cible": 7}}
    assert par_code["serie_3"]["obtenu"] is True and par_code["serie_3"]["date"] == str(AUJOURDHUI)
    assert par_code["serie_3"]["progression"] == {"actuel": 3, "cible": 3}


def test_resume_des_revisions(api_candidat, candidat, creer_question):
    for i, (boite, decalage, matiere, chapitre) in enumerate([
            (1, 0, "mathematiques", "M01"), (2, -3, "mathematiques", "M01"), (3, 0, "physique", "P01"),
            (5, 4, "chimie", "C01"), (1, 1, "mathematiques", "M01")]):
        q = creer_question(f"r{i}", matiere_id=matiere, chapitre_id=chapitre)
        CarteRevision.objects.create(utilisateur=candidat, question=q, boite=boite,
                                     prochaine=AUJOURDHUI + timedelta(days=decalage))
    rejetee = creer_question("r-rejetee", statut=Question.Statut.REJETE)
    CarteRevision.objects.create(utilisateur=candidat, question=rejetee, prochaine=AUJOURDHUI)
    assert api_candidat.get("/api/revisions/").json() == {
        "dues": 3, "total": 6, "par_boite": {"1": 3, "2": 1, "3": 1, "4": 0, "5": 1},
        "par_matiere": {"mathematiques": 2, "physique-chimie": 1},
        "prochaine_date": str(AUJOURDHUI + timedelta(days=1)),
    }


# ------------------------------------------------------------------ concours blancs
@pytest.fixture
def annale(creer_question):
    """ensa-2025-maths : 11 questions dont 2 de forme diagnostique, une rejetée ; un autre sujet."""
    for n in (10, 2, 1, 3, 4, 5, 6, 7, 8, 9, 11):
        creer_question(f"ensa-2025-maths-q{n:02d}", annee=2025, forme="A" if n in (3, 4) else "")
    creer_question("ensa-2025-maths-q12", annee=2025, statut=Question.Statut.REJETE)
    creer_question("ensam-2013-maths-sm-q01", annee=2013, concours="ENSAM")
    creer_question("ensam-2019-pc-q01", annee=2019, concours="ENSAM", matiere_id="physique", chapitre_id="P01")
    creer_question("ensam-2019-pc-q02", annee=2019, concours="ENSAM", matiere_id="chimie", chapitre_id="C01")


ORDRE = [f"ensa-2025-maths-q{n:02d}" for n in range(1, 12)]


def test_catalogue_des_annales(api_candidat, annale):
    data = {a["sujet"]: a for a in api_candidat.get("/api/annales/").json()}
    assert set(data) == {"ensa-2025-maths", "ensam-2013-maths-sm", "ensam-2019-pc"}
    assert data["ensa-2025-maths"] == {
        "sujet": "ensa-2025-maths", "concours": "ENSA", "annee": 2025, "matiere": "mathematiques",
        "matiere_libelle": "Mathématiques", "nb_questions": 11, "duree_minutes": 90, "meilleur_score": None,
        "meilleur_bareme": None, "tentatives": 0, "derniere": None}
    assert data["ensam-2013-maths-sm"]["duree_minutes"] == 120
    assert (data["ensam-2019-pc"]["matiere"], data["ensam-2019-pc"]["nb_questions"],
            data["ensam-2019-pc"]["duree_minutes"]) == ("physique-chimie", 2, 90)


def test_concours_blanc_ordre_duree_et_politique_diagnostic(api_candidat, annale, fake_ia):
    r = demarrer(api_candidat, mode="concours_blanc", sujet="ensa-2025-maths")
    assert r.status_code == 201, r.content
    data = r.json()
    selection = fake_ia.charges("/selection")[-1]
    assert selection["politique"] == "diagnostic" and selection["candidats"] == ORDRE
    assert (data["sujet"], data["matiere"], data["concours"], data["nb_max"], data["duree_minutes"]) == (
        "ensa-2025-maths", "mathematiques", "ENSA", 11, 90)
    assert data["question_courante"]["cle"] == "ensa-2025-maths-q01"


@pytest.mark.parametrize("sujet, code", [("", 400), ("ensa-2025", 404), ("ensa-2025-math", 404),
                                         ("inconnu-2020-maths", 404), ("../x", 400)])
def test_concours_blanc_sujet_obligatoire_et_exact(api_candidat, annale, fake_ia, sujet, code):
    assert demarrer(api_candidat, mode="concours_blanc", sujet=sujet).status_code == code
    assert Session.objects.count() == 0


def test_concours_blanc_bonus_badge_et_classement(api_candidat, candidat, creer_utilisateur, client_de, annale,
                                                  fake_ia):
    # Deux autres élèves : leur meilleure tentative compte, pas la moins bonne.
    for nom, scores in [("fort", [(20, 90.0), (6, 40.0)]), ("faible", [(-3, 10.0)])]:
        u = creer_utilisateur(nom)
        for bareme, score in scores:
            Session.objects.create(utilisateur=u, mode="concours_blanc", sujet="ensa-2025-maths",
                                   matiere_id="mathematiques", termine=True, score=score, score_bareme=bareme)
    sid = demarrer(api_candidat, mode="concours_blanc", sujet="ensa-2025-maths").json()["id"]
    corps, fin = jouer(api_candidat, sid, ORDRE[0], ["juste"] * 5 + ["faux"] * 3 + [None] * 3)
    assert fin is None
    g = corps["gamification"]
    # Les XP des réponses sont comptés au rendu de la copie, avec le bonus (rien pendant l'épreuve).
    assert g["bonus_fin"] == 50 and g["xp_gagne"] == 5 * 10 + 50
    assert "concours_blanc" in {b["code"] for b in g["nouveaux_badges"]}
    detail = api_candidat.get(f"/api/sessions/{sid}/").json()
    assert detail["score_bareme"] == 5 * 2 - 3
    assert detail["classement"] == {"rang": 2, "sur": 3, "percentile": 33}
    assert detail["xp"] == 5 * 10 + 50 and detail["duree_minutes"] == 90
    annales = {a["sujet"]: a for a in api_candidat.get("/api/annales/").json()}
    a = annales["ensa-2025-maths"]
    assert (a["tentatives"], a["meilleur_bareme"]) == (1, 7) and a["derniere"] is not None
    assert a["meilleur_score"] == pytest.approx(45.5)


def test_classement_sur_la_meilleure_tentative_de_l_eleve(api_candidat, candidat, creer_utilisateur, annale, fake_ia):
    autre = creer_utilisateur("autre")
    Session.objects.create(utilisateur=autre, mode="concours_blanc", sujet="ensa-2025-maths",
                           matiere_id="mathematiques", termine=True, score=50.0, score_bareme=10)
    Session.objects.create(utilisateur=candidat, mode="concours_blanc", sujet="ensa-2025-maths",
                           matiere_id="mathematiques", termine=True, score=90.0, score_bareme=19)
    sid = demarrer(api_candidat, mode="concours_blanc", sujet="ensa-2025-maths").json()["id"]
    jouer(api_candidat, sid, ORDRE[0], ["faux"])
    api_candidat.post(f"/api/sessions/{sid}/abandonner/")
    # cette tentative (−1) est moins bonne, mais le rang est celui de la meilleure (19 > 10)
    assert api_candidat.get(f"/api/sessions/{sid}/").json()["classement"] == {"rang": 1, "sur": 2, "percentile": 50}


def test_concours_blanc_rendu_avant_la_fin_garde_le_bonus(api_candidat, candidat, annale, fake_ia):
    sid = demarrer(api_candidat, mode="concours_blanc", sujet="ensa-2025-maths").json()["id"]
    jouer(api_candidat, sid, ORDRE[0], ["juste", "faux"])
    r = api_candidat.post(f"/api/sessions/{sid}/abandonner/")
    assert r.json()["gamification"]["bonus_fin"] == 50 and r.json()["xp"] == 60
    assert ObtentionBadge.objects.filter(utilisateur=candidat, code="concours_blanc").exists()
    assert api_candidat.get(f"/api/sessions/{sid}/").json()["classement"] == {"rang": 1, "sur": 1, "percentile": 100}


def test_concours_blanc_rien_ne_bouge_avant_le_rendu(api_candidat, candidat, annale, fake_ia):
    """Ni XP ni carte de révision pendant l'épreuve (l'en-tête les affiche) ; tout est compté au rendu."""
    sid = demarrer(api_candidat, mode="concours_blanc", sujet="ensa-2025-maths").json()["id"]
    corps, courante = jouer(api_candidat, sid, ORDRE[0], ["faux", "juste"])
    assert courante is not None and corps["gamification"] is None
    assert ProfilApprenant.objects.get(utilisateur=candidat).xp_total == 0
    assert not CarteRevision.objects.filter(utilisateur=candidat).exists()
    assert not ActiviteJour.objects.filter(utilisateur=candidat).exists()
    g = api_candidat.post(f"/api/sessions/{sid}/abandonner/").json()["gamification"]
    assert g["xp_gagne"] == 10 + 50 and g["xp_total"] == 60
    assert CarteRevision.objects.filter(utilisateur=candidat, question__cle=ORDRE[0], boite=1).exists()
    assert ActiviteJour.objects.get(utilisateur=candidat).questions == 2


def test_concours_blanc_rendu_sans_reponse_rien(api_candidat, candidat, annale, fake_ia):
    sid = demarrer(api_candidat, mode="concours_blanc", sujet="ensa-2025-maths").json()["id"]
    r = api_candidat.post(f"/api/sessions/{sid}/abandonner/")
    assert r.json()["gamification"]["bonus_fin"] == 0 and r.json()["xp"] == 0
    assert api_candidat.get(f"/api/sessions/{sid}/").json()["classement"] is None
    assert api_candidat.get("/api/annales/").json()[0]["tentatives"] == 0


def test_classement_null_hors_concours_blanc(api_candidat, creer_question, fake_ia):
    creer_question("z1")
    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    assert api_candidat.get(f"/api/sessions/{sid}/").json()["classement"] is None


# ------------------------------------------------------------------ classement hebdomadaire
def test_classement_semaine_lundi_dimanche_et_confidentialite(api_candidat, candidat, creer_utilisateur, banque):
    salma = creer_utilisateur("salma99", first_name="Salma", last_name="bennani", email="salma@exemple.ma")
    sans_prenom = creer_utilisateur("yassine@exemple.ma", email="yassine@exemple.ma")
    lundi, dimanche = date(2026, 11, 23), date(2026, 11, 29)
    ActiviteJour.objects.create(utilisateur=salma, date=lundi, xp=300, questions=5)
    ActiviteJour.objects.create(utilisateur=salma, date=dimanche, xp=110, questions=5)
    ActiviteJour.objects.create(utilisateur=salma, date=lundi - timedelta(days=1), xp=1000, questions=5)  # hors semaine
    ActiviteJour.objects.create(utilisateur=sans_prenom, date=AUJOURDHUI, xp=120, questions=5)
    ActiviteJour.objects.create(utilisateur=candidat, date=AUJOURDHUI, xp=120, questions=5)
    ProfilApprenant.objects.create(utilisateur=salma, xp_total=1800)
    r = api_candidat.get("/api/classement/?periode=semaine")
    assert r.status_code == 200
    data = r.json()
    assert (data["periode"], data["debut"], data["fin"]) == ("semaine", "2026-11-23", "2026-11-29")
    assert data["lignes"][0] == {"rang": 1, "nom": "Salma B.", "xp": 410, "niveau": 7, "moi": False}
    assert [(l["rang"], l["nom"], l["moi"]) for l in data["lignes"][1:]] == [
        (2, "candidat1", True), (2, "yassine", False)]
    assert data["moi"] == {"rang": 2, "xp": 120}
    assert "@" not in str(data)
    assert api_candidat.get("/api/classement/?periode=annee").status_code == 400


def test_classement_30_premiers_plus_ma_ligne(api_candidat, candidat, creer_utilisateur, banque):
    for i in range(35):
        ActiviteJour.objects.create(utilisateur=creer_utilisateur(f"e{i:02d}"), date=AUJOURDHUI, xp=100 + i,
                                    questions=1)
    data = api_candidat.get("/api/classement/").json()
    assert len(data["lignes"]) == 30 and data["moi"] == {"rang": None, "xp": 0}
    ActiviteJour.objects.create(utilisateur=candidat, date=AUJOURDHUI, xp=5, questions=1)
    data = api_candidat.get("/api/classement/").json()
    assert len(data["lignes"]) == 31
    assert data["lignes"][-1] == {"rang": 36, "nom": "candidat1", "xp": 5, "niveau": 1, "moi": True}
    assert data["moi"] == {"rang": 36, "xp": 5}


# ------------------------------------------------------------------ favoris
def test_favoris_idempotents(api_candidat, candidat, creer_question):
    creer_question("f1")
    creer_question("f2")
    for _ in range(2):
        r = api_candidat.post("/api/favoris/", {"cle": "f1"}, format="json")
        assert r.status_code == 201
    assert Favori.objects.filter(utilisateur=candidat).count() == 1
    liste = api_candidat.get("/api/favoris/").json()
    assert [q["cle"] for q in liste] == ["f1"] and liste[0]["favori"] is True
    assert "bonne_reponse" not in liste[0]
    questions = {q["cle"]: q["favori"] for q in api_candidat.get("/api/questions/").json()["results"]}
    assert questions == {"f1": True, "f2": False}
    assert api_candidat.get("/api/questions/f2/").json()["favori"] is False
    assert api_candidat.delete("/api/favoris/f1/").status_code == 204
    assert api_candidat.delete("/api/favoris/f1/").status_code == 204
    assert api_candidat.get("/api/favoris/").json() == []


def test_favori_question_inconnue_ou_rejetee(api_candidat, creer_question):
    creer_question("rej", statut=Question.Statut.REJETE)
    assert api_candidat.post("/api/favoris/", {"cle": "rej"}, format="json").status_code == 404
    assert api_candidat.post("/api/favoris/", {"cle": "nope"}, format="json").status_code == 404
    assert api_candidat.post("/api/favoris/", {}, format="json").status_code == 400


def test_favoris_d_un_autre_eleve_invisibles(api_candidat, creer_utilisateur, client_de, creer_question):
    creer_question("f1")
    autre = client_de(creer_utilisateur("autre"))
    autre.post("/api/favoris/", {"cle": "f1"}, format="json")
    assert api_candidat.get("/api/favoris/").json() == []
    assert api_candidat.get("/api/questions/f1/").json()["favori"] is False


# ------------------------------------------------------------------ tableau de bord
def test_score_estime_au_tableau_de_bord(api_candidat, candidat, banque):
    ProfilNiveau.objects.create(utilisateur=candidat, matiere_id="mathematiques", theta=0.0, se=0.5)
    data = api_candidat.get("/api/tableau-de-bord/").json()["matieres"]
    assert data["mathematiques"]["score_estime"] == {"bareme": 18, "sur": 40, "pourcentage": 45}
    assert data["physique-chimie"]["score_estime"] is None


def test_favori_aussi_dans_les_questions_des_sessions(api_candidat, candidat, creer_question, fake_ia):
    creer_question("g1")
    creer_question("g2")
    api_candidat.post("/api/favoris/", {"cle": "g1"}, format="json")
    r = demarrer(api_candidat, mode="entrainement", matiere="mathematiques")
    assert r.json()["question_courante"] == {**r.json()["question_courante"], "cle": "g1", "favori": True}
    corps = repondre(api_candidat, r.json()["id"], "g1", "1").json()
    assert corps["question"]["favori"] is True
    assert corps["session"]["question_courante"]["favori"] is False
