"""Chargement des deux banques au format commun et tirage de l'échantillon pilote.

Format commun d'un item :
    banque, id, langue (fr|zh), format (qcm|numerique), enonce, contexte,
    options (liste), bonne_option (indice 0-based, QCM), valeur + tolerance
    (numérique), chance (probabilité de réussir au hasard), plus les colonnes
    de strate (taux_reel, n_reponses pour XES ; matiere, difficulte chez nous).
"""

from __future__ import annotations

import csv
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from .reponses import LETTRES, nombre_latex

RACINE = Path(__file__).resolve().parents[2]
QUESTIONS = RACINE / "data" / "questions"
SOLUTIONS = RACINE / "data" / "solutions" / "solutions.json"
XES = RACINE / "data" / "externes" / "xes3g5m" / "XES3G5M"
CACHE_TAUX = RACINE / "ml" / "sorties" / "cache" / "xes3g5m_taux_reels.csv"


# --------------------------------------------------------------------------
# Nos annales (ENSA / ENSAM)
# --------------------------------------------------------------------------
def charger_annales() -> tuple[list[dict], Counter]:
    """Items auto-corrigeables de nos annales + compteur des exclusions."""
    verif = {
        k: v.get("verification")
        for k, v in json.loads(SOLUTIONS.read_text(encoding="utf-8"))["solutions"].items()
    }
    items, exclus = [], Counter()
    for fichier in sorted(QUESTIONS.glob("**/*.json")):
        for q in json.loads(fichier.read_text(encoding="utf-8"))["questions"]:
            type_ = q.get("type") or ("qcm" if q.get("options") else None)
            base = {
                "banque": "annales",
                "id": q["id"],
                "langue": "fr",
                "enonce": q["enonce"],
                "contexte": q.get("contexte"),
                "matiere": q.get("matiere"),
                "difficulte": q.get("difficulte_estimee"),
                "verification": verif.get(q["id"]),
                "figure": bool(q.get("figure")),
                "depend_de": q.get("depend_de"),
            }
            if type_ == "qcm" and q.get("options") and isinstance(q.get("bonne_reponse"), int):
                k = len(q["options"])
                items.append(base | {
                    "format": "qcm", "options": q["options"],
                    "bonne_option": q["bonne_reponse"], "chance": 1 / k,
                })
            elif type_ == "reponse_courte" and q.get("reponse_numerique") is not None:
                items.append(base | {
                    "format": "numerique", "options": [],
                    "valeur": float(q["reponse_numerique"]),
                    "tolerance": q.get("tolerance") or 0.01, "chance": 0.0,
                })
            else:
                exclus[f"{type_}_non_auto_corrigeable"] += 1
    return items, exclus


def pilote_annales(n: int = 60, graine: int = 0) -> tuple[list[dict], Counter]:
    """QCM fiables (solution vérifiée « accord »), sans figure ni dépendance,
    au moins 3 options, stratifiés par matière puis difficulté annotée."""
    items, exclus = charger_annales()
    pool = []
    for it in items:
        if it["format"] != "qcm":
            continue
        raison = (
            "verification_pas_accord" if it["verification"] != "accord"
            else "figure" if it["figure"]
            else "depend_de" if it["depend_de"]
            else "moins_de_3_options" if len(it["options"]) < 3
            else None
        )
        if raison:
            exclus[raison] += 1
        else:
            pool.append(it)
    # Quotas par matière : la chimie est rare (≈ 30 items éligibles), on la
    # surreprésente pour pouvoir en dire quelque chose.
    quotas = {"mathematiques": round(n * 0.45), "physique": round(n * 0.35)}
    quotas["chimie"] = n - sum(quotas.values())
    rng = random.Random(graine)
    choisis = []
    for matiere, quota in quotas.items():
        cellules = defaultdict(list)
        for it in pool:
            if it["matiere"] == matiere:
                cellules[min(it["difficulte"] or 2, 4)].append(it)
        for c in cellules.values():
            rng.shuffle(c)
        # Tourniquet sur les niveaux de difficulté : les cellules rares
        # (difficulté 4-5) passent entières avant de compléter les grosses.
        pris = []
        while len(pris) < quota and any(cellules.values()):
            for d in sorted(cellules):
                if cellules[d] and len(pris) < quota:
                    pris.append(cellules[d].pop())
        choisis += pris
    return choisis, exclus


# --------------------------------------------------------------------------
# XES3G5M (maths primaire chinoises, vraies réponses d'élèves)
# --------------------------------------------------------------------------
def taux_reels_xes(forcer: bool = False) -> dict[int, tuple[int, int]]:
    """{question_id: (n_reponses, n_justes)} depuis train_valid (format pyKT).

    Lecture en flux ligne à ligne ; les positions de bourrage (-1) sont
    ignorées. Résultat mis en cache dans ``ml/sorties/cache``.
    """
    if CACHE_TAUX.exists() and not forcer:
        with CACHE_TAUX.open(encoding="utf-8") as f:
            return {int(r["qid"]): (int(r["n"]), int(r["justes"])) for r in csv.DictReader(f)}
    csv.field_size_limit(sys.maxsize if sys.maxsize < 2**31 else 2**31 - 1)
    n, justes = Counter(), Counter()
    chemin = XES / "question_level" / "train_valid_sequences_quelevel.csv"
    with chemin.open(encoding="utf-8", newline="") as f:
        for ligne in csv.DictReader(f):
            qs = ligne["questions"].split(",")
            rs = ligne["responses"].split(",")
            ms = ligne["selectmasks"].split(",")
            for q, r, m in zip(qs, rs, ms):
                if q == "-1" or r == "-1" or m == "-1":
                    continue
                n[int(q)] += 1
                justes[int(q)] += int(r)
    CACHE_TAUX.parent.mkdir(parents=True, exist_ok=True)
    with CACHE_TAUX.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "n", "justes"])
        for q in sorted(n):
            w.writerow([q, n[q], justes[q]])
    return {q: (n[q], justes[q]) for q in n}


def _propre_xes(texte: str) -> str:
    return texte.replace("$$", "$").strip()


def charger_xes(min_reponses: int = 50) -> tuple[list[dict], Counter]:
    meta = json.loads((XES / "metadata" / "questions.json").read_text(encoding="utf-8"))
    taux = taux_reels_xes()
    items, exclus = [], Counter()
    for qid, q in meta.items():
        nb, ok = taux.get(int(qid), (0, 0))
        if nb < min_reponses:
            exclus["moins_de_50_reponses"] += 1
            continue
        tout = q["content"] + " ".join(map(str, q.get("options", {}).values()))
        if re.search(r"image_\d|\.png|\.jpg", tout):
            exclus["image"] += 1
            continue
        base = {
            "banque": "xes3g5m", "id": qid, "langue": "zh",
            "enonce": _propre_xes(q["content"]), "contexte": None,
            "type_xes": q["type"], "n_reponses": nb, "taux_reel": ok / nb,
        }
        if q["type"] == "单选":
            cles = sorted(q["options"])
            if cles != list(LETTRES[: len(cles)]) or len(cles) < 2:
                exclus["options_irregulieres"] += 1
                continue
            if len(q["answer"]) != 1 or q["answer"][0] not in cles:
                exclus["reponse_qcm_illisible"] += 1
                continue
            items.append(base | {
                "format": "qcm",
                "options": [_propre_xes(str(q["options"][c])) for c in cles],
                "bonne_option": cles.index(q["answer"][0]), "chance": 1 / len(cles),
            })
        else:
            if len(q["answer"]) != 1:
                exclus["plusieurs_blancs"] += 1
                continue
            brut = q["answer"][0].replace("$", "").strip()
            # Réponse purement numérique (entier, décimal, fraction, nombre mixte).
            if not re.fullmatch(r"[-\d.\s]*(\\[dt]?frac\{\d+\}\{\d+\})?|\d+/\d+", brut) or not brut:
                exclus["reponse_non_numerique"] += 1
                continue
            valeur = nombre_latex(brut)
            if valeur is None:
                exclus["reponse_non_numerique"] += 1
                continue
            items.append(base | {
                "format": "numerique", "options": [], "valeur": valeur,
                "tolerance": None, "chance": 0.0,
            })
    return items, exclus


BACS_XES = [0.0, 0.45, 0.6, 0.7, 0.8, 0.9, 1.01]


def pilote_xes(n: int = 60, graine: int = 0) -> tuple[list[dict], Counter]:
    """n items stratifiés par taux de réussite réel (6 tranches fixes, pour
    couvrir toute l'étendue malgré l'asymétrie), moitié QCM / moitié
    numérique dans chaque tranche quand c'est possible."""
    items, exclus = charger_xes()
    rng = random.Random(graine)
    par_bac = n // (len(BACS_XES) - 1)
    choisis = []
    for lo, hi in zip(BACS_XES, BACS_XES[1:]):
        bac = [it for it in items if lo <= it["taux_reel"] < hi]
        qcm = [it for it in bac if it["format"] == "qcm"]
        num = [it for it in bac if it["format"] == "numerique"]
        rng.shuffle(qcm)
        rng.shuffle(num)
        k_qcm = min(len(qcm), par_bac // 2)
        pris = qcm[:k_qcm] + num[: par_bac - k_qcm]
        if len(pris) < par_bac:
            pris += qcm[k_qcm : k_qcm + par_bac - len(pris)]
        choisis += pris
    return choisis, exclus
