"""Étape 4 du pipeline : plongements des questions, similarité, doublons, classement.

Un modèle multilingue (multilingual-e5, exécuté localement, sur GPU s'il y en a
un) transforme chaque question (contexte + énoncé + propositions) en vecteur.
Un seul index sert à trois choses :

1. exercices similaires : les plus proches voisins, servis par le microservice IA ;
2. doublons : paires de questions quasi identiques (même question publiée deux
   fois, ou recopiée d'une année à l'autre) ;
3. classement : chapitre suggéré par vote des voisins, avec un score de
   confiance. Ce score ne mesure pas une précision : il sert à placer en tête de
   la file du validateur les questions dont le chapitre annoté est mis en doute.

La précision du classement est mesurée par validation « leave-one-out » sur les
chapitres annotés (à relire avec prudence tant qu'ils ne sont pas validés).

Usage : python pipeline/plongements.py [--modele intfloat/multilingual-e5-base]
Sorties : data/embeddings/questions.npz et data/embeddings/analyse.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "data" / "questions"
SORTIE = ROOT / "data" / "embeddings"
SEUIL_DOUBLON = 0.98
K = 7


def texte(q: dict, avec_contexte: bool = True) -> str:
    morceaux = [q.get("contexte") or "" if avec_contexte else "", q.get("enonce") or "",
                " ; ".join(q.get("options") or [])]
    t = " ".join(m for m in morceaux if m)
    t = t.replace("$", " ").replace("\\dfrac", "\\frac")
    return "passage: " + re.sub(r"\s+", " ", t).strip()


def charger() -> list[dict]:
    questions = []
    for f in sorted(QUESTIONS.rglob("*.json")):
        questions.extend(json.loads(f.read_text(encoding="utf-8")).get("questions", []))
    return [q for q in questions if q.get("statut") != "rejete"]


def encoder(textes: list[str], nom_modele: str, lot: int = 32) -> np.ndarray:
    """Plongements normalisés : moyenne des états cachés pondérée par le masque (méthode e5)."""
    import torch  # imports lourds, seulement ici
    from transformers import AutoModel, AutoTokenizer

    appareil = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(nom_modele)
    modele = AutoModel.from_pretrained(nom_modele).to(appareil).eval()
    sorties = []
    with torch.inference_mode():
        for i in range(0, len(textes), lot):
            entree = tokenizer(textes[i:i + lot], padding=True, truncation=True, max_length=512,
                               return_tensors="pt").to(appareil)
            etats = modele(**entree).last_hidden_state
            masque = entree["attention_mask"].unsqueeze(-1).float()
            moyenne = (etats * masque).sum(1) / masque.sum(1)
            sorties.append(torch.nn.functional.normalize(moyenne, dim=-1).cpu().numpy())
    print(f"plongements calculés sur {appareil}")
    return np.concatenate(sorties).astype(np.float32)


def voisins(vecteurs: np.ndarray, matieres: np.ndarray, i: int, k: int,
            masque: np.ndarray | None = None) -> list[tuple[int, float]]:
    scores = vecteurs @ vecteurs[i]
    scores[i] = -np.inf
    if masque is not None:
        scores[masque] = -np.inf
    scores[matieres != matieres[i]] = -np.inf
    ordre = np.argsort(-scores)[:k]
    return [(int(j), float(scores[j])) for j in ordre if np.isfinite(scores[j])]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--modele", default="intfloat/multilingual-e5-base")
    args = p.parse_args()

    questions = charger()
    if not questions:
        raise SystemExit("aucune question dans data/questions")
    vecteurs = encoder([texte(q) for q in questions], args.modele)
    # Doublons : sur l'énoncé seul, sinon les questions d'un même exercice (contexte
    # commun) se ressemblent toutes.
    seuls = encoder([texte(q, avec_contexte=False) for q in questions], args.modele)
    cles = [q["id"] for q in questions]
    matieres = np.array([q["matiere"] for q in questions])
    chapitres = [q["chapitre"] for q in questions]

    SORTIE.mkdir(parents=True, exist_ok=True)
    sujets = [c.rsplit("-q", 1)[0] for c in cles]
    meta = {"cles": cles, "matieres": matieres.tolist(), "chapitres": chapitres, "sujets": sujets,
            "groupes": [q.get("groupe") or "" for q in questions], "modele": args.modele}
    np.savez_compressed(SORTIE / "questions.npz", vecteurs=vecteurs, meta=json.dumps(meta, ensure_ascii=False))

    # Classement par vote pondéré des voisins (chaque question exclue de son propre vote).
    suggestions, justes = {}, 0
    # Une copie de la question (même énoncé dans une autre filière) voterait pour son
    # propre chapitre : on l'exclut du vote, sinon la mesure leave-one-out est flattée.
    copies = (seuls @ seuls.T) >= SEUIL_DOUBLON
    for i, q in enumerate(questions):
        votes: dict[str, float] = defaultdict(float)
        for j, s in voisins(vecteurs, matieres, i, K, masque=copies[i]):
            votes[chapitres[j]] += max(s, 0.0)
        if not votes:
            continue
        total = sum(votes.values())
        gagnant = max(votes, key=votes.get)
        suggestions[q["id"]] = {"chapitre": gagnant, "confiance": round(votes[gagnant] / total, 3),
                                "annote": q["chapitre"], "accord": gagnant == q["chapitre"]}
        justes += gagnant == q["chapitre"]

    # Doublons : paires au-dessus du seuil, même matière, pas du même exercice.
    sim = seuls @ seuls.T
    doublons = []
    for i in range(len(cles)):
        for j in range(i + 1, len(cles)):
            meme_exercice = bool(meta["groupes"][i]) and meta["groupes"][i] == meta["groupes"][j]
            if matieres[i] == matieres[j] and not meme_exercice and sim[i, j] >= SEUIL_DOUBLON:
                doublons.append({"a": cles[i], "b": cles[j], "similarite": round(float(sim[i, j]), 4)})

    majoritaire = Counter(chapitres).most_common(1)[0][1] / len(chapitres)
    analyse = {
        "modele": args.modele, "questions": len(cles), "k": K,
        "classement_leave_one_out": round(justes / max(len(suggestions), 1), 3),
        "baseline_chapitre_majoritaire": round(majoritaire, 3),
        "desaccords": sum(not s["accord"] for s in suggestions.values()),
        "doublons": doublons,
        "suggestions": suggestions,
    }
    (SORTIE / "analyse.json").write_text(json.dumps(analyse, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(cles)} questions, dimension {vecteurs.shape[1]}")
    print(f"classement kNN (leave-one-out) : {analyse['classement_leave_one_out']:.1%} "
          f"(baseline chapitre majoritaire : {majoritaire:.1%}), {analyse['desaccords']} désaccord(s)")
    print(f"{len(doublons)} paire(s) de doublons (similarité >= {SEUIL_DOUBLON})")


if __name__ == "__main__":
    main()
