"""Index de plongements des questions : exercices similaires, doublons et classement.

Les vecteurs sont calculés hors ligne par pipeline/plongements.py (modèle
multilingue sur GPU) et déposés dans data/embeddings/questions.npz. Le service
ne fait que des produits scalaires : il reste léger et ne charge pas PyTorch.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

CHEMIN = Path(os.environ.get(
    "IA_EMBEDDINGS", Path(__file__).resolve().parents[3] / "data" / "embeddings" / "questions.npz"
))


@dataclass
class Index:
    cles: list[str] = field(default_factory=list)
    vecteurs: np.ndarray = field(default_factory=lambda: np.zeros((0, 1)))
    matieres: list[str] = field(default_factory=list)
    chapitres: list[str] = field(default_factory=list)
    sujets: list[str] = field(default_factory=list)
    modele: str = ""
    position: dict[str, int] = field(default_factory=dict)

    @classmethod
    def charger(cls, chemin: Path = CHEMIN) -> "Index":
        if not chemin.exists():
            return cls()
        data = np.load(chemin, allow_pickle=False)
        meta = json.loads(str(data["meta"]))
        vecteurs = data["vecteurs"].astype(np.float32)
        vecteurs /= np.linalg.norm(vecteurs, axis=1, keepdims=True) + 1e-12
        cles = meta["cles"]
        sujets = meta.get("sujets") or [c.rsplit("-q", 1)[0] for c in cles]
        return cls(cles=cles, vecteurs=vecteurs, matieres=meta["matieres"], chapitres=meta["chapitres"],
                   sujets=sujets, modele=meta.get("modele", ""), position={c: i for i, c in enumerate(cles)})

    def __len__(self) -> int:
        return len(self.cles)

    def voisins(self, cle: str, k: int = 5, meme_matiere: bool = True, exclure: set[str] | None = None,
                autres_sujets: bool = False) -> list[tuple[str, float]]:
        """Les k questions les plus proches (similarité cosinus), hors la question elle-même.

        autres_sujets : ne garder que des questions d'autres sessions (exercices similaires
        à proposer au candidat, plutôt que la question suivante du même exercice).
        """
        i = self.position.get(cle)
        if i is None:
            return []
        scores = self.vecteurs @ self.vecteurs[i]
        scores[i] = -np.inf
        if meme_matiere:
            scores[np.array(self.matieres) != self.matieres[i]] = -np.inf
        if autres_sujets:
            scores[np.array(self.sujets) == self.sujets[i]] = -np.inf
        for autre in exclure or ():
            j = self.position.get(autre)
            if j is not None:
                scores[j] = -np.inf
        ordre = np.argsort(-scores)[:k]
        return [(self.cles[j], float(scores[j])) for j in ordre if np.isfinite(scores[j])]

    def classer(self, cle: str, k: int = 7) -> dict:
        """Chapitre suggéré par vote pondéré des k plus proches voisins de même matière.

        La confiance est la part du vote obtenue par le chapitre gagnant. Ce n'est
        pas une précision : c'est un signal pour ordonner la file du validateur.
        """
        voisins = self.voisins(cle, k=k)
        if not voisins:
            return {"chapitre": None, "confiance": 0.0, "votes": {}}
        votes: dict[str, float] = defaultdict(float)
        for autre, score in voisins:
            votes[self.chapitres[self.position[autre]]] += max(score, 0.0)
        total = sum(votes.values()) or 1.0
        gagnant = max(votes, key=votes.get)
        return {"chapitre": gagnant, "confiance": round(votes[gagnant] / total, 3),
                "votes": {c: round(v / total, 3) for c, v in sorted(votes.items(), key=lambda x: -x[1])}}
