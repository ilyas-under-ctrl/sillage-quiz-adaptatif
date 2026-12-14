"""Fait répondre un modèle (plusieurs échantillons) aux items pilotes.

    python -m ml.foule.executer --modele Qwen/Qwen3-0.6B
    python -m ml.foule.executer --modele Qwen/Qwen3-4B --quant4

Reprenable : les paires (modèle, banque, question, échantillon) déjà présentes
dans le journal JSONL sont sautées. HF_HOME est forcé sur ml/cache_hf AVANT
l'import de transformers. La mémoire GPU du processus est plafonnée
(``--vram-max``, 3 Gio par défaut) car le GPU est partagé.
"""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
os.environ.setdefault("HF_HOME", str(RACINE / "ml" / "cache_hf"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # le transfert Xet calait ici
# Chargement des poids sans pool de threads : sous forte pression mémoire
# (RAM partagée), la lecture parallèle des safetensors mappés plantait
# (« access violation » / « paging file is too small »).
os.environ.setdefault("HF_DEACTIVATE_ASYNC_LOAD", "1")

from . import journal  # noqa: E402
from .banques import pilote_annales, pilote_xes  # noqa: E402
from .invites import RELANCE, messages  # noqa: E402
from .reponses import corriger  # noqa: E402

JOURNAL = RACINE / "ml" / "sorties" / "foule" / "pilote_reponses.jsonl"


def charger(modele: str, quant4: bool, vram_max: float):
    import torch
    from huggingface_hub import snapshot_download
    from transformers import AutoModelForCausalLM, AutoTokenizer

    libre, total = torch.cuda.mem_get_info()
    print(f"GPU libre avant chargement : {libre / 2**30:.2f} / {total / 2**30:.2f} Gio")
    if libre < (vram_max + 0.5) * 2**30:
        raise SystemExit("Pas assez de VRAM libre : on n'empiète pas sur l'autre entraînement.")
    torch.cuda.set_per_process_memory_fraction(vram_max * 2**30 / total)

    chemin = snapshot_download(
        modele,
        allow_patterns=["*.safetensors", "*.json", "*.txt", "*.model", "*.tiktoken", "merges.txt"],
    )
    tok = AutoTokenizer.from_pretrained(chemin)
    tok.padding_side = "left"
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    options = {"dtype": torch.bfloat16, "device_map": {"": 0}}
    if quant4:
        from transformers import BitsAndBytesConfig

        options["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_use_double_quant=True,
        )
    mod = AutoModelForCausalLM.from_pretrained(chemin, **options).eval()
    print(f"Poids chargés : {torch.cuda.memory_allocated() / 2**30:.2f} Gio")
    return tok, mod


def invite(tok, item) -> str:
    return tok.apply_chat_template(
        messages(item), tokenize=False, add_generation_prompt=True, enable_thinking=False
    )


def generer(tok, mod, textes, max_new, temperature):
    """Génère pour un lot ; en cas de dépassement du plafond VRAM, coupe le
    lot en deux et recommence (les invites longues coûtent plus de cache KV)."""
    import torch

    try:
        return _generer(tok, mod, textes, max_new, temperature)
    except torch.OutOfMemoryError:
        if len(textes) == 1:
            raise
    # Hors du bloc except : la trace de l'exception retiendrait sinon les
    # tenseurs du lot raté, et la moitié échouerait à son tour.
    import gc

    gc.collect()
    torch.cuda.empty_cache()
    moitie = len(textes) // 2
    return (generer(tok, mod, textes[:moitie], max_new, temperature)
            + generer(tok, mod, textes[moitie:], max_new, temperature))


def _generer(tok, mod, textes, max_new, temperature):
    """Renvoie (texte, n_jetons, tronqué) par entrée du lot."""
    import torch

    enc = tok(textes, return_tensors="pt", padding=True, add_special_tokens=False).to(mod.device)
    options = {"max_new_tokens": max_new, "pad_token_id": tok.pad_token_id}
    if temperature > 0:
        options |= {"do_sample": True, "temperature": temperature, "top_p": 1.0, "top_k": 0}
    else:
        options |= {"do_sample": False, "temperature": None, "top_p": None, "top_k": None}
    with torch.inference_mode():
        sortie = mod.generate(**enc, **options)
    nouveaux = sortie[:, enc["input_ids"].shape[1] :]
    resultats = []
    fins = {tok.eos_token_id, tok.pad_token_id} | set(
        mod.generation_config.eos_token_id
        if isinstance(mod.generation_config.eos_token_id, list)
        else [mod.generation_config.eos_token_id]
    )
    for ligne in nouveaux.tolist():
        utiles = [t for t in ligne if t not in fins]
        n = len(utiles)
        fini = any(t in fins for t in ligne)
        resultats.append((tok.decode(utiles, skip_special_tokens=True), n, not fini))
    return resultats


def executer(args) -> None:
    import torch

    items = pilote_xes(args.n)[0] + pilote_annales(args.n)[0]
    if args.limite:
        items = items[: args.limite // 2] + items[-(args.limite - args.limite // 2) :]
    nom = args.modele.split("/")[-1] + ("-nf4" if args.quant4 else "")
    restants = journal.a_faire(items, nom, args.echantillons, journal.deja_faits(args.journal))
    print(f"{nom} : {len(restants)} générations à faire ({len(items)} items × {args.echantillons})")
    if not restants:
        return
    tok, mod = charger(args.modele, args.quant4, args.vram_max)
    torch.cuda.reset_peak_memory_stats()
    # Lots de longueurs voisines : moins de bourrage à gauche.
    restants.sort(key=lambda p: len(invite(tok, p[0])))
    t0, jetons = time.time(), 0
    for debut in range(0, len(restants), args.lot):
        lot = restants[debut : debut + args.lot]
        torch.manual_seed(args.graine + debut)
        textes = [invite(tok, it) for it, _ in lot]
        sorties = generer(tok, mod, textes, args.max_new, args.temperature)
        lignes = []
        relances = []
        for (it, s), (texte, n, tronque) in zip(lot, sorties):
            reponse, juste = corriger(it, texte)
            jetons += n
            ligne = {
                "modele": nom, "banque": it["banque"], "id": str(it["id"]), "echantillon": s,
                "format": it["format"], "reponse": reponse, "juste": juste,
                "chance": it["chance"], "n_jetons": n, "tronque": tronque,
                "relance": False, "texte": texte[-1500:],
            }
            if reponse is None:
                relances.append((len(lignes), it, texte))
            lignes.append(ligne)
        if relances:
            # Continuation forcée courte et gloutonne : « Réponse finale : »
            suites = generer(
                tok, mod,
                [invite(tok, it) + texte + RELANCE[it["langue"]] for _, it, texte in relances],
                12, 0.0,
            )
            for (i, it, texte), (suite, _, _) in zip(relances, suites):
                complet = texte + RELANCE[it["langue"]] + suite
                reponse, juste = corriger(it, complet)
                lignes[i] |= {"reponse": reponse, "juste": juste, "relance": True,
                              "texte": complet[-1500:]}
        journal.ajouter(args.journal, lignes)
        ecoule = time.time() - t0
        print(
            f"  {debut + len(lot)}/{len(restants)}  {jetons / ecoule:.0f} jetons/s  "
            f"pic {torch.cuda.max_memory_allocated() / 2**30:.2f} Gio  {ecoule / 60:.1f} min",
            flush=True,
        )
    print(f"Terminé en {(time.time() - t0) / 60:.1f} min, pic VRAM "
          f"{torch.cuda.max_memory_allocated() / 2**30:.2f} Gio (alloué), "
          f"{torch.cuda.max_memory_reserved() / 2**30:.2f} Gio (réservé)")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--modele", required=True)
    p.add_argument("--quant4", action="store_true")
    p.add_argument("--echantillons", type=int, default=3)
    p.add_argument("--temperature", type=float, default=0.7)
    p.add_argument("--max-new", type=int, default=384)
    p.add_argument("--lot", type=int, default=8)
    p.add_argument("--n", type=int, default=60, help="items pilotes par banque")
    p.add_argument("--limite", type=int, default=0, help="essai rapide : nombre d'items")
    p.add_argument("--vram-max", type=float, default=3.0, help="Gio")
    p.add_argument("--graine", type=int, default=0)
    p.add_argument("--journal", type=Path, default=JOURNAL)
    executer(p.parse_args())


if __name__ == "__main__":
    main()
