"""Plongements de texte des questions XES3G5M (gelés, calculés une fois, mis en cache).

Deux sources :
- « e5 » : intfloat/multilingual-e5-base (le modèle déjà utilisé par pipeline/plongements.py),
  sur l'énoncé et les propositions, préfixe « passage: », moyenne masquée, normalisée ;
- « xes » : plongements de contenu fournis avec le jeu (metadata/embeddings/qid2content_emb.json),
  lus en flux (le fichier fait 124 Mo de JSON) pour ne pas saturer la mémoire.

Cache : ml/sorties/cache/texte_<source>.npy (float32 [n_questions, 768], ignoré par git :
il dérive de textes non redistribuables).

Usage : python -m ml.tracage.textes   (calcule les deux caches)
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import numpy as np

from .donnees import CACHE, DOSSIER_XES, RACINE

MODELE_E5 = "intfloat/multilingual-e5-base"
HF_HOME = RACINE / "ml" / "cache_hf"


def texte_question(q: dict) -> str:
    morceaux = [q.get("content") or ""]
    options = q.get("options")
    if isinstance(options, str):
        try:
            options = json.loads(options.replace("'", '"')) if options.strip() not in ("", "{}") else {}
        except json.JSONDecodeError:
            options = {"brut": options}
    if isinstance(options, dict) and options:
        morceaux.append(" ; ".join(f"{k}. {v}" for k, v in options.items()))
    t = " ".join(m for m in morceaux if m).replace("$", " ")
    return "passage: " + re.sub(r"\s+", " ", t).strip()


def _e5(n_questions: int) -> np.ndarray:
    os.environ.setdefault("HF_HOME", str(HF_HOME))
    import torch
    from transformers import AutoModel, AutoTokenizer

    with open(DOSSIER_XES / "metadata" / "questions.json", encoding="utf-8") as f:
        questions = json.load(f)
    textes = [texte_question(questions.get(str(i), {})) for i in range(n_questions)]
    appareil = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(MODELE_E5, cache_dir=HF_HOME / "hub")
    modele = AutoModel.from_pretrained(MODELE_E5, cache_dir=HF_HOME / "hub").to(appareil).eval()
    if appareil == "cuda":
        modele = modele.half()
    sorties = []
    with torch.inference_mode():
        for i in range(0, len(textes), 32):
            e = tok(textes[i:i + 32], padding=True, truncation=True, max_length=512, return_tensors="pt").to(appareil)
            h = modele(**e).last_hidden_state.float()
            m = e["attention_mask"].unsqueeze(-1).float()
            v = (h * m).sum(1) / m.sum(1)
            sorties.append(torch.nn.functional.normalize(v, dim=-1).cpu().numpy())
    return np.concatenate(sorties).astype(np.float32)


def _xes_officiel(n_questions: int, fichier: Path | None = None) -> np.ndarray:
    """Lit {"qid": [floats], ...} morceau par morceau (pas de chargement complet)."""
    fichier = fichier or DOSSIER_XES / "metadata" / "embeddings" / "qid2content_emb.json"
    motif = re.compile(r'"(\d+)"\s*:\s*\[([^\]]*)\]')
    sortie: np.ndarray | None = None
    reste = ""
    with open(fichier, encoding="utf-8") as f:
        while True:
            bloc = f.read(1 << 22)
            if not bloc:
                break
            reste += bloc
            dernier = 0
            for m in motif.finditer(reste):
                v = np.array(m.group(2).split(","), dtype=np.float32)
                if sortie is None:
                    sortie = np.zeros((n_questions, len(v)), np.float32)
                qid = int(m.group(1))
                if qid < n_questions:
                    sortie[qid] = v
                dernier = m.end()
            reste = reste[dernier:]
    assert sortie is not None
    norme = np.linalg.norm(sortie, axis=1, keepdims=True)
    return sortie / np.maximum(norme, 1e-8)


def plongements(source: str, n_questions: int = 7652) -> np.ndarray:
    CACHE.mkdir(parents=True, exist_ok=True)
    chemin = CACHE / f"texte_{source}.npy"
    if chemin.exists():
        return np.load(chemin)
    if source == "e5":
        v = _e5(n_questions)
    elif source == "xes":
        v = _xes_officiel(n_questions)
    else:
        raise ValueError(source)
    np.save(chemin, v)
    return v


if __name__ == "__main__":
    for s in ("xes", "e5"):
        v = plongements(s)
        print(s, v.shape, "lignes nulles :", int((np.abs(v).sum(1) == 0).sum()))
