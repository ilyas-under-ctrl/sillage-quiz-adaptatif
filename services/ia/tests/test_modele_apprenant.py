"""Modèle d'apprenant persistant (app/modele_apprenant.py), politique avec a priori et contrat d'API.

Ce qui est protégé : sans historique, l'état est l'a priori ; un chapitre sans
réponse hérite du niveau global ; sans dérive, l'ordre des réponses ne compte
pas, avec dérive les réponses récentes pèsent plus ; « je ne sais pas » compte
comme une erreur ; la politique d'entraînement sans a priori est inchangée et,
avec, vise d'emblée le chapitre faible ; /selection accepte un a_priori
facultatif, l'utilise pour l'entraînement et l'ignore pour les mesures
(adaptatif, diagnostic) ; /apprenant/etat renvoie un bloc a_priori réutilisable.
Références numériques : intégration directe du modèle hiérarchique (le global
« sans k » exclut bien les réponses du chapitre k) et filtre indépendant sur une
grille ±20 plus fine (pas de troncature pour un élève extrême).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import main
from app.modele_apprenant import Apprenant, Reglages, etat
from app.politiques import mastery_with_prior, select_training_multi
from app.similarite import Index
from irt_engine import ItemBank, probability, select_training

ITEMS = {f"a{i}": (1.0, 0.0, 0.25, "A") for i in range(30)} | {f"b{i}": (1.0, 0.0, 0.25, "B") for i in range(30)}
ITEMS |= {"c0": (1.0, 0.0, 0.25, "C")}


def histoire(prefixe, notes, jour):
    return [(f"{prefixe}{i}", n, jour) for i, n in enumerate(notes)]


# ------------------------------------------------------------------ références numériques
def eleve_extreme(theta, n, chapitres="AB", graine=0, pas_jour=0.25):
    """n réponses 3PL tirées pour un élève de niveau theta, chapitres en alternance."""
    rng = np.random.default_rng(graine)
    items, h = {}, []
    for k in range(n):
        b = rng.normal(0.0, 1.0)
        items[f"i{k}"] = (1.0, b, 0.2, chapitres[k % len(chapitres)])
        p = 0.2 + 0.8 / (1.0 + np.exp(-(theta - b)))
        h.append((f"i{k}", float(rng.random() < p), k * pas_jour))
    return items, h


def _pdf(x, m, s):
    return np.exp(-0.5 * ((x - m) / s) ** 2)


def test_statique_egale_l_integration_directe_du_modele_hierarchique():
    """q = 0 : p(G, theta_A, theta_B | y) ∝ N(G) N(theta_A ; G, tau²) N(theta_B ; G, tau²) L_A L_B, intégré sur grille."""
    tau = 1.3
    r = Reglages(tau=tau, q_jour=0.0, q_reponse=0.0)
    for theta, n in ((0.0, 30), (2.8, 80), (-2.8, 80)):
        items, h = eleve_extreme(theta, n, graine=int(10 * theta) + n)
        e = etat(items, h, None, r)
        g = np.linspace(-15.0, 15.0, 601)
        log_l = {ch: np.zeros_like(g) for ch in "AB"}
        for cle, y, _ in h:
            a, b, c, ch = items[cle]
            p = probability(g, a, b, c)
            log_l[ch] += np.log(p) if y else np.log1p(-p)
        lik = {ch: np.exp(v - v.max()) for ch, v in log_l.items()}
        noyau = _pdf(g[None, :], g[:, None], tau)                   # [G, theta]
        m_b = noyau @ lik["B"]                                      # ∫ N(theta_B ; G, tau²) L_B
        joint = _pdf(g, 0.0, 1.0)[:, None] * m_b[:, None] * noyau * lik["A"][None, :]   # [G, theta_A]
        joint /= joint.sum()
        p_g, p_a = joint.sum(1), joint.sum(0)
        m_g, m_a = (p_g * g).sum(), (p_a * g).sum()
        sd_a = np.sqrt((p_a * (g - m_a) ** 2).sum())
        assert e["globale"]["theta"] == pytest.approx(m_g, abs=2e-3)
        assert e["chapitres"]["A"]["theta"] == pytest.approx(m_a, abs=2e-3)
        assert e["chapitres"]["A"]["sd"] == pytest.approx(sd_a, rel=1e-2)


def _filtre_reference(items, h, maintenant, r, g):
    """Implémentation indépendante (matrices denses, grille large) du modèle dynamique."""
    def lisser_vraisemblance(f, v):
        if v <= 0:
            return f
        k = _pdf(g[:, None], g[None, :], np.sqrt(v))
        return (k @ f) / k.sum(1)                                   # moyenne locale, bords loin de la masse

    lam, derniere = {}, {}
    for cle, y, t in sorted(h, key=lambda l: l[2]):
        a, b, c, ch = items[cle]
        f = lam.get(ch, np.ones_like(g))
        if ch in lam:
            f = lisser_vraisemblance(f, r.q_jour * (t - derniere[ch]) + r.q_reponse)
        p = probability(g, a, b, c)
        f = f * (p if y else 1 - p)
        lam[ch], derniere[ch] = f / f.max(), t
    actuel = {ch: lisser_vraisemblance(f, r.q_jour * (maintenant - derniere[ch]) + r.q_reponse) for ch, f in lam.items()}
    k_tau = _pdf(g[:, None], g[None, :], r.tau)
    m = {ch: k_tau @ f for ch, f in actuel.items()}
    p_g = _pdf(g, 0.0, 1.0) * np.prod(list(m.values()), axis=0)
    p_g_sans_a = _pdf(g, 0.0, 1.0) * np.prod([v for ch, v in m.items() if ch != "A"], axis=0)
    post_a = actuel["A"] * (k_tau.T @ (p_g_sans_a / p_g_sans_a.sum()))
    p_g, post_a = p_g / p_g.sum(), post_a / post_a.sum()
    return (p_g * g).sum(), (post_a * g).sum()


@pytest.mark.parametrize("theta", [2.0, 3.0, -3.0])
def test_dynamique_egale_un_filtre_de_reference_sur_une_grille_plus_large(theta):
    """Pas de troncature : un élève extrême (100 réponses, réglages par défaut) comme sur ±20, pas 0,05."""
    r = Reglages(tau=1.3, q_jour=0.1, q_reponse=0.64)
    items, h = eleve_extreme(theta, 100, chapitres="ABCD", graine=3)
    e = etat(items, h, 30.0, r)
    m_g, m_a = _filtre_reference(items, h, 30.0, r, np.linspace(-20.0, 20.0, 801))
    assert e["globale"]["theta"] == pytest.approx(m_g, abs=2e-3)
    assert e["chapitres"]["A"]["theta"] == pytest.approx(m_a, abs=2e-3)


# ------------------------------------------------------------------ mathématiques de l'état
def test_sans_historique_l_etat_est_l_a_priori():
    e = etat(ITEMS, [], reglages=Reglages(tau=0.5, q_jour=0.01, q_reponse=0.01))
    assert e["globale"]["theta"] == pytest.approx(0.0, abs=1e-6)
    assert e["globale"]["sd"] == pytest.approx(1.0, abs=1e-3)
    assert set(e["chapitres"]) == {"A", "B", "C"}
    for v in e["chapitres"].values():
        assert v["theta"] == pytest.approx(0.0, abs=1e-6)
        assert v["sd"] == pytest.approx(np.sqrt(1 + 0.5**2), abs=1e-3)
        assert v["n"] == 0 and v["derniere"] is None


def test_un_chapitre_sans_reponse_herite_du_global():
    h = histoire("a", [1] * 12, 0.0) + histoire("b", [1, 1, 1, 0, 1, 1, 1, 1], 1.0)
    e = etat(ITEMS, h, maintenant=2.0, reglages=Reglages(tau=0.5, q_jour=0.0, q_reponse=0.0))
    g, c = e["globale"], e["chapitres"]["C"]
    assert g["theta"] > 0.5                                     # bon élève
    assert c["theta"] == pytest.approx(g["theta"], abs=1e-3)    # hérite du global (à la grille près)...
    assert c["sd"] > g["sd"]                                    # ...avec l'incertitude du chapitre
    assert c["n"] == 0


def test_resserrement_vers_le_global():
    """Une seule erreur dans B ne fait pas d'un bon élève un élève faible en B."""
    h = histoire("a", [1] * 20, 0.0) + [("b0", 0, 0.0)]
    r = Reglages(tau=0.5, q_jour=0.0, q_reponse=0.0)
    e = etat(ITEMS, h, reglages=r)
    statique_b = etat({"b0": ITEMS["b0"]}, [("b0", 0, 0.0)], reglages=r)["chapitres"]["B"]["theta"]
    assert e["chapitres"]["B"]["theta"] > statique_b + 0.5


def test_sans_derive_l_ordre_ne_compte_pas_avec_derive_le_recent_pese_plus():
    vieux_faux = histoire("a", [0] * 10, 0.0) + [(f"a{10 + i}", 1, 60.0) for i in range(10)]
    vieux_justes = histoire("a", [1] * 10, 0.0) + [(f"a{10 + i}", 0, 60.0) for i in range(10)]

    fixe = Reglages(tau=0.5, q_jour=0.0, q_reponse=0.0)
    t1 = etat(ITEMS, vieux_faux, 61.0, fixe)["chapitres"]["A"]["theta"]
    t2 = etat(ITEMS, vieux_justes, 61.0, fixe)["chapitres"]["A"]["theta"]
    assert t1 == pytest.approx(t2, abs=1e-6)

    for dynamique in (Reglages(tau=0.5, q_jour=0.01, q_reponse=0.0), Reglages(tau=0.5, q_jour=0.0, q_reponse=0.02)):
        t1 = etat(ITEMS, vieux_faux, 61.0, dynamique)["chapitres"]["A"]["theta"]
        t2 = etat(ITEMS, vieux_justes, 61.0, dynamique)["chapitres"]["A"]["theta"]
        assert t1 > t2 + 0.3                                    # les réussites récentes l'emportent


def test_l_incertitude_d_un_chapitre_croit_avec_le_temps_si_q_jour_positif():
    h = histoire("a", [1, 0, 1, 1, 0, 1], 0.0)
    r = Reglages(tau=0.5, q_jour=0.01, q_reponse=0.0)
    sd_tot = etat(ITEMS, h, 1.0, r)["chapitres"]["A"]["sd"]
    sd_tard = etat(ITEMS, h, 90.0, r)["chapitres"]["A"]["sd"]
    assert sd_tard > sd_tot
    sans = Reglages(tau=0.5, q_jour=0.0, q_reponse=0.0)
    assert etat(ITEMS, h, 90.0, sans)["chapitres"]["A"]["sd"] == pytest.approx(
        etat(ITEMS, h, 1.0, sans)["chapitres"]["A"]["sd"])


def test_je_ne_sais_pas_compte_comme_une_erreur_et_l_historique_est_trie():
    avec_none = [("a0", 1, 2.0), ("a1", None, 0.0), ("a2", 1, 1.0)]
    avec_zero = [("a1", 0, 0.0), ("a2", 1, 1.0), ("a0", 1, 2.0)]
    r = Reglages(tau=0.5, q_jour=0.02, q_reponse=0.0)
    assert etat(ITEMS, avec_none, 3.0, r)["chapitres"] == etat(ITEMS, avec_zero, 3.0, r)["chapitres"]


def test_cle_inconnue_ignoree_et_comptee():
    e = etat(ITEMS, [("a0", 1, 0.0), ("inconnue", 0, 0.0)])
    assert e["ignorees"] == 1 and e["globale"]["n"] == 1


def test_les_dates_sont_acceptees_et_un_datetime_naif_est_lu_en_utc():
    t0 = datetime(2026, 11, 1, 10, tzinfo=timezone.utc)
    h_dt = [("a0", 1, t0), ("a1", 0, t0.replace(tzinfo=None) + timedelta(days=3))]
    h_j = [("a0", 1, t0.timestamp() / 86400), ("a1", 0, t0.timestamp() / 86400 + 3)]
    r = Reglages(tau=0.5, q_jour=0.01, q_reponse=0.0)
    assert etat(ITEMS, h_dt, t0 + timedelta(days=10), r)["chapitres"] == etat(
        ITEMS, h_j, t0.timestamp() / 86400 + 10, r)["chapitres"]


def test_la_prediction_suit_le_niveau():
    apprenant = Apprenant(["A"], Reglages(tau=0.5, q_jour=0.0, q_reponse=0.0))
    avant = apprenant.predire(1.0, 0.0, 0.25, "A", 0.0)
    for _ in range(5):
        apprenant.observer(1.0, 0.0, 0.25, "A", 1, 0.0)
    assert apprenant.predire(1.0, 0.0, 0.25, "A", 0.0) > avant > 0.25


# ------------------------------------------------------------------ politique avec a priori
def banque_politique():
    b = np.tile(np.linspace(-1.5, 1.5, 6), 4)
    chapter = np.repeat(np.arange(4), 6)
    return ItemBank(a=np.ones(24), b=b, c=np.full(24, 0.25), chapter=chapter)


def test_sans_a_priori_la_politique_est_inchangee_et_un_chapitre_equivaut_a_select_training():
    bank = banque_politique()
    asked, resp = [0, 7], [1.0, 0.0]
    for graine in range(10):
        a = select_training_multi(bank, asked, resp, 0.2, np.random.default_rng(graine), chapter_prior=None)
        b = select_training_multi(bank, asked, resp, 0.2, np.random.default_rng(graine))
        assert a == b
        c = select_training_multi(bank, asked, resp, 0.2, np.random.default_rng(graine), n_chapters=1)
        d = select_training(bank, asked, resp, 0.2, np.random.default_rng(graine))
        assert c == d


def test_avec_a_priori_la_politique_vise_d_emblee_le_chapitre_faible():
    bank = banque_politique()
    prior = {0: (0.8, 0.3), 1: (0.6, 0.3), 2: (-1.2, 0.3), 3: (0.9, 0.3)}
    for graine in range(10):
        choix = select_training_multi(bank, [], [], 0.0, np.random.default_rng(graine), n_chapters=1,
                                      chapter_prior=prior)
        assert bank.chapter[choix] == 2
        # sans a priori, à la 1re question, tous les chapitres sont à égalité : le chapitre 0 l'emporte
        froid = select_training_multi(bank, [], [], 0.0, np.random.default_rng(graine), n_chapters=1)
        assert bank.chapter[froid] == 0


def test_les_reponses_de_la_session_deplacent_un_chapitre_qui_a_un_a_priori():
    """Chapitre 0 faible a priori mais réussi en session, chapitre 1 fort a priori mais raté : ils s'inversent."""
    bank = banque_politique()
    prior = {0: (-0.3, 0.6), 1: (0.3, 0.6), 2: (2.0, 0.3), 3: (2.0, 0.3)}
    asked = [0, 1, 2, 3, 4, 6, 7, 8, 9, 10]
    resp = [1.0] * 5 + [0.0] * 5
    niveau = mastery_with_prior(bank, asked, resp, 0.0, prior)
    assert niveau[0] > -0.3 + 0.2 and niveau[1] < 0.3 - 0.2
    assert niveau[2] == pytest.approx(2.0, abs=1e-6)               # sans réponse : son a priori
    for graine in range(5):
        avant = select_training_multi(bank, [], [], 0.0, np.random.default_rng(graine), n_chapters=1,
                                      chapter_prior=prior)
        apres = select_training_multi(bank, asked, resp, 0.0, np.random.default_rng(graine), n_chapters=1,
                                      chapter_prior=prior)
        assert bank.chapter[avant] == 0 and bank.chapter[apres] == 1


# ------------------------------------------------------------------ contrat d'API
BANQUE = [{"cle": f"m{ch}{i}", "matiere": "mathematiques", "chapitre": f"M0{ch}", "a": 1.0, "b": b, "c": 0.25}
          for ch in range(1, 4) for i, b in enumerate(np.linspace(-1.5, 1.5, 6).round(2).tolist())]
BANQUE.append({"cle": "p0", "matiere": "physique", "chapitre": "P01", "a": 1.0, "b": 0.0, "c": 0.25})
CANDIDATS = [it["cle"] for it in BANQUE if it["matiere"] == "mathematiques"]
A_PRIORI = {"theta": 0.7, "se": 0.3,
            "chapitres": {"M01": {"theta": 0.9, "sd": 0.3}, "M02": {"theta": -1.3, "sd": 0.3},
                          "M03": {"theta": 0.8, "sd": 0.3}}}


@pytest.fixture
def client(monkeypatch, tmp_path):
    from app import stockage

    monkeypatch.setattr(stockage, "CHEMIN", tmp_path / "ia.sqlite3")
    main._items.clear()
    monkeypatch.setattr(main, "_index", Index())
    c = TestClient(main.app)
    assert c.post("/banque/synchroniser", json={"items": BANQUE}).status_code == 200
    yield c
    main._items.clear()


def choisir(client, politique, a_priori=None, deja=(), reponses=(), graine=0):
    main._rng = np.random.default_rng(graine)
    corps = {"politique": politique, "session_ref": "s", "deja_posees": list(deja), "reponses": list(reponses),
             "candidats": CANDIDATS}
    if a_priori is not None:
        corps["a_priori"] = a_priori
    r = client.post("/selection", json=corps)
    assert r.status_code == 200, r.text
    return r.json()


def derniere_decision():
    from app import stockage

    return stockage.decisions(1)[0]["details"]


@pytest.mark.parametrize("politique", ["adaptatif", "diagnostic"])
def test_les_politiques_de_mesure_ignorent_l_a_priori(client, politique):
    deja, reponses = ["m10", "m25"], [1.0, 0.0]
    for graine in range(5):
        sans = choisir(client, politique, None, deja, reponses, graine)
        assert "a_priori" not in derniere_decision()
        avec = choisir(client, politique, A_PRIORI, deja, reponses, graine)
        assert derniere_decision()["a_priori"] == "ignore"
        for champ in ("cle", "termine", "theta", "se", "confiance"):
            assert sans[champ] == avec[champ]


@pytest.mark.parametrize("politique", ["entrainement", "entrainement_multi", "entrainement_chapitre"])
def test_l_entrainement_utilise_l_a_priori(client, politique):
    sans = choisir(client, politique)
    avec = choisir(client, politique, A_PRIORI)
    details = derniere_decision()
    assert details["a_priori"] == "utilise" and details["a_priori_chapitres"] == 3
    assert sans["theta"] == pytest.approx(0.0, abs=1e-6) and sans["se"] == pytest.approx(1.0, abs=1e-3)
    assert avec["theta"] == pytest.approx(0.7, abs=0.05) and avec["se"] < 0.35   # a priori global
    if politique == "entrainement_chapitre":
        for graine in range(5):
            assert choisir(client, politique, A_PRIORI, graine=graine)["cle"].startswith("m2")   # M02, le faible


@pytest.mark.parametrize("politique", ["entrainement", "entrainement_multi", "entrainement_chapitre"])
def test_la_question_choisie_vient_du_chapitre_faible_a_priori(client, politique):
    """Quatre chapitres, le faible en M03 : une permutation des codes ou un a priori ignoré change la clé."""
    banque = [{"cle": f"k{ch}{i}", "matiere": "mathematiques", "chapitre": f"M0{ch}", "a": 1.0, "b": b, "c": 0.25}
              for ch in range(1, 5) for i, b in enumerate(np.linspace(-1.5, 1.5, 6).round(2).tolist())]
    assert client.post("/banque/synchroniser", json={"items": banque}).status_code == 200
    candidats = [it["cle"] for it in banque]
    a_priori = {"theta": 2.0, "se": 0.5, "chapitres": {"M01": {"theta": 4.0, "sd": 0.3}, "M02": {"theta": 4.0, "sd": 0.3},
                                                     "M03": {"theta": -0.8, "sd": 0.3}, "M04": {"theta": 4.0, "sd": 0.3}}}
    froides = set()
    for graine in range(8):
        main._rng = np.random.default_rng(graine)
        avec = client.post("/selection", json={"politique": politique, "candidats": candidats, "a_priori": a_priori})
        assert avec.status_code == 200 and avec.json()["cle"].startswith("k3"), avec.text
        main._rng = np.random.default_rng(graine)
        froides.add(client.post("/selection", json={"politique": politique, "candidats": candidats}).json()["cle"][:2])
    assert froides != {"k3"}                                         # à froid, rien ne désigne M03


def test_a_priori_facultatif_et_valide(client):
    assert choisir(client, "entrainement")["cle"] in CANDIDATS            # ancien appelant, inchangé
    mauvais = {**A_PRIORI, "se": 0.0}
    r = client.post("/selection", json={"politique": "entrainement", "candidats": CANDIDATS, "a_priori": mauvais})
    assert r.status_code == 422
    partiel = {"theta": 0.2, "se": 0.5}                                    # sans chapitres : accepté
    assert client.post("/selection", json={"politique": "entrainement", "candidats": CANDIDATS,
                                           "a_priori": partiel}).status_code == 200


def test_apprenant_etat_contrat(client):
    t0 = datetime(2026, 11, 1, 9, tzinfo=timezone.utc)
    historique = ([{"cle": f"m1{i}", "note": 1, "horodatage": (t0 + timedelta(minutes=i)).isoformat()}
                   for i in range(6)]
                  + [{"cle": f"m2{i}", "note": None if i == 0 else 0,
                      "horodatage": (t0 + timedelta(days=2, minutes=i)).isoformat()} for i in range(6)]
                  + [{"cle": "p0", "note": 1, "horodatage": t0.isoformat()},
                     {"cle": "disparue", "note": 1, "horodatage": t0.isoformat()}])
    maintenant = (t0 + timedelta(days=5)).isoformat()
    r = client.post("/apprenant/etat", json={"historique": historique, "maintenant": maintenant,
                                              "matiere": "mathematiques"})
    assert r.status_code == 200, r.text
    e = r.json()
    assert set(e) == {"globale", "chapitres", "a_priori", "ignorees", "maintenant", "reglages"}
    assert set(e["chapitres"]) == {"M01", "M02", "M03"}                    # physique filtrée
    assert e["ignorees"] == 1 and e["globale"]["n"] == 12
    assert e["chapitres"]["M01"]["theta"] > e["chapitres"]["M03"]["theta"] > e["chapitres"]["M02"]["theta"]
    assert e["chapitres"]["M03"]["n"] == 0 and e["chapitres"]["M03"]["derniere"] is None
    assert e["chapitres"]["M02"]["derniere"].startswith("2026-11-03T09:05")
    assert e["a_priori"]["theta"] == e["globale"]["theta"] and e["a_priori"]["se"] == e["globale"]["sd"]
    assert e["a_priori"]["chapitres"]["M02"] == {"theta": e["chapitres"]["M02"]["theta"],
                                                 "sd": e["chapitres"]["M02"]["sd"]}
    # le bloc a_priori se renvoie tel quel à /selection
    d = choisir(client, "entrainement_chapitre", e["a_priori"])
    assert d["cle"].startswith("m2")


def test_apprenant_etat_sans_historique(client):
    e = client.post("/apprenant/etat", json={"historique": [], "matiere": "mathematiques"}).json()
    assert e["globale"] == {"theta": 0.0, "sd": 1.0, "n": 0}
    assert all(v["n"] == 0 for v in e["chapitres"].values())
    assert client.post("/apprenant/etat", json={"historique": [{"cle": "m10", "note": 2,
                                                                 "horodatage": "2026-11-01T00:00:00Z"}]}).status_code == 422
