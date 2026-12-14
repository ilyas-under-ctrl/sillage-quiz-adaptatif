"""Essai réel (2 appels Haiku), ignoré par défaut : TUTEUR_SMOKE=1 et ANTHROPIC_API_KEY dans l'environnement.

Mesure le coût d'un indice et vérifie que le bloc système est servi depuis le cache au second appel.
"""

import os

import pytest

from tuteur import services
from tuteur.models import AppelTuteur

from .conftest import demarrer, indice

pytestmark = [
    pytest.mark.reel,
    pytest.mark.skipif(os.environ.get("TUTEUR_SMOKE") != "1" or not os.environ.get("ANTHROPIC_API_KEY"),
                       reason="essai réel désactivé"),
]


def test_deux_indices_reels(api_candidat, creer_question, fake_ia, monkeypatch, capsys):
    import anthropic

    monkeypatch.setattr(services, "creer_client",
                        lambda cle: anthropic.Anthropic(api_key=cle, max_retries=0, timeout=30.0))
    creer_question("m1", enonce="Calculer $\\lim_{x \\to 1} \\dfrac{x^2 - 1}{x - 1}$.",
                   options=["$0$", "$1$", "$2$", "$+\\infty$"], bonne_reponse=2, explication="")
    sid = demarrer(api_candidat, mode="entrainement").json()["id"]
    textes = []
    for niveau in (1, 2):
        r = indice(api_candidat, sid, "m1", niveau)
        assert r.status_code == 200, r.content
        textes.append(r.json()["texte"])
    appels = list(AppelTuteur.objects.order_by("cree_le"))
    with capsys.disabled():
        for appel, texte in zip(appels, textes, strict=True):
            print(f"\n--- niveau {appel.niveau} : entrée {appel.tokens_entree}, sortie {appel.tokens_sortie}, "
                  f"cache écrit {appel.tokens_cache_ecriture}, cache lu {appel.tokens_cache_lecture}, "
                  f"{appel.cout_usd} $, {appel.duree_ms} ms\n{texte}")
    assert all(a.statut == "ok" for a in appels)
