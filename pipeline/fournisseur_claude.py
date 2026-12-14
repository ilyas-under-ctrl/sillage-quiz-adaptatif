"""Transcription avec Claude (SDK officiel anthropic) : coût maîtrisé.

Trois leviers d'économie, tous automatiques :

1. cache de prompt : la consigne d'extraction et la liste des chapitres sont
   identiques à chaque appel ; elles sont marquées « cache_control » et relues
   au prix d'une lecture de cache ;
2. lots (Message Batches API) : -50 % sur tous les jetons, résultats sous 24 h
   (le plus souvent en moins d'une heure) ; utilisé pour la transcription en masse ;
3. plafond de dépense : chaque réponse est convertie en dollars à partir de ses
   jetons ; l'extraction s'arrête avant de dépasser le budget fixé.

La clé est lue dans ANTHROPIC_API_KEY (fichier .env de la racine, non versionné).
"""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import anthropic

from fournisseurs import Appel, Fournisseur

# Prix en dollars par million de jetons : (entrée, sortie, lecture de cache).
# Source : tarifs publiés par Anthropic (première partie), novembre 2026.
# Écriture de cache (TTL 5 min) : 1,25 x le prix d'entrée.
PRIX = {
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-fable-5-2": (8.00, 40.00, 0.20),
}
ECRITURE_CACHE = 1.25
REMISE_LOT = 0.5
# Modèles qui acceptent la reprise côté serveur en cas de refus (« fallbacks »).
AVEC_REPRISE = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"}
MAX_TOKENS = 64000


class BudgetDepasse(RuntimeError):
    pass


class Refus(RuntimeError):
    pass


def cout(modele: str, usage, lot: bool = False) -> float:
    """Coût en dollars d'une réponse, d'après son objet usage."""
    entree, sortie, lecture = PRIX.get(modele, max(PRIX.values()))
    total = (
        (usage.input_tokens or 0) * entree
        + (getattr(usage, "cache_creation_input_tokens", 0) or 0) * entree * ECRITURE_CACHE
        + (getattr(usage, "cache_read_input_tokens", 0) or 0) * lecture
        + (usage.output_tokens or 0) * sortie
    ) / 1_000_000
    return total * (REMISE_LOT if lot else 1.0)


SORTIE_PAR_PAGE = 6500  # mesuré sur le jeu de référence (Opus 5.5, réflexion comprise)


def estimation(modele: str, nb_images: int, lot: bool = False, sortie_attendue: int | None = None) -> float:
    """Coût probable d'un appel (avant de l'envoyer), pour le contrôle du budget.

    Une page d'environ 1400 x 2000 pixels est réduite par l'API à ~1,15 Mpx, soit
    ~1600 jetons ; la consigne (~6000 jetons) est comptée comme une écriture de cache ;
    la sortie suit la mesure faite sur le jeu de référence (~6500 jetons par page).
    """
    if sortie_attendue is None:
        sortie_attendue = 2000 + SORTIE_PAR_PAGE * max(nb_images, 1)
    entree, sortie, _ = PRIX.get(modele, max(PRIX.values()))
    jetons_entree = nb_images * 1600 + 2000
    total = (jetons_entree * entree + 6000 * entree * ECRITURE_CACHE + sortie_attendue * sortie) / 1_000_000
    return total * (REMISE_LOT if lot else 1.0)


@dataclass
class Budget:
    """Plafond de dépense en dollars, partagé par tous les appels d'une exécution."""

    plafond: float
    depense: float = 0.0
    details: list = field(default_factory=list)

    def autoriser(self, prevu: float) -> None:
        if self.depense + prevu > self.plafond:
            raise BudgetDepasse(
                f"budget atteint : {self.depense:.2f} $ dépensés, appel suivant estimé à {prevu:.2f} $, "
                f"plafond {self.plafond:.2f} $ (--budget pour l'augmenter)")

    def ajouter(self, montant: float) -> None:
        self.depense += montant


def systeme(consigne: str) -> list[dict]:
    """Consigne en un bloc mis en cache : identique pour tous les appels."""
    return [{"type": "text", "text": consigne, "cache_control": {"type": "ephemeral"}}]


def contenu(images: list[tuple[str, bytes]], demande: str) -> list[dict]:
    blocs: list[dict] = []
    for legende, octets in images:
        blocs.append({"type": "text", "text": legende})
        blocs.append({"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                  "data": base64.standard_b64encode(octets).decode("ascii")}})
    blocs.append({"type": "text", "text": demande})
    return blocs


def texte_de(message) -> str:
    """Le texte de la réponse (les blocs de réflexion sont ignorés)."""
    return "".join(b.text for b in message.content if getattr(b, "type", "") == "text")


class Claude(Fournisseur):
    nom = "claude"

    def __init__(self, modele: str, effort: str = "medium", budget: Budget | None = None, client=None):
        super().__init__(modele)
        self.effort = effort
        self.budget = budget or Budget(plafond=float("inf"))
        self.client = client or anthropic.Anthropic()

    def parametres(self, consigne: str, images: list[tuple[str, bytes]], demande: str) -> dict:
        return {
            "model": self.modele,
            "max_tokens": MAX_TOKENS,
            "system": systeme(consigne),
            "output_config": {"effort": self.effort},
            "messages": [{"role": "user", "content": contenu(images, demande)}],
        }

    def generer(self, consigne, images, demande) -> Appel:
        self.budget.autoriser(estimation(self.modele, len(images)))
        params = self.parametres(consigne, images, demande)
        debut = time.time()
        if self.modele in AVEC_REPRISE:
            # Reprise côté serveur si le modèle refuse (rare pour une transcription d'annale).
            flux = self.client.beta.messages.stream(**params, betas=["server-side-fallback-2026-07-01"],
                                                     fallbacks="default")
        else:
            flux = self.client.messages.stream(**params)
        with flux as s:
            message = s.get_final_message()
        if message.stop_reason == "refusal":
            raise Refus(f"refus du modèle ({getattr(message.stop_details, 'category', None)})")
        montant = cout(message.model, message.usage)
        self.budget.ajouter(montant)
        u = message.usage
        return Appel(texte_de(message), u.input_tokens, u.output_tokens, time.time() - debut,
                     tronque=message.stop_reason == "max_tokens", cout=montant, modele_reel=message.model,
                     cache_lu=getattr(u, "cache_read_input_tokens", 0) or 0,
                     cache_ecrit=getattr(u, "cache_creation_input_tokens", 0) or 0)

    # ----------------------------------------------------------- lots (-50 %)
    def soumettre_lot(self, requetes: list[tuple[str, str, list[tuple[str, bytes]], str]]) -> str:
        """requetes : (custom_id, consigne, images, demande). Renvoie l'identifiant du lot."""
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request

        lot = self.client.messages.batches.create(requests=[
            Request(custom_id=cid, params=MessageCreateParamsNonStreaming(**self.parametres(consigne, images, demande)))
            for cid, consigne, images, demande in requetes
        ])
        return lot.id

    def etat_lot(self, lot_id: str):
        return self.client.messages.batches.retrieve(lot_id)

    def resultats_lot(self, lot_id: str):
        """Itère (custom_id, Appel ou None, erreur) ; les résultats arrivent dans le désordre."""
        for r in self.client.messages.batches.results(lot_id):
            if r.result.type != "succeeded":
                yield r.custom_id, None, r.result.type
                continue
            message = r.result.message
            if message.stop_reason == "refusal":
                yield r.custom_id, None, "refus"
                continue
            montant = cout(message.model, message.usage, lot=True)
            u = message.usage
            yield r.custom_id, Appel(texte_de(message), u.input_tokens, u.output_tokens, 0.0,
                                     tronque=message.stop_reason == "max_tokens", cout=montant,
                                     modele_reel=message.model,
                                     cache_lu=getattr(u, "cache_read_input_tokens", 0) or 0,
                                     cache_ecrit=getattr(u, "cache_creation_input_tokens", 0) or 0), None


def lire_lots(dossier: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(dossier.glob("*.json"))]
