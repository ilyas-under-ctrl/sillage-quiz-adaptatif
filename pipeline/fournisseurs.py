"""Modèles de vision utilisables par le pipeline d'extraction.

Trois familles d'API couvrent tous les cas, sans SDK (appels HTTP directs) :

- "gemini"  : Google AI Studio (GEMINI_API_KEY) ;
- "claude"  : API Claude via le SDK officiel (ANTHROPIC_API_KEY), avec cache de
              prompt, lots à -50 % et plafond de dépense : voir fournisseur_claude.py ;
- "openai"  : toute API compatible OpenAI (OPENAI_API_KEY, OPENAI_BASE_URL) :
              OpenAI, OpenRouter, ou un modèle local servi par Ollama, vLLM ou
              LM Studio (ex. Qwen2.5-VL sur la carte graphique).

Chaque fournisseur reçoit une consigne (texte), une liste d'images PNG et une
demande ; il renvoie le texte produit par le modèle (du JSON attendu).
"""

from __future__ import annotations

import base64
import io
import os
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
from PIL import Image

LARGEUR_ENVOI = 1400  # pixels : compromis lisibilité des indices / coût


def charger_env(chemin: Path = Path(__file__).resolve().parents[1] / ".env") -> None:
    """Charge les clés du fichier .env de la racine (non versionné), sans écraser l'environnement."""
    if not chemin.exists():
        return
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        nom, valeur = ligne.split("=", 1)
        valeur = valeur.strip().strip('"').strip("'")
        if valeur:
            os.environ.setdefault(nom.strip(), valeur)


charger_env()


def image_png(chemin: Path) -> bytes:
    """Charge une page et la réduit si besoin avant envoi."""
    with Image.open(chemin) as img:
        img = img.convert("RGB")
        if img.width > LARGEUR_ENVOI:
            img = img.resize((LARGEUR_ENVOI, round(img.height * LARGEUR_ENVOI / img.width)))
        tampon = io.BytesIO()
        img.save(tampon, format="PNG")
        return tampon.getvalue()


@dataclass
class Appel:
    texte: str
    jetons_entree: int | None = None
    jetons_sortie: int | None = None
    duree_s: float = 0.0
    tronque: bool = False  # la réponse a atteint la limite de sortie du modèle
    cout: float | None = None  # en dollars, quand le fournisseur le calcule
    modele_reel: str | None = None  # modèle qui a répondu (reprise côté serveur)
    cache_lu: int = 0
    cache_ecrit: int = 0


class Fournisseur:
    nom = "abstrait"

    def __init__(self, modele: str):
        self.modele = modele

    def generer(self, consigne: str, images: list[tuple[str, bytes]], demande: str) -> Appel:
        raise NotImplementedError

    def _post(self, url: str, **kwargs) -> dict:
        """POST avec reprises sur les erreurs transitoires (429, 5xx)."""
        for essai in range(5):
            reponse = httpx.post(url, timeout=600, **kwargs)
            if reponse.status_code in {429, 500, 502, 503, 504} and essai < 4:
                time.sleep(2 ** essai * 5)
                continue
            if reponse.status_code >= 400:
                raise RuntimeError(f"{self.nom} {reponse.status_code} : {reponse.text[:500]}")
            return reponse.json()
        raise RuntimeError(f"{self.nom} : trop d'échecs")


class Gemini(Fournisseur):
    nom = "gemini"

    def generer(self, consigne, images, demande):
        cle = os.environ["GEMINI_API_KEY"]
        parties: list[dict] = []
        for legende, octets in images:
            parties.append({"text": legende})
            parties.append({"inline_data": {"mime_type": "image/png", "data": base64.b64encode(octets).decode()}})
        parties.append({"text": demande})
        debut = time.time()
        data = self._post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.modele}:generateContent",
            headers={"x-goog-api-key": cle},
            json={
                "system_instruction": {"parts": [{"text": consigne}]},
                "contents": [{"role": "user", "parts": parties}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
            },
        )
        candidat = data["candidates"][0]
        texte = "".join(p.get("text", "") for p in candidat.get("content", {}).get("parts", []))
        usage = data.get("usageMetadata", {})
        return Appel(texte, usage.get("promptTokenCount"), usage.get("candidatesTokenCount"), time.time() - debut,
                     tronque=candidat.get("finishReason") == "MAX_TOKENS")


class CompatibleOpenAI(Fournisseur):
    nom = "openai"

    def generer(self, consigne, images, demande):
        contenu: list[dict] = []
        for legende, octets in images:
            contenu.append({"type": "text", "text": legende})
            contenu.append({"type": "image_url", "image_url": {
                "url": "data:image/png;base64," + base64.b64encode(octets).decode()}})
        contenu.append({"type": "text", "text": demande})
        base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        entetes = {}
        if os.environ.get("OPENAI_API_KEY"):
            entetes["Authorization"] = f"Bearer {os.environ['OPENAI_API_KEY']}"
        debut = time.time()
        data = self._post(
            f"{base}/chat/completions", headers=entetes,
            json={"model": self.modele, "temperature": 0.1, "response_format": {"type": "json_object"},
                  "messages": [{"role": "system", "content": consigne}, {"role": "user", "content": contenu}]},
        )
        usage = data.get("usage", {})
        choix = data["choices"][0]
        return Appel(choix["message"]["content"], usage.get("prompt_tokens"),
                     usage.get("completion_tokens"), time.time() - debut, tronque=choix.get("finish_reason") == "length")


MODELES_PAR_DEFAUT = {"gemini": "gemini-2.5-flash", "claude": "claude-opus-5-5", "openai": "gpt-4.1-mini"}
FOURNISSEURS = {"gemini": Gemini, "openai": CompatibleOpenAI}


def creer(nom: str, modele: str | None = None, **options) -> Fournisseur:
    """options : effort et budget pour Claude (voir fournisseur_claude.py)."""
    nom = "claude" if nom == "anthropic" else nom
    modele = modele or os.environ.get("EXTRACTION_MODELE") or MODELES_PAR_DEFAUT.get(nom)
    if nom == "claude":
        from fournisseur_claude import Claude  # SDK officiel, importé seulement s'il sert

        return Claude(modele, **options)
    if nom not in FOURNISSEURS:
        raise SystemExit(f"fournisseur inconnu : {nom} (choix : claude, {', '.join(FOURNISSEURS)})")
    return FOURNISSEURS[nom](modele)
