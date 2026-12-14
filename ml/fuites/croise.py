"""Cross-encodeur affiné : un encodeur pré-entraîné lit d'un bloc la bonne option, l'option choisie,
le retour, puis les propositions et l'énoncé, et rend un logit de fuite. Modèle retenu (choix sur
val/DEV, voir executer.py) : almanach/camembert-base entièrement affiné, tête sur la moyenne des états.

- Entrée : segment 1 = « Bonne réponse / Option choisie / Retour » (jamais tronqué), segment 2 =
  propositions puis contexte et énoncé (tronqué en premier, par la fin).
- Perte : entropie croisée binaire pondérée (pos_weight = négatifs / positifs de l'entraînement).
- Mémoire (RTX 4060 partagée, ~3 Go libres) : précision mixte fp16, petits lots avec accumulation,
  pas de chargeur parallèle ; option geler=True pour figer la matrice des plongements de mots
  (indispensable pour e5-base, 250 k × 768).
- Arrêt précoce sur la précision moyenne de la validation ARGENT (questions d'entraînement
  réservées) ; le meilleur état n'est gardé que pour les paramètres entraînables.
"""

from __future__ import annotations

import math
import random
import time
from pathlib import Path

import numpy as np

from .donnees import Exemple
from .metriques import auc_pr

MAX_LEN = 384


def texte_paire(x: Exemple) -> tuple[str, str]:
    premier = (f"Bonne réponse : {x.options[x.bonne]}\nOption choisie : {x.options[x.option]}\n"
               f"Retour : {x.retour}")
    props = " ; ".join(f"{chr(65 + i)}) {o}" for i, o in enumerate(x.options))
    second = f"Propositions : {props}\nQuestion : {(x.contexte + ' ') if x.contexte else ''}{x.enonce}"
    return premier, second


def coder(tok, ex: list[Exemple], max_len: int = MAX_LEN):
    a, b = zip(*(texte_paire(x) for x in ex))
    return tok(list(a), list(b), truncation="only_second", max_length=max_len, padding=True, return_tensors="pt")


def geler_plongements(modele) -> int:
    """Gèle la matrice des plongements de mots ; rend le nombre de paramètres entraînables."""
    modele.get_input_embeddings().weight.requires_grad_(False)
    return sum(p.numel() for p in modele.parameters() if p.requires_grad)


def classe_moyenne():
    """Encodeur + couche linéaire sur la moyenne masquée des états (le regroupement avec lequel e5
    est pré-entraîné, au lieu du jeton <s> de la tête Hugging Face). Écrit : l'encodeur au format
    Hugging Face, la tête dans tete.pt."""
    import types

    import torch

    class ClassifieurMoyenne(torch.nn.Module):
        def __init__(self, encodeur):
            super().__init__()
            self.encodeur = encodeur
            self.abandon = torch.nn.Dropout(0.1)
            self.tete = torch.nn.Linear(encodeur.config.hidden_size, 1)

        def get_input_embeddings(self):
            return self.encodeur.get_input_embeddings()

        def forward(self, input_ids, attention_mask, **autres):
            h = self.encodeur(input_ids=input_ids, attention_mask=attention_mask, **autres).last_hidden_state
            m = attention_mask.unsqueeze(-1).to(h.dtype)
            moyenne = (h * m).sum(1) / m.sum(1).clamp(min=1)
            return types.SimpleNamespace(logits=self.tete(self.abandon(moyenne)))

        def save_pretrained(self, dossier):
            Path(dossier).mkdir(parents=True, exist_ok=True)
            self.encodeur.save_pretrained(dossier)
            torch.save(self.tete.state_dict(), Path(dossier) / "tete.pt")

    return ClassifieurMoyenne


def charger(chemin: str, appareil: str, tete: str = "moyenne"):
    """tete="moyenne" (défaut) ou "cls" (tête de classification Hugging Face sur <s>). Un point de
    contrôle qui contient tete.pt est toujours relu avec la tête moyenne."""
    import torch
    from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(chemin)
    # poids maîtres en fp32 (le point de contrôle est écrit en fp16) ; fp16 seulement via autocast
    if tete == "moyenne" or (Path(chemin) / "tete.pt").exists():
        modele = classe_moyenne()(AutoModel.from_pretrained(chemin, dtype=torch.float32, add_pooling_layer=False))
        if (Path(chemin) / "tete.pt").exists():
            modele.tete.load_state_dict(torch.load(Path(chemin) / "tete.pt", map_location="cpu"))
        modele.tete.float()
    else:
        modele = AutoModelForSequenceClassification.from_pretrained(chemin, num_labels=1, dtype=torch.float32)
    return tok, modele.to(appareil)


def fixer_graine(graine: int) -> None:
    import torch

    random.seed(graine)
    np.random.seed(graine)
    torch.manual_seed(graine)
    torch.cuda.manual_seed_all(graine)


def probas(modele, tok, ex: list[Exemple], appareil: str, lot: int = 16, max_len: int = MAX_LEN) -> np.ndarray:
    import torch

    modele.eval()
    ordre = np.argsort([len(x.retour) + len(x.enonce) for x in ex])
    sortie = np.zeros(len(ex), np.float32)
    with torch.inference_mode(), torch.autocast(appareil, dtype=torch.float16, enabled=appareil == "cuda"):
        for i in range(0, len(ex), lot):
            idx = ordre[i:i + lot]
            entree = coder(tok, [ex[j] for j in idx], max_len).to(appareil)
            sortie[idx] = torch.sigmoid(modele(**entree).logits.float().squeeze(-1)).cpu().numpy()
    return sortie


def entrainer(modele, tok, train: list[Exemple], val: list[Exemple] | None, appareil: str, graine: int = 0,
              epoques: int = 5, patience: int = 2, lr: float = 3e-5, lot: int = 8, accumulation: int = 2,
              max_len: int = MAX_LEN, pas_max: int | None = None, geler: bool = True, suivi=None,
              journal=print) -> dict:
    """Entraîne en place (geler : matrice des plongements de mots gelée). Avec val : arrêt précoce sur la précision moyenne de val et retour au
    meilleur état ; sans val : nombre d'époques fixe. Rend l'historique."""
    import torch

    fixer_graine(graine)
    if geler:
        geler_plongements(modele)
    params = [p for p in modele.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.01)
    y = np.array([x.fuite for x in train], float)
    pos_weight = torch.tensor([(1 - y).sum() / max(y.sum(), 1)], device=appareil)
    perte_f = torch.nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    pas_par_epoque = math.ceil(len(train) / (lot * accumulation))
    total = pas_par_epoque * epoques
    echauffement = max(1, int(0.1 * total))
    plan = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / echauffement) * min(1.0, max(0.0, (total - s) / max(1, total - echauffement))))
    echelle = torch.amp.GradScaler("cuda", enabled=appareil == "cuda")
    rng = np.random.default_rng(graine)
    noms = [n for n, p in modele.named_parameters() if p.requires_grad]
    meilleur, etat, sans_progres, historique, pas = -1.0, None, 0, [], 0
    for epoque in range(epoques):
        modele.train()
        debut, pertes = time.time(), []
        ordre = rng.permutation(len(train))
        opt.zero_grad(set_to_none=True)
        for i in range(0, len(ordre), lot):
            idx = ordre[i:i + lot]
            entree = coder(tok, [train[j] for j in idx], max_len).to(appareil)
            cible = torch.tensor(y[idx], dtype=torch.float32, device=appareil)
            with torch.autocast(appareil, dtype=torch.float16, enabled=appareil == "cuda"):
                logits = modele(**entree).logits.float().squeeze(-1)
            perte = perte_f(logits, cible) / accumulation
            echelle.scale(perte).backward()
            pertes.append(float(perte) * accumulation)
            if (i // lot + 1) % accumulation == 0 or i + lot >= len(ordre):
                echelle.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(params, 1.0)
                echelle.step(opt)
                echelle.update()
                opt.zero_grad(set_to_none=True)
                plan.step()
                pas += 1
                if pas_max and pas >= pas_max:
                    return {"historique": historique, "pas": pas, "perte": float(np.mean(pertes))}
        ligne = {"epoque": epoque + 1, "perte": float(np.mean(pertes)), "secondes": round(time.time() - debut, 1)}
        if val:
            ap = auc_pr([x.fuite for x in val], probas(modele, tok, val, appareil, max_len=max_len))
            ligne["ap_val"] = ap
            if suivi:  # diagnostic seulement (n'influe sur aucun choix) : AP d'un autre jeu à chaque époque
                ligne["suivi"] = auc_pr([x.fuite for x in suivi], probas(modele, tok, suivi, appareil, max_len=max_len))
            if ap > meilleur:
                meilleur, sans_progres = ap, 0
                etat = {n: p.detach().to("cpu", copy=True) for n, p in modele.named_parameters() if n in noms}
            else:
                sans_progres += 1
        historique.append(ligne)
        journal(f"    époque {ligne['epoque']} : perte {ligne['perte']:.4f}"
                + (f", AP val {ligne['ap_val']:.3f}" if val else "") + f" ({ligne['secondes']} s)")
        if val and sans_progres >= patience:
            break
    if etat is not None:
        with torch.no_grad():
            for n, p in modele.named_parameters():
                if n in etat:
                    p.copy_(etat[n].to(p.device))
    return {"historique": historique, "meilleure_ap_val": meilleur if val else None, "pas": pas}
