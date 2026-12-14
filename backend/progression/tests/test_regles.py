"""Règles de jeu pures (docs/produit_etudiant.md, section 2) : chaque valeur du contrat est vérifiée."""

from datetime import date, timedelta

import pytest

from progression import regles

J = date(2026, 11, 25)  # un mercredi ; la semaine commence le lundi 23


def jours_avant(*n):
    return {J - timedelta(days=k) for k in n}


# ------------------------------------------------------------------ XP et niveau
@pytest.mark.parametrize("correcte, difficulte, xp", [
    (True, 1, 10), (True, 3, 10), (True, 4, 15), (True, 5, 15), (False, 5, 0), (None, 5, 0)])
def test_xp_d_une_reponse(correcte, difficulte, xp):
    assert regles.xp_reponse(correcte, difficulte) == xp


@pytest.mark.parametrize("mode, n, justes, bonus", [
    ("lecon", 8, 8, 30), ("lecon", 8, 7, 20), ("chapitre", 5, 5, 30), ("revision", 3, 0, 20),
    ("concours_blanc", 20, 3, 50), ("adaptatif", 10, 10, 0), ("diagnostic", 20, 20, 0), ("lecon", 0, 0, 0)])
def test_bonus_de_fin(mode, n, justes, bonus):
    assert regles.bonus_fin(mode, n, justes) == bonus


@pytest.mark.parametrize("xp, niveau", [(0, 1), (49, 1), (50, 2), (199, 2), (200, 3), (449, 3), (450, 4),
                                        (800, 5), (1240, 5), (1249, 5), (1250, 6)])
def test_niveau_floor_sqrt_xp_sur_50_plus_1(xp, niveau):
    assert regles.niveau(xp) == niveau
    assert regles.xp_du_niveau(niveau) <= xp < regles.xp_du_niveau(niveau + 1)


def test_bornes_de_niveau_de_l_exemple_du_contrat():
    assert (regles.xp_du_niveau(5), regles.xp_du_niveau(6)) == (800, 1250)


# ------------------------------------------------------------------ unités
@pytest.mark.parametrize("theta, n, couronnes", [
    (2.0, 2, 0), (None, 5, 0), (-2.0, 3, 1), (-1.5, 3, 2), (-0.51, 3, 2), (-0.5, 3, 3), (0.49, 3, 3),
    (0.5, 3, 4), (1.49, 3, 4), (1.5, 3, 5), (3.0, 10, 5)])
def test_couronnes_selon_theta_et_au_moins_3_reponses(theta, n, couronnes):
    assert regles.couronnes(theta, n) == couronnes


def test_maitrise_logistique_arrondie_et_null_sans_theta():
    assert regles.maitrise(0.0) == 50
    assert regles.maitrise(0.3) == 57                      # l'exemple du contrat
    assert regles.maitrise(None) is None


@pytest.mark.parametrize("n, couronnes, statut", [(0, 0, "a_commencer"), (2, 0, "en_cours"), (5, 3, "en_cours"),
                                                  (5, 4, "maitrisee"), (9, 5, "maitrisee")])
def test_statut_d_une_unite(n, couronnes, statut):
    assert regles.statut_unite(n, couronnes) == statut


def test_theta_eap_monte_avec_les_bonnes_reponses_et_descend_avec_les_erreurs():
    juste, faux = (1.0, 0.0, 0.25, 1.0), (1.0, 0.0, 0.25, 0.0)
    assert regles.theta_eap([]) is None
    assert regles.theta_eap([juste] * 3) > 0.5 > regles.theta_eap([juste]) > 0
    assert regles.theta_eap([faux] * 3) < -0.5
    assert regles.couronnes(regles.theta_eap([juste] * 15), 15) == 5


def test_score_estime_rasch_c_025_sur_20_questions():
    assert regles.score_estime(None) is None
    s = regles.score_estime(0.0)                           # p = 0,625 -> 20 × (3p − 1) = 17,5
    assert s == {"bareme": 18, "sur": 40, "pourcentage": 45}
    fort = regles.score_estime(3.0)
    assert fort["bareme"] > s["bareme"] and fort["sur"] == 40
    assert regles.score_estime(-4.0)["bareme"] == 0        # jamais négatif


# ------------------------------------------------------------------ série et gels
def test_serie_se_termine_aujourd_hui_ou_hier():
    assert regles.serie(jours_avant(0, 1, 2), set(), 0, J) == (3, [])
    assert regles.serie(jours_avant(1, 2), set(), 0, J) == (2, [])      # aujourd'hui pas encore actif
    assert regles.serie(jours_avant(2, 3), set(), 0, J) == (0, [])      # hier manqué, pas de gel
    assert regles.serie(set(), set(), 2, J) == (0, [])


def test_un_gel_comble_un_jour_manque_sans_compter():
    serie, a_geler = regles.serie(jours_avant(0, 2, 3), set(), 1, J)
    assert serie == 3 and a_geler == [J - timedelta(days=1)]
    # deux jours manqués et un seul gel : la série repart
    assert regles.serie(jours_avant(0, 3, 4), set(), 1, J) == (1, [])
    # deux gels pour deux jours
    assert regles.serie(jours_avant(0, 3, 4), set(), 2, J)[0] == 3
    # un jour déjà gelé relie sans consommer
    assert regles.serie(jours_avant(0, 2), jours_avant(1), 0, J) == (2, [])


def test_gel_aussi_pour_hier_quand_aujourd_hui_n_est_pas_encore_actif():
    assert regles.serie(jours_avant(2, 3), set(), 1, J) == (2, [J - timedelta(days=1)])


def test_record_de_serie():
    assert regles.plus_longue_serie(jours_avant(0, 1, 5, 6, 7, 8), set()) == 4
    assert regles.plus_longue_serie(jours_avant(0, 2), jours_avant(1)) == 2


def test_un_gel_par_semaine_au_plus_deux_en_reserve():
    lundi = date(2026, 11, 23)
    assert regles.recharger_gels(1, None, J) == (1, lundi)
    assert regles.recharger_gels(1, lundi, J) == (1, lundi)                       # même semaine
    assert regles.recharger_gels(0, lundi - timedelta(days=7), J) == (1, lundi)
    assert regles.recharger_gels(1, lundi - timedelta(days=7), J) == (2, lundi)
    assert regles.recharger_gels(2, lundi - timedelta(days=7), J) == (2, lundi)   # non cumulable au-delà de 2
    assert regles.recharger_gels(0, lundi - timedelta(days=35), J) == (2, lundi)


# ------------------------------------------------------------------ révisions, annales, classement
@pytest.mark.parametrize("boite, jours", [(1, 1), (2, 2), (3, 4), (4, 8), (5, 16)])
def test_intervalles_de_leitner(boite, jours):
    assert regles.prochaine_revision(boite, J) == J + timedelta(days=jours)


def test_sujet_d_une_cle_et_ordre_naturel():
    assert regles.sujet_de("ensa-2025-maths-q07") == "ensa-2025-maths"
    assert regles.sujet_de("ensam-2013-maths-sm-q12") == "ensam-2013-maths-sm"
    assert regles.sujet_de("m1") is None
    assert sorted(["s-q10", "s-q2", "s-q1"], key=regles.ordre_dans_sujet) == ["s-q1", "s-q2", "s-q10"]


@pytest.mark.parametrize("concours, annee, portee, minutes", [
    ("ENSA", 2025, "mathematiques", 90), ("ENSA", 2025, "physique-chimie", 90),
    ("ENSAM", 2019, "mathematiques", 120), ("ENSAM", 2019, "physique-chimie", 90),
    ("ENSAM", 2017, "physique-chimie", 90), ("ENSAM", 2013, "mathematiques", 120),
    ("ENSAM", 2013, "physique-chimie", 120)])
def test_durees_officielles(concours, annee, portee, minutes):
    assert regles.duree_officielle(concours, annee, portee) == minutes


def test_nom_affiche_jamais_l_e_mail():
    assert regles.nom_affiche("Salma", "Bennani", "salma42") == "Salma B."
    assert regles.nom_affiche("", "bennani", "salma42") == "salma42 B."
    assert regles.nom_affiche("", "", "salma@exemple.ma") == "salma"


def test_rangs_ex_aequo():
    assert regles.rangs([50, 40, 40, 10]) == [1, 2, 2, 4]
