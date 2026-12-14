"""Classe simulée sur un GPU Modal (vLLM), avec reprise et plafond de dépense.

Le poste local prépare les invites (ml.foule.classe), les envoie par paquets à un conteneur
GPU, puis écrit les réponses dans ml/sorties/foule/classe_<banque>_<modèle>.jsonl. Relancer la
même commande reprend là où le fichier s'arrête. Le conteneur s'éteint 60 s après le dernier
paquet ; rien ne reste allumé.

    python -m modal run ml/foule/modal_app.py --banque naep12 --modele Qwen/Qwen3-4B --limite 8   # essai
    python -m modal run ml/foule/modal_app.py --banque naep12 --modele google/gemma-2-9b-it
    python -m modal run ml/foule/modal_app.py --banque annales --modele google/gemma-2-9b-it

Le secret Modal « huggingface-secret » est toujours joint (modèles sous licence, comme Gemma).
Prix GPU lus sur modal.com/pricing le 14/12/2026 (par seconde) : voir PRIX.
"""

import os
import sys
import time
from pathlib import Path

import modal

PRIX = {"T4": 0.000150, "L4": 0.000206, "A10": 0.000275, "L40S": 0.000553, "A100-80GB": 0.000747}

app = modal.App("sillage-foule")
image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("vllm", "huggingface_hub[hf_transfer]")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1", "HF_HOME": "/cache/hf"})
)
cache = modal.Volume.from_name("sillage-foule-cache", create_if_missing=True)


def _charger(self) -> None:
    import vllm
    from vllm import LLM

    debut = time.time()
    self.llm = LLM(model=self.modele, dtype="bfloat16", max_model_len=2048,
                   gpu_memory_utilization=self.memoire_pct / 100, seed=0)
    self.tok = self.llm.get_tokenizer()
    self.version = vllm.__version__
    self.chargement_s = time.time() - debut
    cache.commit()

def _repondre(self, messages: list[str], reglages: dict, graine: int) -> dict:
    """Une génération par message. Renvoie les textes, les jetons et la durée GPU du paquet."""
    from vllm import SamplingParams

    debut = time.time()
    invites = []
    for m in messages:
        conv = [{"role": "user", "content": m}]
        try:  # Qwen3 raisonne par défaut : on le coupe, pour des réponses courtes d'élève
            invites.append(self.tok.apply_chat_template(conv, tokenize=False, add_generation_prompt=True,
                                                        enable_thinking=False))
        except TypeError:
            invites.append(self.tok.apply_chat_template(conv, tokenize=False, add_generation_prompt=True))
    params = [SamplingParams(temperature=reglages["temperature"], top_p=reglages["top_p"],
                             max_tokens=reglages["max_tokens"], seed=graine + i)
              for i in range(len(invites))]
    sorties = self.llm.generate(invites, params, use_tqdm=False)
    return {
        "textes": [s.outputs[0].text for s in sorties],
        "jetons_entree": sum(len(s.prompt_token_ids) for s in sorties),
        "jetons_sortie": sum(len(s.outputs[0].token_ids) for s in sorties),
        "duree_s": time.time() - debut, "chargement_s": self.chargement_s, "vllm": self.version,
    }


def _probabilites(self, messages: list[str], n_options: list[int]) -> dict:
    """Probabilité de chaque lettre au premier jeton de la réponse (une passe par message, sans tirage)."""
    import math

    from vllm import SamplingParams

    debut = time.time()
    invites = []
    for m in messages:
        conv = [{"role": "user", "content": m}]
        try:
            invites.append(self.tok.apply_chat_template(conv, tokenize=False, add_generation_prompt=True,
                                                        enable_thinking=False))
        except TypeError:
            invites.append(self.tok.apply_chat_template(conv, tokenize=False, add_generation_prompt=True))
    sorties = self.llm.generate(invites, SamplingParams(temperature=0.0, max_tokens=1, logprobs=20), use_tqdm=False)
    resultats = []
    for s, k in zip(sorties, n_options):
        masse = [0.0] * k
        premier = (s.outputs[0].logprobs or [{}])[0]
        for info in premier.values():
            jeton = (info.decoded_token or "").strip().strip("*(").upper()
            if len(jeton) == 1 and jeton in "ABCDEFGH"[:k]:
                masse[ord(jeton) - 65] += math.exp(info.logprob)
        resultats.append(masse)
    return {"probas": resultats, "duree_s": time.time() - debut, "chargement_s": self.chargement_s}


OPTIONS = dict(image=image, volumes={"/cache": cache}, timeout=45 * 60, scaledown_window=60, max_containers=1,
               secrets=[modal.Secret.from_name("huggingface-secret")])


# Une classe par type de GPU : changer de GPU avec with_options a fait échouer des conteneurs
# (« Function has 2 dependencies but container got 3 object ids »).
@app.cls(gpu="L4", **OPTIONS)
class Simulateur:
    modele: str = modal.parameter()
    memoire_pct: int = modal.parameter(default=90)

    @modal.enter()
    def charger(self) -> None:
        _charger(self)

    @modal.method()
    def repondre(self, messages: list[str], reglages: dict, graine: int) -> dict:
        return _repondre(self, messages, reglages, graine)

    @modal.method()
    def probabilites(self, messages: list[str], n_options: list[int]) -> dict:
        return _probabilites(self, messages, n_options)


@app.cls(gpu="L40S", **OPTIONS)
class SimulateurL40S:
    modele: str = modal.parameter()
    memoire_pct: int = modal.parameter(default=90)

    @modal.enter()
    def charger(self) -> None:
        _charger(self)

    @modal.method()
    def repondre(self, messages: list[str], reglages: dict, graine: int) -> dict:
        return _repondre(self, messages, reglages, graine)

    @modal.method()
    def probabilites(self, messages: list[str], n_options: list[int]) -> dict:
        return _probabilites(self, messages, n_options)


def _items(banque: str) -> list[dict]:
    """Questions à poser : QCM en texte seul, clé connue."""
    import json

    racine = Path(__file__).resolve().parents[2]
    if banque.startswith("naep"):
        grade = banque.removeprefix("naep")
        tous = json.loads((racine / "data" / "externes" / "naep" / f"items_g{grade}.json").read_text(encoding="utf-8"))
        return [it for it in tous if not it["exclusions"]]
    from ml.foule.banques import charger_annales

    tous, _ = charger_annales()
    return [dict(it, domaine=None) for it in tous
            if it["format"] == "qcm" and not it["figure"] and not it["depend_de"]
            and it["verification"] == "accord" and len(it["options"]) >= 3]


@app.local_entrypoint()
def main(banque: str = "naep12", modele: str = "Qwen/Qwen3-4B", eleves: int = 100, limite: int = 0,
         gpu: str = "L4", budget: float = 3.0, paquet: int = 1500, graine: int = 0, memoire_pct: int = 90, variante: str = "raisonne"):
    import json

    racine = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(racine))
    from ml.foule import classe

    items = _items(banque)
    if limite:
        items = items[:limite]
    par_id = {it["id"]: it for it in items}
    sortie = racine / "ml" / "sorties" / "foule" / f"classe_{banque}_{modele.split('/')[-1]}_{variante}.jsonl"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    faits = set()
    if sortie.exists():
        for ligne in sortie.read_text(encoding="utf-8").splitlines():
            r = json.loads(ligne)
            faits.add((r["item"], r.get("eleve")))
    a_faire = [] if variante == "proba" else [
        d for d in classe.demandes(items, eleves, graine, variante) if (d["item"], d["eleve"]) not in faits]
    print(f"{banque} · {modele} · {variante} : {len(items)} questions x {eleves} élèves, {len(a_faire)} réponses à générer "
          f"({len(faits)} déjà faites), GPU {gpu}, budget {budget:.2f} $")
    if not a_faire and variante != "proba":
        return

    if gpu not in ("L4", "L40S"):
        raise SystemExit("GPU pris en charge : L4 ou L40S")
    cls = Simulateur if gpu == "L4" else SimulateurL40S
    sim = cls(modele=modele, memoire_pct=memoire_pct)
    if variante == "proba":
        dem = classe.demandes_proba(items)
        t0 = time.time()
        res = sim.probabilites.remote([d["message"] for d in dem], [d["n_options"] for d in dem])
        with sortie.open("w", encoding="utf-8") as f:
            for d, masse in zip(dem, res["probas"]):
                total = sum(masse)
                bonne = par_id[d["item"]]["bonne_option"]
                f.write(json.dumps({"item": d["item"], "niveau": d["niveau"], "masse_lettres": total,
                                    "p": masse, "p_juste": masse[bonne] / total if total > 0 else None}) + "\n")
        print(f"terminé : {len(dem)} passes, dépense GPU estimée {(time.time() - t0) * PRIX[gpu]:.2f} $ → {sortie}")
        return
    depense, total_s, premier = 0.0, 0.0, True
    for debut in range(0, len(a_faire), paquet):
        lot = a_faire[debut:debut + paquet]
        t0 = time.time()
        res = sim.repondre.remote([d["message"] for d in lot], classe.reglages(variante), graine + debut)
        mur = time.time() - t0  # durée vue du poste : inclut démarrage et chargement au premier paquet
        depense += mur * PRIX[gpu]
        total_s += res["duree_s"]
        with sortie.open("a", encoding="utf-8") as f:
            for d, texte in zip(lot, res["textes"]):
                choix = classe.lettre_choisie(texte, d["n_options"])
                item = par_id[d["item"]]
                f.write(json.dumps({"item": d["item"], "eleve": d["eleve"], "nom": d["nom"], "niveau": d["niveau"],
                                    "choix": choix, "juste": choix is not None and choix == item["bonne_option"],
                                    "texte": texte}, ensure_ascii=False) + "\n")
        n = len(lot)
        print(f"  {debut + n}/{len(a_faire)}  {n / res['duree_s']:.0f} réponses/s  "
              f"{res['jetons_sortie'] / n:.0f} jetons de sortie/réponse  {res['jetons_entree'] / n:.0f} d'entrée  "
              f"dépense estimée {depense:.2f} $" + (f"  (chargement {res['chargement_s']:.0f} s, vLLM {res['vllm']})"
                                                     if premier else ""))
        premier = False
        if depense >= budget:
            print(f"budget atteint ({depense:.2f} $ >= {budget:.2f} $) : arrêt ; relancer pour reprendre")
            break
    print(f"terminé : dépense GPU estimée {depense:.2f} $ (hors CPU/mémoire), {total_s:.0f} s de génération → {sortie}")
