"""Comptes : inscription, connexion JWT, profil, suppression.

Ce qui est protégé : personne ne peut se donner le rôle de validateur (ni à
l'inscription, ni en modifiant son profil) ; un mot de passe faible est refusé ;
la connexion par jeton fonctionne de bout en bout.
"""

import pytest

from comptes.models import Utilisateur

INSCRIPTION = {"username": "amina", "email": "amina@example.com", "password": "Concours-ENSA-2026",
               "concours_vises": ["ENSA"], "filiere": "SM", "niveau_declare": 3}


def test_inscription_cree_un_candidat_et_renvoie_des_jetons(api, db):
    r = api.post("/api/auth/inscription/", INSCRIPTION, format="json")
    assert r.status_code == 201, r.content
    corps = r.json()
    assert corps["access"] and corps["refresh"]
    assert corps["utilisateur"]["role"] == "candidat" and corps["utilisateur"]["peut_valider"] is False
    assert "password" not in corps["utilisateur"]
    u = Utilisateur.objects.get(username="amina")
    assert u.check_password(INSCRIPTION["password"]) and u.concours_vises == ["ENSA"]


@pytest.mark.parametrize("champ", [{"role": "admin"}, {"role": "validateur"}, {"is_staff": True},
                                   {"is_superuser": True}])
def test_inscription_ne_permet_pas_de_s_attribuer_des_droits(api, db, champ):
    r = api.post("/api/auth/inscription/", {**INSCRIPTION, **champ}, format="json")
    assert r.status_code == 201
    u = Utilisateur.objects.get(username="amina")
    assert (u.role, u.is_staff, u.is_superuser, u.peut_valider) == ("candidat", False, False, False)


@pytest.mark.parametrize("modif", [{"password": "12345678"}, {"password": "court"}, {"concours_vises": ["ENSAM", "X"]},
                                   {"username": ""}])
def test_inscription_invalide_400_sans_compte(api, db, modif):
    r = api.post("/api/auth/inscription/", {**INSCRIPTION, **modif}, format="json")
    assert r.status_code == 400
    assert not Utilisateur.objects.exists()


def test_connexion_jwt_puis_profil(api, db):
    api.post("/api/auth/inscription/", INSCRIPTION, format="json")
    r = api.post("/api/auth/connexion/", {"username": "amina", "password": "mauvais"}, format="json")
    assert r.status_code == 401
    r = api.post("/api/auth/connexion/", {"username": "amina", "password": INSCRIPTION["password"]}, format="json")
    assert r.status_code == 200
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")
    moi = api.get("/api/moi/")
    assert moi.status_code == 200 and moi.json()["username"] == "amina"
    r = api.post("/api/auth/rafraichir/", {"refresh": r.json()["refresh"]}, format="json")
    assert r.status_code == 200 and r.json()["access"]


def test_profil_exige_une_connexion(api, db):
    assert api.get("/api/moi/").status_code == 401
    api.credentials(HTTP_AUTHORIZATION="Bearer jeton.invalide")
    assert api.get("/api/moi/").status_code == 401


def test_modifier_son_profil_sans_changer_son_role(api_candidat, candidat):
    r = api_candidat.patch("/api/moi/", {"filiere": "PC", "objectif_score": 80, "role": "validateur",
                                         "username": "autre", "is_staff": True}, format="json")
    assert r.status_code == 200
    u = Utilisateur.objects.get(pk=candidat.pk)
    assert (u.filiere, u.objectif_score) == ("PC", 80)                       # contrôle : la modification passe
    assert (u.role, u.username, u.is_staff, u.peut_valider) == ("candidat", "candidat1", False, False)


def test_supprimer_son_compte(api_candidat, candidat, creer_utilisateur):
    autre = creer_utilisateur("autre")
    assert api_candidat.delete("/api/moi/").status_code == 204
    assert not Utilisateur.objects.filter(pk=candidat.pk).exists()
    assert Utilisateur.objects.filter(pk=autre.pk).exists()


def test_connexion_limitee_en_debit(api, db):
    statuts = [api.post("/api/auth/connexion/", {"username": "x", "password": "y"}, format="json").status_code
               for _ in range(21)]
    assert statuts[:20] == [401] * 20 and statuts[20] == 429


# ------------------------------------------------------------------ mot de passe
ACTUEL = "MotDePasse-tres-sur-42"  # celui de la fixture creer_utilisateur


def test_changer_son_mot_de_passe(api_candidat, candidat, api):
    r = api_candidat.post("/api/moi/mot-de-passe/", {"ancien": ACTUEL, "nouveau": "Nouveau-Concours-2027"},
                          format="json")
    assert r.status_code == 204, r.content
    candidat.refresh_from_db()
    assert candidat.check_password("Nouveau-Concours-2027") and not candidat.check_password(ACTUEL)
    connexion = api.post("/api/auth/connexion/", {"username": "candidat1", "password": "Nouveau-Concours-2027"},
                         format="json")
    assert connexion.status_code == 200


@pytest.mark.parametrize("donnees, champ", [
    ({"ancien": "pas-le-bon-42", "nouveau": "Nouveau-Concours-2027"}, "ancien"),
    ({"ancien": ACTUEL, "nouveau": "12345678"}, "nouveau"),                 # trop courant / numérique
    ({"ancien": ACTUEL, "nouveau": "court"}, "nouveau"),
    ({"ancien": ACTUEL, "nouveau": ACTUEL}, "nouveau"),
    ({"nouveau": "Nouveau-Concours-2027"}, "ancien"),
])
def test_changement_refuse_sans_modification(api_candidat, candidat, donnees, champ):
    r = api_candidat.post("/api/moi/mot-de-passe/", donnees, format="json")
    assert r.status_code == 400 and champ in r.json()
    candidat.refresh_from_db()
    assert candidat.check_password(ACTUEL)


def test_changement_exige_une_connexion(api, db):
    assert api.post("/api/moi/mot-de-passe/", {"ancien": "x", "nouveau": "y"}, format="json").status_code == 401
