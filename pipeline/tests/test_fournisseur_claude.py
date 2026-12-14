"""Fournisseur Claude, avec un client simulé à la frontière du SDK (aucun appel réseau).

Ce qui est protégé : le coût d'une réponse est calculé à partir de ses jetons (cache et
remise de lot compris) ; le plafond de dépense arrête l'exécution avant l'appel qui le
dépasserait ; un refus du modèle n'est jamais pris pour une réponse ; la consigne est
marquée pour le cache de prompt ; un lot envoyé puis récupéré remplit le cache de
transcription, si bien que la suite ne repaie rien.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extraire  # noqa: E402
import fournisseur_claude as fc  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "data" / "questions" / "ensa" / "ensa-2025-maths.json"


def message(texte: str, stop="end_turn", modele="claude-opus-5-5", entree=10_000, sortie=5_000, lu=0, ecrit=6_000):
    return NS(content=[NS(type="thinking", thinking=""), NS(type="text", text=texte)], stop_reason=stop,
              stop_details=NS(category="cyber") if stop == "refusal" else None, model=modele,
              usage=NS(input_tokens=entree, output_tokens=sortie, cache_read_input_tokens=lu,
                       cache_creation_input_tokens=ecrit))


class Flux:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.msg


class FauxClient:
    """Imite client.messages.stream, client.beta.messages.stream et client.messages.batches."""

    def __init__(self, reponses: list | None = None):
        self.reponses = list(reponses or [])
        self.appels: list[dict] = []
        self.lots: dict[str, list] = {}
        client = self

        class Messages:
            def stream(self, **params):
                client.appels.append(params)
                return Flux(client.reponses.pop(0))

            class batches:  # noqa: N801
                @staticmethod
                def create(requests):
                    lot_id = f"msgbatch_{len(client.lots) + 1}"
                    client.lots[lot_id] = list(requests)
                    return NS(id=lot_id)

                @staticmethod
                def retrieve(lot_id):
                    return NS(processing_status="ended", request_counts=NS(processing=0, succeeded=1))

                @staticmethod
                def results(lot_id):
                    for req in client.lots[lot_id]:
                        yield NS(custom_id=req["custom_id"],
                                 result=NS(type="succeeded", message=client.reponses.pop(0)))

        self.messages = Messages()
        self.beta = NS(messages=Messages())


def test_cout_tient_compte_du_cache_et_de_la_remise_de_lot():
    u = NS(input_tokens=1_000_000, output_tokens=1_000_000, cache_read_input_tokens=1_000_000,
           cache_creation_input_tokens=1_000_000)
    # Opus 5.5 : 4 $ entrée + 20 $ sortie + 0,20 $ lecture + 4 x 1,25 $ écriture
    assert fc.cout("claude-opus-5-5", u) == pytest.approx(4 + 20 + 0.20 + 5)
    assert fc.cout("claude-opus-5-5", u, lot=True) == pytest.approx((4 + 20 + 0.20 + 5) / 2)
    assert fc.cout("claude-haiku-5-5", u) == pytest.approx(0.10 + 0.50 + 0.01 + 0.125)


def test_appel_compte_la_depense_et_met_la_consigne_en_cache():
    client = FauxClient([message('{"fichiers": []}')])
    claude = fc.Claude("claude-opus-5-5", effort="low", budget=fc.Budget(plafond=5), client=client)
    appel = claude.generer("CONSIGNE", [("page", b"png")], "DEMANDE")
    params = client.appels[0]
    assert params["system"] == [{"type": "text", "text": "CONSIGNE", "cache_control": {"type": "ephemeral"}}]
    assert params["output_config"] == {"effort": "low"}
    assert params["fallbacks"] == "default"  # reprise côté serveur en cas de refus
    assert appel.texte == '{"fichiers": []}'  # le bloc de réflexion est ignoré
    assert appel.cout == pytest.approx(fc.cout("claude-opus-5-5", message("x").usage))
    assert claude.budget.depense == pytest.approx(appel.cout)


def test_plafond_atteint_avant_l_appel_qui_le_depasserait():
    client = FauxClient([message("{}")])
    claude = fc.Claude("claude-opus-5-5", budget=fc.Budget(plafond=0.01), client=client)
    with pytest.raises(fc.BudgetDepasse):
        claude.generer("C", [("p", b"x")] * 8, "D")
    assert client.appels == []  # rien n'a été envoyé, donc rien n'a été payé


def test_un_refus_n_est_pas_une_reponse():
    client = FauxClient([message("", stop="refusal")])
    claude = fc.Claude("claude-opus-5-5", client=client)
    with pytest.raises(fc.Refus):
        claude.generer("C", [("p", b"x")], "D")


def test_haiku_sans_parametre_de_reprise():
    client = FauxClient([message("{}", modele="claude-haiku-5-5")])
    fc.Claude("claude-haiku-5-5", client=client).generer("C", [("p", b"x")], "D")
    assert "fallbacks" not in client.appels[0]


def tache_test() -> dict:
    pages = sorted(str(p.relative_to(ROOT)).replace("\\", "/")
                   for p in (ROOT / "data" / "pages").glob("ensa-2025-image-0*/p01.png"))[:2]
    if len(pages) < 2:
        pytest.skip("pages rendues absentes (python pipeline/render_pages.py)")
    return {"id": "test-lot", "concours": "ENSA", "annee": 2025, "pages": pages, "corriges": [],
            "sources": [{"image": p, "fichier": p.split("/")[2] + ".jpg", "page": 1} for p in pages],
            "sorties": ["data/questions/ensa/ensa-2025-maths.json"], "notes": "test"}


def test_lot_envoye_puis_recupere_remplit_le_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(extraire, "TRAVAIL", tmp_path / "travail")
    monkeypatch.setattr(extraire, "PAGES_PAR_LOT", 1)
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))["questions"]
    reponse = json.dumps({"fichiers": [{"sortie": "data/questions/ensa/ensa-2025-maths.json",
                                        "sujet": {}, "questions": reference[:3]}]})
    client = FauxClient([message(reponse, entree=3000, sortie=2000), message(reponse, entree=3000, sortie=2000)])
    claude = fc.Claude("claude-opus-5-5", budget=fc.Budget(plafond=5), client=client)
    ex = extraire.Extracteur(claude)
    tache = tache_test()

    extraire.soumettre_lot(ex, [tache])
    (lot_id,) = client.lots
    assert len(client.lots[lot_id]) == 2
    assert all("fallbacks" not in r["params"] for r in client.lots[lot_id])  # refusé par l'API des lots

    extraire.recuperer_lots(ex)
    for etape, images, demande in ex.requetes_transcription(tache):
        assert ex.fichier_cache(etape, tache["id"], images, demande).exists()
    journal = [json.loads(l) for l in (tmp_path / "travail" / "journal.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(journal) == 2 and all(l["lot"] == lot_id for l in journal)
    assert journal[0]["cout_usd"] == pytest.approx(fc.cout("claude-opus-5-5", message("x", entree=3000, sortie=2000).usage, lot=True), abs=1e-5)

    # La suite en mode normal ne refait aucun appel de transcription.
    avant = len(client.appels)
    extraire.soumettre_lot(ex, [tache])
    assert len(client.lots) == 1 and len(client.appels) == avant


def test_envoi_decoupe_en_plusieurs_lots_sous_la_limite_de_taille(tmp_path, monkeypatch):
    """L'API refuse un lot de plus de 256 Mo : les requêtes sont réparties en plusieurs lots."""
    monkeypatch.setattr(extraire, "TRAVAIL", tmp_path / "travail")
    monkeypatch.setattr(extraire, "PAGES_PAR_LOT", 1)
    monkeypatch.setattr(extraire, "TAILLE_MAX_LOT", 1)  # chaque requête dépasse : un lot par requête
    reponse = json.dumps({"fichiers": [{"sortie": "data/questions/ensa/ensa-2025-maths.json", "sujet": {},
                                        "questions": json.loads(REFERENCE.read_text(encoding="utf-8"))["questions"][:2]}]})
    client = FauxClient([message(reponse), message(reponse)])
    ex = extraire.Extracteur(fc.Claude("claude-opus-5-5", budget=fc.Budget(plafond=5), client=client))
    tache = tache_test()
    extraire.soumettre_lot(ex, [tache])
    assert len(client.lots) == 2 and all(len(r) == 1 for r in client.lots.values())
    assert len(list((tmp_path / "travail" / "lots").glob("*.json"))) == 2
    extraire.recuperer_lots(ex)
    assert ex.transcription_en_cache(tache)


def test_envoi_refuse_si_l_estimation_depasse_le_plafond(tmp_path, monkeypatch):
    monkeypatch.setattr(extraire, "TRAVAIL", tmp_path / "travail")
    client = FauxClient([])
    ex = extraire.Extracteur(fc.Claude("claude-opus-5-5", budget=fc.Budget(plafond=0.001), client=client))
    with pytest.raises(fc.BudgetDepasse):
        extraire.soumettre_lot(ex, [tache_test()])
    assert client.lots == {}
