"""Diagnostic préalable du cross-encodeur (val et DEV seulement, jamais TEST) : tête <s> contre tête
moyenne pour e5-base (plongements de mots gelés), et camembert-base entièrement affiné. Entraînement
sur les retours v1, graine 0, 12 époques au plus, patience 4 ; l'AP DEV par époque est affichée à
titre de diagnostic. Journal : ml/sorties/logs/fuites_essai_tetes.log.

    .venv-ml\\Scripts\\python.exe -m ml.fuites.essai_tetes [e5_cls e5_moyenne camembert_moyenne]
"""

from __future__ import annotations

import gc
import sys
import time

from . import croise as X
from . import donnees as D
from . import metriques as M
from .modeles import chemin_modele

CONFIGS = {"e5_cls": ("intfloat/multilingual-e5-base", "cls", True),
           "e5_moyenne": ("intfloat/multilingual-e5-base", "moyenne", True),
           "camembert_moyenne": ("almanach/camembert-base", "moyenne", False)}


def main(noms: list[str]) -> None:
    import torch

    d = D.charger()
    tr = [x for x in d.train if x.source == "v1"]
    va = [x for x in d.val if x.source == "v1"]
    for nom in noms or list(CONFIGS):
        base, tete, geler = CONFIGS[nom]
        t = time.time()
        tok, m = X.charger(chemin_modele(base), "cuda", tete)
        info = X.entrainer(m, tok, tr, va, "cuda", graine=0, epoques=12, patience=4, lr=3e-5, lot=8,
                           accumulation=2, geler=geler, suivi=d.dev)
        s = X.probas(m, tok, d.dev, "cuda")
        print(nom, "AP val", round(info["meilleure_ap_val"], 3), "DEV AP", round(M.auc_pr([x.fuite for x in d.dev], s), 3),
              "hist", [(h["epoque"], round(h["perte"], 3), round(h["ap_val"], 3), round(h["suivi"], 3))
                       for h in info["historique"]], round(time.time() - t), "s", flush=True)
        del m
        gc.collect()
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main(sys.argv[1:])
