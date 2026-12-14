"""Modèles de traçage de connaissances, tous avec la même interface.

    logits = modele(q, c, r)      # q [B, T], c [B, T, K], r [B, T]  ->  [B, T]

`logits[:, t]` prédit la réponse `r[:, t]` à partir de l'historique strictement
antérieur (positions < t) et de la question cible (q[:, t], c[:, t]) ; la réponse
r[:, t] elle-même n'est jamais lue pour cette prédiction. Identifiants décalés de +1
(0 = rembourrage) ; r vaut -1 sur le rembourrage. Une question à plusieurs compétences
est représentée par la moyenne des plongements de ses compétences.

Représentation des questions (modèles « item », « pfa_item », AKT, simpleKT) :
- par identifiant (ID) : un paramètre de difficulté scalaire μ_q par question,
  initialisé à 0 (variante Rasch d'AKT). Une question jamais vue garde μ_q = 0 :
  le modèle retombe alors sur la seule représentation de ses compétences ;
- par texte : μ_q et un vecteur de question sont des projections linéaires d'un
  plongement de texte gelé (aucun paramètre propre à la question) ;
- `id_drop` : pendant l'entraînement, μ_q (partie ID) est mis à 0 sur une fraction
  des positions, pour que le repli « question inconnue » soit réellement appris.
"""

from __future__ import annotations

import math

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

NOMS = ["constante", "item", "pfa", "pfa_item", "pfa_texte", "pfa_texte_xes", "bkt", "dkt", "sakt",
        "akt", "akt_texte", "akt_texte_xes", "akt_id_texte", "simplekt"]


def source_texte(nom: str) -> str | None:
    if nom.endswith("_texte_xes"):
        return "xes"
    if nom.endswith("_texte"):
        return "e5"
    return None


def moyenne_kc(emb: nn.Embedding, c: torch.Tensor) -> torch.Tensor:
    """Moyenne des plongements des compétences valides : c [B, T, K] -> [B, T, d]."""
    m = (c > 0).unsqueeze(-1).float()
    return (emb(c) * m).sum(2) / m.sum(2).clamp(min=1.0)


class Difficulte(nn.Module):
    """μ_q scalaire (ID et/ou texte) et vecteur de question issu du texte (optionnel)."""

    def __init__(self, n_q: int, d: int, avec_id: bool, texte: np.ndarray | None, id_drop: float = 0.0,
                 vecteur: bool = True):
        super().__init__()
        self.avec_id, self.id_drop = avec_id, id_drop
        if avec_id:
            self.mu = nn.Embedding(n_q + 1, 1, padding_idx=0)
            nn.init.zeros_(self.mu.weight)
        self.texte = None
        if texte is not None:
            t = torch.zeros(n_q + 1, texte.shape[1])
            t[1:] = torch.from_numpy(texte[:n_q])
            self.register_buffer("table_texte", t)
            self.mu_texte = nn.Linear(texte.shape[1], 1)
            nn.init.zeros_(self.mu_texte.weight)
            nn.init.zeros_(self.mu_texte.bias)
            self.vec_texte = nn.Linear(texte.shape[1], d) if vecteur else None
            self.texte = True

    def forward(self, q: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor | None, torch.Tensor]:
        """Renvoie (μ [B, T, 1], vecteur texte [B, T, d] ou None, μ_ID pour la régularisation)."""
        mu = torch.zeros(*q.shape, 1, device=q.device)
        mu_id = mu
        if self.avec_id:
            mu_id = self.mu(q)
            if self.training and self.id_drop > 0:
                mu_id = mu_id * (torch.rand_like(mu_id) >= self.id_drop).float()
            mu = mu + mu_id
        vec = None
        if self.texte:
            t = self.table_texte[q]
            mu = mu + self.mu_texte(t)
            vec = self.vec_texte(t) if self.vec_texte is not None else None
        return mu, vec, mu_id


# ---------------------------------------------------------------- bases logistiques


class ItemPFA(nn.Module):
    """logit = b + α_q + Σ_k∈KC(q) [β_k + γ_k·log(1+succès_k) + ρ_k·log(1+échecs_k)].

    - « constante » : b seul (classe majoritaire calibrée) ;
    - « item » : b + α_q (difficulté statique des questions, côté item d'un 1PL sans capacité) ;
    - « pfa » : PFA (Pavlik et al., 2009) ; « pfa_item » : PFA + difficulté de question ;
    - « pfa_texte » : α_q prédit linéairement depuis le texte (aucun paramètre par question).
    Les compteurs sont ceux de l'historique visible (sous-séquence ou fenêtre).
    """

    def __init__(self, n_q: int, n_kc: int, item: bool, pfa: bool, texte: np.ndarray | None = None,
                 id_drop: float = 0.0):
        super().__init__()
        self.n_kc, self.pfa = n_kc, pfa
        self.b = nn.Parameter(torch.zeros(1))
        self.diff = Difficulte(n_q, 1, item, texte, id_drop, vecteur=False) if (item or texte is not None) else None
        if pfa:
            self.kc = nn.Embedding(n_kc + 1, 3, padding_idx=0)
            nn.init.zeros_(self.kc.weight)

    def forward(self, q, c, r):
        logit = self.b.expand(q.shape).clone()
        if self.diff is not None:
            logit = logit + self.diff(q)[0].squeeze(-1)
        if self.pfa:
            B, T, K = c.shape
            multi = torch.zeros(B, T, self.n_kc + 1, device=q.device)
            multi.scatter_(2, c.long(), 1.0)
            multi[..., 0] = 0
            juste = (r == 1).float().unsqueeze(-1)
            faux = (r == 0).float().unsqueeze(-1)
            succes = torch.cumsum(multi * juste, 1) - multi * juste  # strictement avant t
            echecs = torch.cumsum(multi * faux, 1) - multi * faux
            s = succes.gather(2, c.long())
            f = echecs.gather(2, c.long())
            p = self.kc(c)  # [B, T, K, 3]
            valide = (c > 0).float()
            logit = logit + ((p[..., 0] + p[..., 1] * torch.log1p(s) + p[..., 2] * torch.log1p(f)) * valide).sum(2)
        return logit


class BKT(nn.Module):
    """BKT standard par compétence (P(L0), P(T), P(G) < 0.5, P(S) < 0.5, sans oubli),
    ajusté par maximum de vraisemblance (gradient) au lieu d'EM. Question multi-compétences :
    prédiction = moyenne des prédictions par compétence ; chaque compétence est mise à jour."""

    def __init__(self, n_kc: int):
        super().__init__()
        self.n_kc = n_kc
        self.p = nn.Embedding(n_kc + 1, 4)
        with torch.no_grad():
            self.p.weight[:, 0] = -1.0  # L0 ≈ 0.27
            self.p.weight[:, 1] = -2.0  # T ≈ 0.12
            self.p.weight[:, 2] = 0.0  # G = 0.25
            self.p.weight[:, 3] = -1.0  # S ≈ 0.13

    def forward(self, q, c, r):
        B, T, K = c.shape
        w = self.p.weight
        l0, tr = torch.sigmoid(w[:, 0]), torch.sigmoid(w[:, 1])
        g, s = 0.5 * torch.sigmoid(w[:, 2]), 0.5 * torch.sigmoid(w[:, 3])
        P = l0.unsqueeze(0).repeat(B, 1)  # copie réelle : une vue étendue partagerait la mémoire entre élèves
        c = c.long()
        sorties = []
        for t in range(T):
            ck = c[:, t]
            valide = ck > 0
            pk = P.gather(1, ck)
            gk, sk, tk = g[ck], s[ck], tr[ck]
            pc = pk * (1 - sk) + (1 - pk) * gk
            nv = valide.float().sum(1).clamp(min=1)
            sorties.append((pc * valide).sum(1) / nv)
            rt = r[:, t].unsqueeze(1)
            # posterior écrit num / (num + autre) : reste dans [0, 1] en float32 (1 - pc dérivait)
            num = torch.where(rt == 1, pk * (1 - sk), pk * sk)
            autre = torch.where(rt == 1, (1 - pk) * gk, (1 - pk) * (1 - gk))
            post = num / (num + autre).clamp(min=1e-12)
            nouveau = (post + (1 - post) * tk).clamp(1e-6, 1 - 1e-6)
            maj = valide & (rt >= 0)
            P = P.scatter(1, ck, torch.where(maj, nouveau, pk))
        p = torch.stack(sorties, 1).clamp(1e-5, 1 - 1e-5)
        return torch.log(p) - torch.log1p(-p)


# ---------------------------------------------------------------- DKT, SAKT


class DKT(nn.Module):
    """DKT (Piech et al., 2015) sur les compétences : entrée = (compétences, réponse),
    sortie = logit par compétence lu sur les compétences de la question suivante."""

    def __init__(self, n_kc: int, d: int = 128, dropout: float = 0.2):
        super().__init__()
        self.n_kc = n_kc
        self.inter = nn.Embedding(2 * (n_kc + 1), d, padding_idx=0)
        self.lstm = nn.LSTM(d, d, batch_first=True)
        self.drop = nn.Dropout(dropout)
        self.sortie = nn.Linear(d, n_kc + 1)

    def forward(self, q, c, r):
        c = c.long()
        x = moyenne_kc(self.inter, c + (r.clamp(min=0).long() * (self.n_kc + 1)).unsqueeze(-1) * (c > 0))
        h, _ = self.lstm(x)
        h = torch.cat([torch.zeros_like(h[:, :1]), h[:, :-1]], 1)  # état après t-1
        y = self.sortie(self.drop(h))  # [B, T, n_kc + 1]
        m = (c > 0).float()
        return (y.gather(2, c) * m).sum(2) / m.sum(2).clamp(min=1)


class SAKT(nn.Module):
    """SAKT (Pandey & Karypis, 2019) : la compétence cible interroge les interactions passées."""

    def __init__(self, n_kc: int, d: int = 128, tetes: int = 8, dropout: float = 0.2, longueur: int = 200):
        super().__init__()
        self.n_kc = n_kc
        self.inter = nn.Embedding(2 * (n_kc + 1), d, padding_idx=0)
        self.exo = nn.Embedding(n_kc + 1, d, padding_idx=0)
        self.pos = nn.Embedding(longueur, d)
        self.attn = nn.MultiheadAttention(d, tetes, dropout=dropout, batch_first=True)
        self.ln1, self.ln2 = nn.LayerNorm(d), nn.LayerNorm(d)
        self.ffn = nn.Sequential(nn.Linear(d, d), nn.ReLU(), nn.Dropout(dropout), nn.Linear(d, d))
        self.drop = nn.Dropout(dropout)
        self.sortie = nn.Linear(d, 1)

    def forward(self, q, c, r):
        c = c.long()
        B, T, _ = c.shape
        x = moyenne_kc(self.inter, c + (r.clamp(min=0).long() * (self.n_kc + 1)).unsqueeze(-1) * (c > 0))
        x = torch.cat([torch.zeros_like(x[:, :1]), x[:, :-1]], 1)  # position t contient l'interaction t-1
        x = x + self.pos(torch.arange(T, device=c.device))
        requete = moyenne_kc(self.exo, c)
        masque = torch.triu(torch.ones(T, T, dtype=torch.bool, device=c.device), 1)  # t ne voit que j ≤ t
        a, _ = self.attn(requete, x, x, attn_mask=masque, need_weights=False)
        a = self.ln1(a + requete)
        o = self.ln2(a + self.drop(self.ffn(a)))
        return self.sortie(o).squeeze(-1)


# ---------------------------------------------------------------- AKT, simpleKT


def _attention(q, k, v, masque, dropout, zero_pad, gamma=None):
    """Attention à produit scalaire ; avec `gamma`, décroissance monotone d'AKT (Ghosh et al., 2020)."""
    dk = q.size(-1)
    if gamma is None:  # attention standard : noyau fusionné (même calcul, beaucoup moins de mémoire)
        T = q.size(-2)
        m = masque
        if zero_pad:  # ligne 0 sans aucune clé visible : on l'ouvre puis on annule sa sortie
            m = masque.clone()
            m[..., 0, 0] = True
        p = dropout.p if dropout.training else 0.0
        o = F.scaled_dot_product_attention(q, k, v, attn_mask=m, dropout_p=p)
        if zero_pad:
            o = torch.cat([torch.zeros_like(o[:, :, :1]), o[:, :, 1:]], 2)
        return o
    scores = q @ k.transpose(-2, -1) / math.sqrt(dk)
    T = scores.size(-1)
    if gamma is not None:
        x1 = torch.arange(T, device=q.device).expand(T, -1)
        x2 = x1.transpose(0, 1).contiguous()
        with torch.no_grad():
            s_ = scores.masked_fill(~masque, -1e32).softmax(-1) * masque.float()
            cumul = torch.cumsum(s_, -1)
            total = s_.sum(-1, keepdim=True)
            effet_pos = (x1 - x2).abs()[None, None].float()
            dist = torch.clamp((total - cumul) * effet_pos, min=0.0).sqrt()
        g = -F.softplus(gamma).unsqueeze(0)
        effet = torch.clamp((dist * g).exp(), min=1e-5, max=1e5)
        scores = scores * effet
    scores = scores.masked_fill(~masque, -1e32).softmax(-1)
    if zero_pad:
        scores = torch.cat([torch.zeros_like(scores[:, :, :1]), scores[:, :, 1:]], 2)
    return dropout(scores) @ v


class _Couche(nn.Module):
    def __init__(self, d: int, d_ff: int, tetes: int, dropout: float, monotone: bool):
        super().__init__()
        self.h, self.dk = tetes, d // tetes
        self.k_lin, self.v_lin, self.o_lin = nn.Linear(d, d), nn.Linear(d, d), nn.Linear(d, d)  # kq_same
        self.gamma = None
        if monotone:
            self.gamma = nn.Parameter(torch.zeros(tetes, 1, 1))
            nn.init.xavier_uniform_(self.gamma)
        self.drop_att, self.drop1, self.drop2 = nn.Dropout(dropout), nn.Dropout(dropout), nn.Dropout(dropout)
        self.ln1, self.ln2 = nn.LayerNorm(d), nn.LayerNorm(d)
        self.ff = nn.Sequential(nn.Linear(d, d_ff), nn.ReLU(), nn.Dropout(dropout), nn.Linear(d_ff, d))

    def forward(self, masque_type: int, requete, cle, valeurs, appliquer_ff: bool = True):
        B, T, d = requete.shape
        tetes = lambda x: x.view(B, T, self.h, self.dk).transpose(1, 2)
        qh, kh, vh = tetes(self.k_lin(requete)), tetes(self.k_lin(cle)), tetes(self.v_lin(valeurs))
        # masque_type 1 : t voit j ≤ t ; 0 : t voit j < t (et la première ligne est mise à zéro)
        masque = torch.tril(torch.ones(T, T, dtype=torch.bool, device=requete.device), -1 + masque_type)
        a = _attention(qh, kh, vh, masque[None, None], self.drop_att, masque_type == 0, self.gamma)
        a = self.o_lin(a.transpose(1, 2).reshape(B, T, d))
        x = self.ln1(requete + self.drop1(a))
        if appliquer_ff:
            x = self.ln2(x + self.drop2(self.ff(x)))
        return x


class _PositionCos(nn.Module):
    def __init__(self, d: int, longueur: int = 512):
        super().__init__()
        pe = torch.zeros(longueur, d)
        pos = torch.arange(longueur).unsqueeze(1).float()
        div = torch.exp(torch.arange(0, d, 2).float() * -(math.log(10000.0) / d))
        pe[:, 0::2], pe[:, 1::2] = torch.sin(pos * div), torch.cos(pos * div)
        self.register_buffer("pe", pe)

    def forward(self, x):
        return self.pe[: x.size(1)].unsqueeze(0)


class AKT(nn.Module):
    """AKT (Ghosh, Heffernan & Lan, 2020), variante Rasch, structure de l'implémentation pyKT :
    encodeur des questions (masque ≤ t), encodeur des interactions (≤ t), extracteur de
    connaissances (question t interroge les interactions < t), attention à décroissance monotone.
    `monotone=False` et `simple=True` donnent simpleKT (Liu et al., 2023) : positions
    cosinus, extracteur seul, attention standard."""

    def __init__(self, n_q: int, n_kc: int, d: int = 128, d_ff: int = 256, tetes: int = 8, blocs: int = 1,
                 dropout: float = 0.1, l2: float = 1e-5, avec_id: bool = True, texte: np.ndarray | None = None,
                 id_drop: float = 0.0, simple: bool = False):
        super().__init__()
        self.simple, self.l2 = simple, l2
        self.c_emb = nn.Embedding(n_kc + 1, d, padding_idx=0)
        self.c_diff = nn.Embedding(n_kc + 1, d, padding_idx=0)
        self.r_emb = nn.Embedding(2, d)
        self.r_diff = nn.Embedding(2, d)
        self.diff = Difficulte(n_q, d, avec_id, texte, id_drop)
        if simple:
            self.pos = _PositionCos(d)
            self.blocs2 = nn.ModuleList([_Couche(d, d_ff, tetes, dropout, False) for _ in range(2 * blocs)])
        else:
            self.blocs1 = nn.ModuleList([_Couche(d, d_ff, tetes, dropout, True) for _ in range(blocs)])
            self.blocs2 = nn.ModuleList([_Couche(d, d_ff, tetes, dropout, True) for _ in range(2 * blocs)])
        self.sortie = nn.Sequential(nn.Linear(2 * d, 512), nn.ReLU(), nn.Dropout(dropout), nn.Linear(512, 256),
                                    nn.ReLU(), nn.Dropout(dropout), nn.Linear(256, 1))
        self._reg = torch.zeros(())

    def forward(self, q, c, r):
        c = c.long()
        rr = r.clamp(min=0).long()
        ce = moyenne_kc(self.c_emb, c)
        cd = moyenne_kc(self.c_diff, c)
        mu, vec, mu_id = self.diff(q.long())
        qe = ce + mu * cd
        qa = self.r_emb(rr) + ce + mu * (self.r_diff(rr) + cd)
        if vec is not None:
            qe, qa = qe + vec, qa + vec
        self._reg = self.l2 * (mu_id ** 2).sum()
        if self.simple:
            x, y = qe + self.pos(qe), qa + self.pos(qa)
            for bloc in self.blocs2:
                x = bloc(0, x, x, y)
        else:
            x, y = qe, qa
            for bloc in self.blocs1:
                y = bloc(1, y, y, y)
            premier = True
            for bloc in self.blocs2:
                if premier:
                    x = bloc(1, x, x, x, appliquer_ff=False)
                else:
                    x = bloc(0, x, x, y)
                premier = not premier
        return self.sortie(torch.cat([x, qe], -1)).squeeze(-1)

    def regularisation(self) -> torch.Tensor:
        return self._reg


# ---------------------------------------------------------------- fabrique


def creer(nom: str, n_q: int, n_kc: int, texte: np.ndarray | None = None, id_drop: float = 0.0,
          d: int = 128) -> nn.Module:
    if source_texte(nom) is not None and texte is None:
        raise ValueError(f"{nom} demande un plongement de texte")
    if nom == "constante":
        return ItemPFA(n_q, n_kc, item=False, pfa=False)
    if nom == "item":
        return ItemPFA(n_q, n_kc, item=True, pfa=False, id_drop=id_drop)
    if nom == "pfa":
        return ItemPFA(n_q, n_kc, item=False, pfa=True)
    if nom == "pfa_item":
        return ItemPFA(n_q, n_kc, item=True, pfa=True, id_drop=id_drop)
    if nom in ("pfa_texte", "pfa_texte_xes"):
        return ItemPFA(n_q, n_kc, item=False, pfa=True, texte=texte)
    if nom == "bkt":
        return BKT(n_kc)
    if nom == "dkt":
        return DKT(n_kc, d)
    if nom == "sakt":
        return SAKT(n_kc, d)
    if nom == "akt":
        return AKT(n_q, n_kc, d, id_drop=id_drop)
    if nom in ("akt_texte", "akt_texte_xes"):
        return AKT(n_q, n_kc, d, avec_id=False, texte=texte)
    if nom == "akt_id_texte":
        return AKT(n_q, n_kc, d, avec_id=True, texte=texte, id_drop=id_drop)
    if nom == "simplekt":
        return AKT(n_q, n_kc, d, id_drop=id_drop, simple=True)
    raise ValueError(nom)
