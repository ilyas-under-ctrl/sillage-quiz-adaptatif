"""Chargement des données, normalisation des noms, encodage (plongements mis en cache)
et groupes de questions quasi identiques. Partagé par taxonomie.py et classifieur.py.

Les imports lourds (torch, transformers) restent dans `encoder` : les tests n'en ont pas besoin.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import unicodedata
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("HF_HOME", str(ROOT / "ml" / "cache_hf"))  # jamais ~/.cache/huggingface

ASTUCES = ROOT / "data" / "astuces" / "astuces.json"
QUESTIONS = ROOT / "data" / "questions"
SOLUTIONS = ROOT / "data" / "solutions" / "solutions.json"
ANALYSE = ROOT / "data" / "embeddings" / "analyse.json"
NPZ_E5 = ROOT / "data" / "embeddings" / "questions.npz"
CACHE = ROOT / "ml" / "sorties" / "cache" / "astuces"
RESULTATS = ROOT / "ml" / "sorties" / "resultats" / "astuces"

MODELES = {
    "e5b": "intfloat/multilingual-e5-base",
    "e5l": "intfloat/multilingual-e5-large",
}
FICHIERS_MODELE = ["config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json",
                   "special_tokens_map.json", "sentencepiece.bpe.model"]


# ---------------------------------------------------------------- normalisation


def normaliser(nom: str) -> str:
    """Casse, accents et ponctuation retirés, espaces réduits : « Théorème des gendarmes ! »
    et « theoreme des  gendarmes » deviennent la même clé. Les lettres et chiffres sont gardés."""
    s = unicodedata.normalize("NFKD", (nom or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^\w]+|_", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def famille(matiere: str) -> str:
    """Deux familles : les mathématiques, et la physique-chimie (une seule épreuve « pc »)."""
    return "maths" if matiere == "mathematiques" else "pc"


def famille_chapitre(chapitre: str) -> str:
    return "maths" if chapitre.startswith("M") else "pc"


# ---------------------------------------------------------------- données


def charger_questions() -> dict[str, dict]:
    questions = {}
    for f in sorted(QUESTIONS.rglob("*.json")):
        for q in json.loads(f.read_text(encoding="utf-8")).get("questions", []):
            if q.get("statut") != "rejete":
                questions[q["id"]] = q
    return questions


def charger_astuces() -> dict[str, dict]:
    return json.loads(ASTUCES.read_text(encoding="utf-8"))


def charger_solutions() -> dict[str, str]:
    d = json.loads(SOLUTIONS.read_text(encoding="utf-8"))["solutions"]
    return {k: v.get("solution") or "" for k, v in d.items()}


def texte_enonce(q: dict) -> str:
    """Contexte + énoncé + propositions : ce que l'application connaît d'une question nouvelle.
    Même construction que pipeline/plongements.py, sans le préfixe e5."""
    morceaux = [q.get("contexte") or "", q.get("enonce") or "", " ; ".join(q.get("options") or [])]
    t = " ".join(m for m in morceaux if m)
    return re.sub(r"\s+", " ", t.replace("\\dfrac", "\\frac")).strip()


# ---------------------------------------------------------------- groupes (doublons + même exercice)


def groupes_questions(cles: list[str], doublons: list[tuple[str, str]],
                      exercice: dict[str, str] | None = None) -> np.ndarray:
    """Composantes connexes (union-find) : deux questions quasi identiques, ou deux questions du
    même exercice (contexte commun), finissent dans le même groupe donc dans le même pli."""
    index = {c: i for i, c in enumerate(cles)}
    parent = list(range(len(cles)))

    def racine(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def unir(a: str, b: str) -> None:
        if a in index and b in index:
            ra, rb = racine(index[a]), racine(index[b])
            if ra != rb:
                parent[rb] = ra

    for a, b in doublons:
        unir(a, b)
    if exercice:
        par_exercice: dict[str, list[str]] = defaultdict(list)
        for c in cles:
            if exercice.get(c):
                par_exercice[exercice[c]].append(c)
        for membres in par_exercice.values():
            for b in membres[1:]:
                unir(membres[0], b)
    racines = [racine(i) for i in range(len(cles))]
    _, ids = np.unique(racines, return_inverse=True)
    return ids


def plis_groupes(groupes: np.ndarray, n_plis: int = 5, graine: int = 0) -> np.ndarray:
    """Affecte chaque groupe entier à un pli (les plus gros d'abord, au pli le moins rempli)."""
    rng = np.random.default_rng(graine)
    ids, tailles = np.unique(groupes, return_counts=True)
    ordre = rng.permutation(len(ids))
    ordre = ordre[np.argsort(-tailles[ordre], kind="stable")]
    remplissage = np.zeros(n_plis, int)
    pli_du_groupe = {}
    for g in ids[ordre]:
        p = int(np.argmin(remplissage))
        pli_du_groupe[g] = p
        remplissage[p] += int(np.sum(groupes == g))
    return np.array([pli_du_groupe[g] for g in groupes])


def doublons_analyse() -> list[tuple[str, str]]:
    d = json.loads(ANALYSE.read_text(encoding="utf-8"))
    return [(x["a"], x["b"]) for x in d["doublons"]]


# ---------------------------------------------------------------- encodage


def gpu_libre_mo() -> int:
    try:
        sortie = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                                capture_output=True, text=True, timeout=20).stdout
        return int(sortie.strip().splitlines()[0])
    except Exception:
        return 0


def chemin_modele(nom: str) -> str:
    """Télécharge seulement les poids safetensors et le tokenizer (pas d'ONNX ni de doublons)."""
    from huggingface_hub import snapshot_download
    return snapshot_download(nom, allow_patterns=FICHIERS_MODELE)


def encoder(textes: list[str], cle_modele: str, prefixe: str, max_len: int = 512, lot: int = 8,
            etiquette: str = "") -> np.ndarray:
    """Plongements e5 normalisés (moyenne masquée), mis en cache sur disque par contenu.
    GPU en fp16 seulement si nvidia-smi annonce >= 2,5 Go libres ; sinon CPU, petits lots."""
    CACHE.mkdir(parents=True, exist_ok=True)
    empreinte = hashlib.sha1(json.dumps([cle_modele, prefixe, max_len, textes], ensure_ascii=False)
                             .encode("utf-8")).hexdigest()[:16]
    fichier = CACHE / f"{etiquette or 'textes'}_{cle_modele}_{empreinte}.npy"
    if fichier.exists():
        return np.load(fichier)

    import torch
    from transformers import AutoModel, AutoTokenizer

    gpu = torch.cuda.is_available() and gpu_libre_mo() >= 2500
    appareil = "cuda" if gpu else "cpu"
    if not gpu:
        torch.set_num_threads(max(1, (os.cpu_count() or 4) // 2))
    chemin = chemin_modele(MODELES[cle_modele])
    tok = AutoTokenizer.from_pretrained(chemin)
    modele = AutoModel.from_pretrained(chemin, torch_dtype=torch.float16 if gpu else torch.float32).to(appareil).eval()
    # Trier par longueur limite le remplissage (et la mémoire) ; on remet l'ordre à la fin.
    ordre = np.argsort([len(t) for t in textes])
    sorties = np.zeros((len(textes), modele.config.hidden_size), np.float32)
    with torch.inference_mode():
        for i in range(0, len(textes), lot):
            idx = ordre[i:i + lot]
            entree = tok([prefixe + textes[j] for j in idx], padding=True, truncation=True, max_length=max_len,
                         return_tensors="pt").to(appareil)
            etats = modele(**entree).last_hidden_state.float()
            masque = entree["attention_mask"].unsqueeze(-1).float()
            v = torch.nn.functional.normalize((etats * masque).sum(1) / masque.sum(1), dim=-1)
            sorties[idx] = v.cpu().numpy()
    del modele
    if gpu:
        torch.cuda.empty_cache()
    print(f"  {len(textes)} textes encodés avec {cle_modele} sur {appareil}", flush=True)
    np.save(fichier, sorties)
    return sorties


def ecrire_json(chemin: Path, objet) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(objet, ensure_ascii=False, indent=1), encoding="utf-8")
