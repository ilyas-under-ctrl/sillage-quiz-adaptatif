"""Boucle d'entraînement commune : Adam, perte logistique sur les positions notées,
arrêt précoce sur l'AUC de validation, graines fixées."""

from __future__ import annotations

import copy
import random
import time
from dataclasses import dataclass

import numpy as np
import torch
import torch.nn.functional as F

from .donnees import Tenseurs
from .metriques import auc


def fixer_graines(graine: int) -> None:
    random.seed(graine)
    np.random.seed(graine)
    torch.manual_seed(graine)
    torch.cuda.manual_seed_all(graine)


@dataclass
class Config:
    lr: float = 1e-3
    lot: int = 128
    epoques_max: int = 30
    patience: int = 4
    minutes_max: float = 60.0
    clip: float = 10.0
    bf16: bool = False  # autocast bfloat16 (modèles à attention, pour tenir le budget GPU)


class SurGPU:
    """Tenseurs d'un jeu entier, posés une fois sur l'appareil (quelques dizaines de Mo)."""

    def __init__(self, t: Tenseurs, appareil: str):
        self.q = torch.from_numpy(t.q).to(appareil)
        self.c = torch.from_numpy(t.c).to(appareil)
        self.r = torch.from_numpy(t.r).to(appareil)
        self.ev = torch.from_numpy(t.evalue).to(appareil)
        self.n = len(t)

    def lot(self, idx):
        return self.q[idx].long(), self.c[idx].long(), self.r[idx].long(), self.ev[idx]


@torch.no_grad()
def predire(modele, donnees: SurGPU, lot: int = 256, bf16: bool = False) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Renvoie (réponses, probabilités, question cible) des positions notées."""
    modele.eval()
    ys, ps, qs = [], [], []
    for a in range(0, donnees.n, lot):
        idx = torch.arange(a, min(a + lot, donnees.n), device=donnees.q.device)
        q, c, r, ev = donnees.lot(idx)
        if not ev.any():
            continue
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=bf16 and q.is_cuda):
            logits = modele(q, c, r)
        p = torch.sigmoid(logits.float())
        ys.append(r[ev].cpu().numpy())
        ps.append(p[ev].cpu().numpy())
        qs.append((q[ev] - 1).cpu().numpy())
    if not ys:
        return np.zeros(0), np.zeros(0), np.zeros(0, dtype=np.int64)
    return np.concatenate(ys), np.concatenate(ps), np.concatenate(qs)


def entrainer(modele, app: SurGPU, val: SurGPU, cfg: Config, journal=print, graine: int = 0) -> dict:
    """Entraîne `modele` en place ; recharge le meilleur état (AUC de validation) à la fin."""
    fixer_graines(graine)
    opt = torch.optim.Adam(modele.parameters(), lr=cfg.lr)
    meilleur, meilleure_epoque, etat = -1.0, -1, None
    debut = time.time()
    gen = torch.Generator(device="cpu").manual_seed(graine)
    epoque = 0
    for epoque in range(1, cfg.epoques_max + 1):
        modele.train()
        ordre = torch.randperm(app.n, generator=gen).to(app.q.device)
        pertes = []
        t0 = time.time()
        for a in range(0, app.n, cfg.lot):
            q, c, r, ev = app.lot(ordre[a:a + cfg.lot])
            if not ev.any():
                continue
            with torch.autocast("cuda", dtype=torch.bfloat16, enabled=cfg.bf16 and q.is_cuda):
                logits = modele(q, c, r)
            perte = F.binary_cross_entropy_with_logits(logits[ev].float(), r[ev].float())
            if hasattr(modele, "regularisation"):
                perte = perte + modele.regularisation()
            opt.zero_grad(set_to_none=True)
            perte.backward()
            if cfg.clip:
                torch.nn.utils.clip_grad_norm_(modele.parameters(), cfg.clip)
            opt.step()
            pertes.append(perte.item())
        y, p, _ = predire(modele, val, bf16=cfg.bf16)
        a_val = auc(y, p)
        journal(f"  époque {epoque:2d}  perte {np.mean(pertes):.4f}  AUC val {a_val:.4f}  ({time.time() - t0:.0f} s)")
        if a_val > meilleur + 1e-5:
            meilleur, meilleure_epoque = a_val, epoque
            etat = copy.deepcopy({k: v.detach().cpu() for k, v in modele.state_dict().items()})
        elif epoque - meilleure_epoque >= cfg.patience:
            break
        if (time.time() - debut) / 60 > cfg.minutes_max:
            journal("  limite de temps atteinte")
            break
    if etat is not None:
        modele.load_state_dict(etat)
    return {"auc_val": meilleur, "meilleure_epoque": meilleure_epoque, "epoques": epoque,
            "secondes": round(time.time() - debut, 1)}
