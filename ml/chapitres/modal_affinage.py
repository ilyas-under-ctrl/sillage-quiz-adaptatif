"""Encodeur affiné (multilingual-e5-base + tête de classification) et plongements gelés d'un
modèle plus grand, calculés sur un GPU Modal ; tout le reste tourne en local sur CPU.

Le poste local construit les textes, les étiquettes et les plis (ml.chapitres.donnees), envoie un
appel par pli, et reçoit les probabilités HORS PLI : les métriques sont calculées en local avec le
même code que les autres modèles (ml.chapitres.evaluer).

    python -m modal run ml/chapitres/modal_affinage.py --mode essai          # 1 pli, 1 époque : mesure le temps
    python -m modal run ml/chapitres/modal_affinage.py --mode affiner        # 5 plis en parallèle
    python -m modal run ml/chapitres/modal_affinage.py --mode encoder        # e5-large-instruct gelé

Limites : GPU L4, 30 min par appel au plus, conteneur éteint 30 s après le dernier appel.
Chaque exécution affiche les secondes GPU (côté conteneur et côté poste) et le coût estimé.
Prix GPU par seconde (modal.com/pricing, lus le 14/12/2026) : voir PRIX.
"""

import os
import sys
import time
from pathlib import Path

import modal

PRIX = {"T4": 0.000150, "L4": 0.000206}
GPU = "L4"
MODELE = "intfloat/multilingual-e5-base"
MODELE_GELE = "intfloat/multilingual-e5-large-instruct"

app = modal.App("sillage-chapitres")
image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("torch==2.6.0", "transformers>=4.45,<5", "numpy", "huggingface_hub[hf_transfer]", "sentencepiece")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1", "HF_HOME": "/cache/hf"})
)
cache = modal.Volume.from_name("sillage-chapitres-cache", create_if_missing=True)
REGLAGES = dict(image=image, gpu=GPU, volumes={"/cache": cache}, timeout=30 * 60, scaledown_window=30,
                max_containers=5, secrets=[modal.Secret.from_name("huggingface-secret")])


def _entrainer(textes_tr, y_tr, textes_va, y_va, masque_va, textes_te, n_classes, epoques, patience,
               lot=16, max_len=384, lr_encodeur=3e-5, lr_tete=1e-3, graine=0, modele=MODELE, appareil=None):
    """Boucle d'affinage partagée (conteneur GPU ou test CPU). Perte d'entropie croisée pondérée par
    classe (inverse de la fréquence, plafonnée à 10). Arrêt précoce sur l'exactitude « dans la
    matière » de la validation interne (égalité : perte de validation la plus basse)."""
    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer, get_linear_schedule_with_warmup

    torch.manual_seed(graine)
    appareil = appareil or ("cuda" if torch.cuda.is_available() else "cpu")
    tok = AutoTokenizer.from_pretrained(modele)
    encodeur = AutoModel.from_pretrained(modele).to(appareil)
    tete = torch.nn.Sequential(torch.nn.Dropout(0.1), torch.nn.Linear(encodeur.config.hidden_size, n_classes)).to(appareil)
    compte = np.bincount(y_tr, minlength=n_classes).astype(np.float64)
    poids = np.where(compte > 0, len(y_tr) / (np.maximum(compte, 1) * max((compte > 0).sum(), 1)), 0.0)
    poids = torch.tensor(np.clip(poids, 0, 10), dtype=torch.float32, device=appareil)
    perte_fn = torch.nn.CrossEntropyLoss(weight=poids)
    optim = torch.optim.AdamW([{"params": encodeur.parameters(), "lr": lr_encodeur},
                               {"params": tete.parameters(), "lr": lr_tete}], weight_decay=0.01)
    pas = epoques * ((len(textes_tr) + lot - 1) // lot)
    planif = get_linear_schedule_with_warmup(optim, int(0.1 * pas), pas)
    bf16 = appareil == "cuda"

    def logits(textes):
        e = tok(["passage: " + t for t in textes], padding=True, truncation=True, max_length=max_len,
                return_tensors="pt").to(appareil)
        with torch.autocast(appareil, dtype=torch.bfloat16, enabled=bf16):
            h = encodeur(**e).last_hidden_state
            m = e["attention_mask"].unsqueeze(-1).to(h.dtype)
            return tete(((h * m).sum(1) / m.sum(1)).float()).float()

    def probas(textes):
        encodeur.eval(); tete.eval()
        out = []
        with torch.inference_mode():
            for i in range(0, len(textes), lot * 2):
                out.append(torch.softmax(logits(textes[i:i + lot * 2]), -1).cpu().numpy())
        encodeur.train(); tete.train()
        return np.concatenate(out) if out else np.zeros((0, n_classes), np.float32)

    rng = np.random.default_rng(graine)
    yt = torch.tensor(y_tr)
    meilleur, etat, histoire, sans_progres = (-1.0, 0.0), None, [], 0
    encodeur.train(); tete.train()
    for ep in range(epoques):
        ordre = rng.permutation(len(textes_tr))
        total = 0.0
        for i in range(0, len(ordre), lot):
            idx = ordre[i:i + lot]
            perte = perte_fn(logits([textes_tr[j] for j in idx]), yt[idx].to(appareil))
            optim.zero_grad()
            perte.backward()
            torch.nn.utils.clip_grad_norm_(list(encodeur.parameters()) + list(tete.parameters()), 1.0)
            optim.step()
            planif.step()
            total += float(perte) * len(idx)
        ligne = {"epoque": ep + 1, "perte": total / len(ordre)}
        if textes_va:
            P = probas(textes_va)
            Pm = np.where(masque_va, P, 0)
            acc = float(np.mean(Pm.argmax(1) == np.asarray(y_va)))
            pv = float(-np.mean(np.log(np.maximum(P[np.arange(len(y_va)), y_va], 1e-9))))
            ligne.update(exactitude_val=acc, perte_val=pv)
            if (acc, -pv) > meilleur:
                meilleur, sans_progres = (acc, -pv), 0
                etat = ({k: v.detach().cpu().clone() for k, v in encodeur.state_dict().items()},
                        {k: v.detach().cpu().clone() for k, v in tete.state_dict().items()}, ep + 1)
            else:
                sans_progres += 1
        histoire.append(ligne)
        print(ligne, flush=True)
        if textes_va and sans_progres >= patience:
            break
    meilleure_epoque = len(histoire)
    if etat is not None:
        encodeur.load_state_dict(etat[0]); tete.load_state_dict(etat[1]); meilleure_epoque = etat[2]
    res = {"probas_te": probas(textes_te), "probas_va": probas(textes_va) if textes_va else None,
           "histoire": histoire, "meilleure_epoque": meilleure_epoque}
    return res


@app.function(**REGLAGES)
def affiner_pli(donnees: dict) -> dict:
    import torch
    debut = time.time()
    res = _entrainer(**donnees)
    res["secondes_conteneur"] = time.time() - debut
    res["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"
    cache.commit()
    return res


@app.function(**REGLAGES)
def encoder_gele(textes: list, prefixe: str, max_len: int = 512, lot: int = 32) -> dict:
    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer

    debut = time.time()
    tok = AutoTokenizer.from_pretrained(MODELE_GELE)
    modele = AutoModel.from_pretrained(MODELE_GELE, torch_dtype=torch.float16).to("cuda").eval()
    ordre = np.argsort([len(t) for t in textes])
    sortie = np.zeros((len(textes), modele.config.hidden_size), np.float32)
    with torch.inference_mode():
        for i in range(0, len(textes), lot):
            idx = ordre[i:i + lot]
            e = tok([prefixe + textes[j] for j in idx], padding=True, truncation=True, max_length=max_len,
                    return_tensors="pt").to("cuda")
            h = modele(**e).last_hidden_state.float()
            m = e["attention_mask"].unsqueeze(-1).float()
            sortie[idx] = torch.nn.functional.normalize((h * m).sum(1) / m.sum(1), dim=-1).cpu().numpy()
    cache.commit()
    return {"vecteurs": sortie, "secondes_conteneur": time.time() - debut}


PREFIXE_GELE = "Instruct: Identify the school chapter (maths, physics or chemistry) of this exam question\nQuery: "


def _texte_modele(t: str) -> str:
    return t.replace("$", " ")


@app.local_entrypoint()
def main(mode: str = "essai", epoques: int = 12, patience: int = 3):
    import numpy as np

    racine = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(racine))
    from ml.chapitres import donnees as D

    jeu = D.Jeu()
    textes = [_texte_modele(t) for t in jeu.textes("enonce_dabord")]
    masque = jeu.masque_matiere()
    D.CACHE.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    if mode == "encoder":
        res = encoder_gele.remote([_texte_modele(t) for t in jeu.textes("complet")], PREFIXE_GELE)
        np.savez_compressed(D.CACHE / "e5l_instruct.npz", vecteurs=res["vecteurs"], cles=np.array(jeu.cles))
        sec_c, sec_p = res["secondes_conteneur"], time.time() - t0
    else:
        essai = mode == "essai"
        appels = []
        for p in range(1 if essai else D.N_PLIS):
            tr, te = np.flatnonzero(jeu.plis != p), np.flatnonzero(jeu.plis == p)
            itr, iva = D.separation_interne(tr, jeu.y, jeu.groupes)
            appels.append(dict(textes_tr=[textes[i] for i in itr], y_tr=jeu.y[itr],
                               textes_va=[textes[i] for i in iva], y_va=jeu.y[iva], masque_va=masque[iva],
                               textes_te=[textes[i] for i in te], n_classes=len(jeu.codes),
                               epoques=1 if essai else epoques, patience=patience, graine=p))
        resultats = list(affiner_pli.map(appels))
        P = np.full((len(jeu), len(jeu.codes)), np.nan, np.float32)
        info = []
        for p, r in enumerate(resultats):
            P[jeu.plis == p] = r["probas_te"]
            info.append({"pli": p, "meilleure_epoque": r["meilleure_epoque"], "histoire": r["histoire"],
                         "secondes_conteneur": r["secondes_conteneur"], "gpu": r["gpu"]})
            print(f"pli {p} : meilleure époque {r['meilleure_epoque']}, {r['secondes_conteneur']:.0f} s ({r['gpu']})")
        if not essai:
            np.savez_compressed(D.CACHE / "e5b_affine_hors_pli.npz", probas=P, cles=np.array(jeu.cles),
                                plis=jeu.plis)
        sec_c = sum(r["secondes_conteneur"] for r in resultats)
        sec_p = time.time() - t0
        D.ecrire_json(D.CACHE / f"e5b_affine_{mode}.json", {"plis": info, "secondes_conteneur": sec_c})
    # Facturation : du démarrage du conteneur à son extinction (≈ secondes côté poste + 30 s
    # d'attente par conteneur) ; on affiche les deux bornes.
    n_conteneurs = 1 if mode in ("essai", "encoder") else D.N_PLIS
    haut = n_conteneurs * (sec_p + 30)  # chaque conteneur facturé au pire du lancement à l'extinction
    print(f"[{mode}] secondes GPU conteneur : {sec_c:.0f} ; mur côté poste : {sec_p:.0f} s ; "
          f"coût estimé {sec_c * PRIX[GPU]:.3f} $ (borne haute {haut * PRIX[GPU]:.3f} $, GPU {GPU})")
