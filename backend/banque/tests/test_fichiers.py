"""Service des images : /media/figures et /media/pages ne doivent rien servir hors de leur dossier.

/media/figures est public ; /media/pages n'accepte que des liens signés (voir
test_pages_signees.py). Une traversée de chemin exposerait n'importe quel
fichier du serveur, même avec une signature valide : les cas de traversée sur
/media/pages sont donc signés pour atteindre la vérification du chemin. Chaque
refus est accompagné d'un cas valide pour qu'un refus universel ne passe pas.
"""

from urllib.parse import unquote

import pytest
from django.conf import settings

from banque.pages import url_signee

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


@pytest.fixture
def fichiers(db):
    data = settings.DATA_DIR
    (settings.FIGURES_DIR / "ensa-2024").mkdir()
    (settings.FIGURES_DIR / "ensa-2024" / "q01.png").write_bytes(PNG)
    (settings.PAGES_DIR / "sujet").mkdir()
    (settings.PAGES_DIR / "sujet" / "p01.png").write_bytes(PNG)
    (settings.FIGURES_DIR / "notes.txt").write_text("pas une image")
    (data / "secret.png").write_bytes(PNG)                       # à côté des dossiers servis
    (data.parent / "hors-data.png").write_bytes(PNG)
    (data / "figures_privees").mkdir()                           # même préfixe que « figures »
    (data / "figures_privees" / "x.png").write_bytes(PNG)
    return data


def obtenir(client, url):
    r = client.get(url)
    contenu = b"".join(r.streaming_content) if getattr(r, "streaming", False) else r.content
    r.close()                                                    # libère le fichier (Windows)
    return r.status_code, contenu


def signee(url: str) -> str:
    """Signe le chemin tel que Django le recevra (décodé), traversée comprise."""
    return url_signee(unquote(url.removeprefix("/media/pages/")))


def test_figure_publique_et_page_signee_servies_sans_connexion(api, fichiers):
    assert obtenir(api, "/media/figures/ensa-2024/q01.png") == (200, PNG)
    assert obtenir(api, signee("/media/pages/sujet/p01.png")) == (200, PNG)


@pytest.mark.parametrize("url", [
    "/media/figures/../secret.png",
    "/media/figures/..%2Fsecret.png",
    "/media/figures/%2e%2e/secret.png",
    "/media/figures/ensa-2024/../../secret.png",
    "/media/figures/../../hors-data.png",
    "/media/figures/../figures_privees/x.png",
    "/media/figures/../pages/sujet/p01.png",
    "/media/figures/..\\secret.png",
    "/media/pages/../secret.png",
    "/media/pages/%2e%2e/%2e%2e/hors-data.png",
    "/media/pages/../figures/ensa-2024/q01.png",
])
def test_traversee_de_chemin_404(api, fichiers, url):
    if url.startswith("/media/pages/"):
        url = signee(url)
    statut, contenu = obtenir(api, url)
    assert statut == 404
    assert PNG not in contenu


def test_chemin_absolu_404(api, fichiers):
    absolu = str((fichiers / "secret.png").resolve()).replace("\\", "/")
    assert obtenir(api, f"/media/figures/{absolu}")[0] == 404


@pytest.mark.parametrize("url", ["/media/figures/notes.txt", "/media/figures/absente.png", "/media/figures/ensa-2024"])
def test_seuls_les_png_existants_sont_servis(api, fichiers, url):
    assert obtenir(api, url)[0] == 404
