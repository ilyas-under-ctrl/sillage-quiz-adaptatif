"""Modèles « classiques » : TF-IDF + régression logistique, et plongements e5 gelés + régression
logistique. Chaque modèle rend une PROBABILITÉ de fuite ; la régularisation C est choisie sur la
validation argent (précision moyenne), le seuil de décision sur DEV (or), jamais sur TEST.
"""

from __future__ import annotations

import hashlib
import json
import os

import numpy as np

from .donnees import ROOT, Exemple
from .metriques import auc_pr

CACHE = ROOT / "ml" / "sorties" / "cache" / "fuites"
E5 = "intfloat/multilingual-e5-base"
FICHIERS_MODELE = ["config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json",
                   "special_tokens_map.json", "sentencepiece.bpe.model"]
GRILLE_C = (0.03, 0.1, 0.3, 1.0, 3.0, 10.0)


def bonne(x: Exemple) -> str:
    return x.options[x.bonne]


def choisie(x: Exemple) -> str:
    return x.options[x.option]


# ---------------------------------------------------------------- régression logistique


def lr_choisie_sur_val(Xtr, ytr, Xva, yva, grille=GRILLE_C):
    """Régression logistique pondérée par classe ; C maximisant la précision moyenne en validation."""
    from sklearn.linear_model import LogisticRegression

    meilleur = None
    for c in grille:
        m = LogisticRegression(C=c, class_weight="balanced", max_iter=5000).fit(Xtr, ytr)
        ap = auc_pr(yva, m.predict_proba(Xva)[:, 1])
        if meilleur is None or ap > meilleur[0]:
            meilleur = (ap, c, m)
    return meilleur[2], {"C": meilleur[1], "ap_val": meilleur[0]}


# ---------------------------------------------------------------- TF-IDF


class TfidfLR:
    """avec_bonne=False : le retour seul. avec_bonne=True : retour, bonne option, et deux
    similarités cosinus (retour~bonne, retour~option choisie) en n-grammes de caractères : un modèle
    linéaire sur des sacs de mots ne voit pas sinon si le retour RECOPIE la bonne option."""

    def __init__(self, avec_bonne: bool):
        self.avec_bonne = avec_bonne

    def _vecteurs(self):
        from sklearn.feature_extraction.text import TfidfVectorizer
        return (TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True),
                TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2, sublinear_tf=True,
                                token_pattern=r"(?u)\b\w+\b|\\[a-zA-Z]+"))

    def _matrice(self, ex: list[Exemple], ajuster: bool):
        from scipy.sparse import csr_matrix, hstack

        retours = [x.retour for x in ex]
        if ajuster:
            self.car, self.mots = self._vecteurs()
            self.car.fit(retours + ([bonne(x) for x in ex] if self.avec_bonne else []))
            self.mots.fit(retours)
        blocs = [self.car.transform(retours), self.mots.transform(retours)]
        if self.avec_bonne:
            R = blocs[0]
            B = self.car.transform([bonne(x) for x in ex])
            C = self.car.transform([choisie(x) for x in ex])
            sim_b = np.asarray(R.multiply(B).sum(1))
            sim_c = np.asarray(R.multiply(C).sum(1))
            blocs += [B, csr_matrix(np.hstack([sim_b, sim_c, sim_b - sim_c]) * 3.0)]
        return hstack(blocs).tocsr()

    def ajuster(self, train: list[Exemple], val: list[Exemple]):
        Xtr = self._matrice(train, ajuster=True)
        Xva = self._matrice(val, ajuster=False)
        self.lr, self.info = lr_choisie_sur_val(Xtr, [x.fuite for x in train], Xva, [x.fuite for x in val])
        return self

    def probas(self, ex: list[Exemple]) -> np.ndarray:
        return self.lr.predict_proba(self._matrice(ex, ajuster=False))[:, 1]


# ---------------------------------------------------------------- e5 gelé


def chemin_modele(nom: str = E5) -> str:
    """Poids safetensors et tokenizer seulement (ni ONNX, ni TF, ni pytorch_model.bin)."""
    from huggingface_hub import snapshot_download
    return snapshot_download(nom, allow_patterns=FICHIERS_MODELE)


def encoder(textes: list[str], max_len: int = 512, lot: int = 8) -> np.ndarray:
    """Plongements e5 normalisés (moyenne masquée, préfixe « query: »), en cache par contenu."""
    CACHE.mkdir(parents=True, exist_ok=True)
    empreinte = hashlib.sha1(json.dumps([E5, max_len, textes], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
    fichier = CACHE / f"e5b_{empreinte}.npy"
    if fichier.exists():
        return np.load(fichier)
    import torch
    from transformers import AutoModel, AutoTokenizer

    appareil = "cuda" if torch.cuda.is_available() else "cpu"
    chemin = chemin_modele()
    tok = AutoTokenizer.from_pretrained(chemin)
    modele = AutoModel.from_pretrained(chemin, dtype=torch.float16 if appareil == "cuda" else torch.float32)
    modele = modele.to(appareil).eval()
    ordre = np.argsort([len(t) for t in textes])
    sortie = np.zeros((len(textes), modele.config.hidden_size), np.float32)
    with torch.inference_mode():
        for i in range(0, len(textes), lot):
            idx = ordre[i:i + lot]
            entree = tok(["query: " + textes[j] for j in idx], padding=True, truncation=True, max_length=max_len,
                         return_tensors="pt").to(appareil)
            h = modele(**entree).last_hidden_state.float()
            m = entree["attention_mask"].unsqueeze(-1).float()
            sortie[idx] = torch.nn.functional.normalize((h * m).sum(1) / m.sum(1), dim=-1).cpu().numpy()
    del modele
    if appareil == "cuda":
        torch.cuda.empty_cache()
    np.save(fichier, sortie)
    return sortie


class E5LR:
    """Retour, bonne option et option choisie encodés séparément par e5 (gelé) ; traits :
    [r, b, r⊙b, r⊙c, cos(r,b), cos(r,c)] → régression logistique."""

    def __init__(self):
        self.memo: dict[str, np.ndarray] = {}

    def preparer(self, tous: list[Exemple]) -> None:
        textes = sorted({t for x in tous for t in (x.retour, bonne(x), choisie(x))})
        V = encoder(textes)
        self.memo = dict(zip(textes, V))

    def _traits(self, ex: list[Exemple]) -> np.ndarray:
        r = np.stack([self.memo[x.retour] for x in ex])
        b = np.stack([self.memo[bonne(x)] for x in ex])
        c = np.stack([self.memo[choisie(x)] for x in ex])
        return np.hstack([r, b, r * b, r * c, (r * b).sum(1, keepdims=True), (r * c).sum(1, keepdims=True)])

    def ajuster(self, train: list[Exemple], val: list[Exemple]):
        from sklearn.preprocessing import StandardScaler

        self.std = StandardScaler().fit(self._traits(train))
        self.lr, self.info = lr_choisie_sur_val(self.std.transform(self._traits(train)), [x.fuite for x in train],
                                                self.std.transform(self._traits(val)), [x.fuite for x in val])
        return self

    def probas(self, ex: list[Exemple]) -> np.ndarray:
        return self.lr.predict_proba(self.std.transform(self._traits(ex)))[:, 1]


os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
