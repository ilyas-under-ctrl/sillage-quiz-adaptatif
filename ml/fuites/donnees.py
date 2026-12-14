"""Exemples du détecteur de fuites et découpage par groupes de questions.

Un exemple = (énoncé, contexte, propositions, bonne option, mauvaise option choisie, retour)
→ fuite (bool). Trois sources :

- ARGENT (entraînement, validation) : verdicts du juge Claude Sonnet, consigne v2, sur les
  retours v1 rédigés par Sonnet (diagnostic v1) et sur les retours v2 réécrits, lus dans les
  caches du pipeline par ses propres fonctions (pipeline/diagnostiquer_distracteurs.py, en
  lecture seule). Étiquettes bruitées : ce juge n'atteint que F1 0,76 contre l'étalon TEST.
- DEV (or) : data/distracteurs/etalon_fuites_sonnet.json (144 retours, 49 questions).
- TEST (or) : data/distracteurs/etalon_fuites_sonnet_test.json (144 retours, 50 questions),
  touché une seule fois, à la fin.

Fuite d'information entre découpes : deux annales reprennent parfois la même question (paires
quasi identiques de data/embeddings/analyse.json), et les questions d'un même exercice partagent
leur contexte. Les questions sont donc réunies en GROUPES (composantes connexes : doublons +
même exercice) et tout groupe qui touche DEV ou TEST est retiré de l'entraînement ; la
validation est elle aussi tirée groupe par groupe.

Aucun appel d'API : le module « anthropic », importé par le pipeline mais inutile ici, est
remplacé par un module vide s'il n'est pas installé.
"""

from __future__ import annotations

import json
import os
import sys
import types
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("HF_HOME", str(ROOT / "ml" / "cache_hf"))  # jamais ~/.cache/huggingface

DISTRACTEURS = ROOT / "data" / "distracteurs"
ETALON_DEV = DISTRACTEURS / "etalon_fuites_sonnet.json"
ENTREE_DEV = DISTRACTEURS / "etalon_entree.json"
ETALON_TEST = DISTRACTEURS / "etalon_fuites_sonnet_test.json"
ENTREE_TEST = DISTRACTEURS / "etalon_test_entree.json"
ANALYSE = ROOT / "data" / "embeddings" / "analyse.json"

AUTEUR = "claude-sonnet-5-5"   # modèle qui a rédigé les retours
JUGE = "claude-sonnet-5-5"     # juge dont les verdicts servent d'étiquettes argent
JUGE_HAIKU = "claude-haiku-5-5"
VERSION_JUGE = "v2"
VERSION_DIAGNOSTIC = "v1"


def pipeline():
    """Le module du pipeline (lecture seule), sans le SDK anthropic s'il est absent."""
    chemin = str(ROOT / "pipeline")
    if chemin not in sys.path:
        sys.path.insert(0, chemin)
    try:
        import anthropic  # noqa: F401
    except ImportError:
        sys.modules["anthropic"] = types.ModuleType("anthropic")  # jamais appelé ici
    import diagnostiquer_distracteurs as dd
    return dd


@dataclass
class Exemple:
    cle: str            # identifiant de la question
    option: int         # indice de la mauvaise option choisie
    source: str         # "v1", "v2" (argent) ou "or"
    enonce: str
    contexte: str
    options: list[str]
    bonne: int
    retour: str
    fuite: bool

    @property
    def ident(self) -> str:
        return f"{self.cle}|{self.option}"


# ---------------------------------------------------------------- groupes de questions


def cle_exercice(q: dict) -> str | None:
    """Questions d'un même exercice : même « groupe » dans la même épreuve, sinon même contexte."""
    if q.get("groupe"):
        return f"{q.get('concours')}|{q.get('annee')}|{q.get('matiere')}|{q['groupe']}"
    contexte = (q.get("contexte") or "").strip()
    return f"contexte|{contexte}" if contexte else None


def groupes(cles: list[str], doublons: list[tuple[str, str]], exercice: dict[str, str | None]) -> dict[str, int]:
    """Composantes connexes (union-find) : doublons quasi identiques et questions d'un même exercice."""
    parent = {c: c for c in cles}

    def racine(c: str) -> str:
        while parent[c] != c:
            parent[c] = parent[parent[c]]
            c = parent[c]
        return c

    def unir(a: str, b: str) -> None:
        if a in parent and b in parent:
            ra, rb = racine(a), racine(b)
            if ra != rb:
                parent[rb] = ra

    for a, b in doublons:
        unir(a, b)
    premier: dict[str, str] = {}
    for c in cles:
        e = exercice.get(c)
        if e:
            unir(premier.setdefault(e, c), c)
    racines = sorted({racine(c) for c in cles})
    numero = {r: i for i, r in enumerate(racines)}
    return {c: numero[racine(c)] for c in cles}


def doublons_analyse() -> list[tuple[str, str]]:
    d = json.loads(ANALYSE.read_text(encoding="utf-8"))
    return [(x["a"], x["b"]) for x in d["doublons"]]


# ---------------------------------------------------------------- chargement


def lire_etalon(etalon: Path, entree: Path) -> list[Exemple]:
    gold = json.loads(etalon.read_text(encoding="utf-8"))
    exemples = []
    for it in json.loads(entree.read_text(encoding="utf-8")):
        for k, retour in it["retours"].items():
            ident = f"{it['cle']}|{k}"
            if ident in gold:
                exemples.append(Exemple(it["cle"], int(k), "or", it["enonce"], it.get("contexte") or "",
                                        list(it["options"]), int(it["bonne_reponse"]), retour, bool(gold[ident])))
    return exemples


def exemples_argent(questions: list[dict], dd, juge: str = JUGE) -> list[Exemple]:
    """Retours v1 et v2 de Sonnet avec un verdict valide du juge (les retours sans verdict sont omis).
    Seul le booléen « fuite » est gardé : ni le type ni l'extrait (sorties du juge) n'entrent dans
    les modèles."""
    exemples = []
    for q, e in dd.etats(questions, AUTEUR, juge, VERSION_JUGE, VERSION_DIAGNOSTIC):
        if "item" not in e:
            continue
        base = dict(cle=q["id"], enonce=q["enonce"], contexte=q.get("contexte") or "",
                    options=list(q["options"]), bonne=int(q["bonne_reponse"]))
        avis = dd.verdicts(e["item"], AUTEUR, juge, VERSION_JUGE)
        for k, o in sorted(e["options"].items(), key=lambda x: int(x[0])):
            if k in avis:
                exemples.append(Exemple(option=int(k), source="v1", retour=o["retour"], fuite=avis[k]["fuite"], **base))
        if e.get("v2"):
            avis2 = dd.verdicts(e["item_v2"], AUTEUR, juge, VERSION_JUGE)
            for k, t in sorted(e["v2"].items(), key=lambda x: int(x[0])):
                if k in avis2:
                    exemples.append(Exemple(option=int(k), source="v2", retour=t, fuite=avis2[k]["fuite"], **base))
    return exemples


def verdicts_juge(exemples: list[Exemple], juge: str, dd=None) -> dict[str, bool]:
    """Verdicts en cache d'un juge (consigne v2) sur des retours v1 de l'étalon : {"cle|k": fuite}.
    Un retour sans verdict valide est absent (2 sur 144 pour Sonnet sur chaque étalon)."""
    dd = dd or pipeline()
    questions = {q["id"]: q for q in dd.charger_questions()}
    sortie = {}
    for cle in sorted({x.cle for x in exemples}):
        e = dd.etat(questions[cle], AUTEUR, juge, VERSION_JUGE, VERSION_DIAGNOSTIC)
        if not e or "item" not in e:
            continue
        for k, v in dd.verdicts(e["item"], AUTEUR, juge, VERSION_JUGE).items():
            sortie[f"{cle}|{k}"] = v["fuite"]
    return {x.ident: sortie[x.ident] for x in exemples if x.ident in sortie}


@dataclass
class Decoupes:
    train: list[Exemple]
    val: list[Exemple]
    dev: list[Exemple]
    test: list[Exemple]
    groupe: dict[str, int]                 # groupe de chaque question
    retirees: list[str]                    # questions écartées de l'entraînement (groupe DEV/TEST)

    def resume(self) -> dict:
        def stats(ex: list[Exemple]) -> dict:
            n = len(ex)
            f = sum(x.fuite for x in ex)
            return {"exemples": n, "questions": len({x.cle for x in ex}), "fuites": f,
                    "taux_fuite": round(f / n, 3) if n else None,
                    "par_source": dict(Counter(x.source for x in ex))}
        return {"train": stats(self.train), "val": stats(self.val), "dev": stats(self.dev), "test": stats(self.test),
                "train_v1": stats([x for x in self.train if x.source == "v1"]),
                "train_v2": stats([x for x in self.train if x.source == "v2"]),
                "questions_retirees_par_groupe": len(self.retirees)}


def decouper(argent: list[Exemple], dev: list[Exemple], test: list[Exemple],
             groupe: dict[str, int], part_val: float = 0.15, graine: int = 0) -> Decoupes:
    """Retire de l'argent tout groupe qui touche DEV ou TEST, puis tire la validation par groupes."""
    interdits = {groupe[x.cle] for x in dev + test if x.cle in groupe}
    interdits |= {-1}  # une question de l'étalon hors des groupes connus est retirée par sa clé
    cles_or = {x.cle for x in dev + test}
    reste = [x for x in argent if groupe.get(x.cle, -1) not in interdits and x.cle not in cles_or]
    retirees = sorted({x.cle for x in argent} - {x.cle for x in reste})
    ids = sorted({groupe[x.cle] for x in reste})
    rng = np.random.default_rng(graine)
    rng.shuffle(ids)
    n_ex = Counter(groupe[x.cle] for x in reste)
    cible, val_ids, cumul = part_val * len(reste), set(), 0
    for g in ids:
        if cumul >= cible:
            break
        val_ids.add(g)
        cumul += n_ex[g]
    train = [x for x in reste if groupe[x.cle] not in val_ids]
    val = [x for x in reste if groupe[x.cle] in val_ids]
    return Decoupes(train, val, dev, test, groupe, retirees)


def charger(part_val: float = 0.15, graine: int = 0) -> Decoupes:
    dd = pipeline()
    questions = dd.charger_questions()
    dev = lire_etalon(ETALON_DEV, ENTREE_DEV)
    test = lire_etalon(ETALON_TEST, ENTREE_TEST)
    tout = {q["id"]: q for q in questions}
    cles = sorted(set(tout) | {x.cle for x in dev + test})
    exercice = {c: cle_exercice(tout[c]) if c in tout else None for c in cles}
    groupe = groupes(cles, doublons_analyse(), exercice)
    return decouper(exemples_argent(questions, dd), dev, test, groupe, part_val, graine)


def ecrire_json(chemin: Path, objet) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(objet, ensure_ascii=False, indent=1), encoding="utf-8")


def vers_dict(x: Exemple) -> dict:
    return asdict(x)


if __name__ == "__main__":
    d = charger()
    print(json.dumps(d.resume(), ensure_ascii=False, indent=1))
