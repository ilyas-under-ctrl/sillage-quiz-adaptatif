"""Les scans des pages d'annales (droits non vérifiés) ne sont servis qu'aux validateurs.

Le validateur reçoit un lien signé et temporaire dans la file de validation ;
sans signature, avec une signature expirée, falsifiée ou émise pour une autre
page, le serveur refuse. Côté élève, aucune réponse ne contient de lien de page.
"""

import json
import time

import pytest
from django.conf import settings

from banque.pages import url_signee

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


@pytest.fixture
def scans(db):
    for nom in ("ensa-2015", "ensa-2016"):
        (settings.PAGES_DIR / nom).mkdir()
        (settings.PAGES_DIR / nom / "p01.png").write_bytes(PNG)
    (settings.FIGURES_DIR / "ensa-2015").mkdir()
    (settings.FIGURES_DIR / "ensa-2015" / "q01.png").write_bytes(PNG)


@pytest.fixture
def question_avec_page(creer_question, scans):
    return creer_question("ENSA-2015-M-01", statut="valide", source_fichier="ensa-2015.pdf", source_page=1,
                          figure="ensa-2015/q01.png", figure_page="data/pages/ensa-2015/p01.png")


def obtenir(client, url):
    r = client.get(url)
    contenu = b"".join(r.streaming_content) if getattr(r, "streaming", False) else r.content
    r.close()
    return r.status_code, contenu


def test_lien_signe_sert_la_page_sans_connexion(api, scans):
    statut, contenu = obtenir(api, url_signee("ensa-2015/p01.png"))
    assert (statut, contenu) == (200, PNG)


def test_reponse_de_page_non_mise_en_cache(api, scans):
    r = api.get(url_signee("ensa-2015/p01.png"))
    r.close()
    assert "no-store" in r["Cache-Control"]


@pytest.mark.parametrize("suffixe", ["", "?s=", "?s=nimporte:quoi"])
def test_sans_signature_valide_403(api, scans, suffixe):
    statut, contenu = obtenir(api, "/media/pages/ensa-2015/p01.png" + suffixe)
    assert statut == 403
    assert PNG not in contenu


def test_signature_falsifiee_403(api, scans):
    url = url_signee("ensa-2015/p01.png")
    base, jeton = url.split("?s=")
    dernier = jeton[-1]
    falsifie = jeton[:-1] + ("A" if dernier != "A" else "B")
    assert obtenir(api, f"{base}?s={falsifie}")[0] == 403
    assert obtenir(api, url)[0] == 200                               # contrôle : l'original passe


def test_signature_d_une_autre_page_403(api, scans):
    jeton = url_signee("ensa-2015/p01.png").split("?s=")[1]
    assert obtenir(api, f"/media/pages/ensa-2016/p01.png?s={jeton}")[0] == 403
    assert obtenir(api, url_signee("ensa-2016/p01.png"))[0] == 200   # contrôle


def test_signature_expiree_403(api, scans, monkeypatch, settings):
    settings.PAGES_LIEN_DUREE = 60
    maintenant = time.time()
    monkeypatch.setattr("django.core.signing.time.time", lambda: maintenant - 120)
    url = url_signee("ensa-2015/p01.png")                            # émis il y a deux minutes
    monkeypatch.setattr("django.core.signing.time.time", lambda: maintenant)
    assert obtenir(api, url)[0] == 403
    assert obtenir(api, url_signee("ensa-2015/p01.png"))[0] == 200   # contrôle : lien frais


def test_validateur_recoit_un_lien_signe_qui_fonctionne(api_validateur, api, question_avec_page):
    r = api_validateur.get(f"/api/validation/questions/{question_avec_page.cle}/")
    assert r.status_code == 200
    page_url = r.json()["page_url"]
    assert page_url.startswith("/media/pages/ensa-2015/p01.png?s=")
    assert obtenir(api, page_url) == (200, PNG)                      # chargé par <img>, sans jeton JWT


def test_page_issue_de_la_source_quand_pas_de_figure(api_validateur, api, creer_question, scans):
    creer_question("ENSA-2015-M-02", source_fichier="ensa-2015.pdf", source_page=1)
    page_url = api_validateur.get("/api/validation/questions/ENSA-2015-M-02/").json()["page_url"]
    assert obtenir(api, page_url) == (200, PNG)


def test_figure_page_hors_du_dossier_des_pages_ignoree(api_validateur, creer_question, scans):
    creer_question("ENSA-2015-M-03", figure_page="data/autre/p01.png")
    assert api_validateur.get("/api/validation/questions/ENSA-2015-M-03/").json()["page_url"] is None


def test_eleve_ne_voit_jamais_de_lien_de_page(api_candidat, question_avec_page):
    cle = question_avec_page.cle
    reponses = [
        api_candidat.get("/api/questions/"),
        api_candidat.get(f"/api/questions/{cle}/"),
        api_candidat.post(f"/api/questions/{cle}/essayer/", {"reponse": "1"}, format="json"),
    ]
    for r in reponses:
        assert r.status_code == 200, r.content
        texte = json.dumps(r.json())
        assert "/media/pages" not in texte and "page_url" not in texte
        assert "figure_page" not in texte and "source_fichier" not in texte
        assert "/media/figures/ensa-2015/q01.png" in texte          # contrôle : la figure, elle, est là
    assert api_candidat.get(f"/api/validation/questions/{cle}/").status_code == 403
    assert api_candidat.get("/api/validation/file/").status_code == 403
