"""Mesure la qualité de l'extraction automatique sur le jeu de référence.

Le jeu de référence est l'ensemble des épreuves transcrites et vérifiées avec
soin (data/questions, statut quelconque). On relance le pipeline sur les mêmes
tâches vers un autre dossier, puis on compare question par question :

- couverture : part des questions de référence retrouvées (même identifiant) ;
- CER de l'énoncé : distance d'édition / longueur, après normalisation des espaces ;
- options identiques : part des QCM dont toutes les propositions sont identiques
  (après normalisation) ;
- accord sur la réponse : même bonne option (QCM) ou même valeur (réponse courte) ;
- accord sur le chapitre et sur le type de question.

Usage :
    python pipeline/extraire.py --fournisseur gemini --taches ensa-2025,ensam-2013-maths --sortie data/extraction/evaluation
    python pipeline/evaluer_extraction.py data/extraction/evaluation
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "questions"


def charger(dossier: Path) -> dict[str, dict]:
    questions: dict[str, dict] = {}
    for f in dossier.rglob("*.json"):
        for q in json.loads(f.read_text(encoding="utf-8")).get("questions", []):
            questions[q["id"]] = q
    return questions


REMPLACEMENTS = (
    (r"\dfrac", r"\frac"), (r"\tfrac", r"\frac"), (r"\left", ""), (r"\right", ""),
    (r"\mathrm", ""), (r"\text", ""), (r"\operatorname", ""),
    (r"\,", ""), (r"\;", ""), (r"\!", ""), ("\\ ", ""), ("$", ""), ("{", ""), ("}", ""),
    ("«", ""), ("»", ""), (" ", ""),
)


def normaliser(texte: str | None) -> str:
    r"""Forme canonique : deux écritures LaTeX qui s'affichent pareil deviennent égales.

    \dfrac{1}{2}, \frac12 et \tfrac{1}{2} donnent la même chaîne ; les espaces, les
    accolades, les guillemets et \left / \right sont ignorés.
    """
    t = texte or ""
    for a, b in REMPLACEMENTS:
        t = t.replace(a, b)
    return re.sub(r"\s+", "", t)


def texte_complet(q: dict) -> str:
    """Ce que l'élève lit : contexte de l'exercice puis énoncé (le découpage peut différer)."""
    return f"{q.get('contexte') or ''} {q.get('enonce') or ''}"


def distance(a: str, b: str) -> int:
    """Distance de Levenshtein (programmation dynamique sur deux lignes)."""
    if len(a) < len(b):
        a, b = b, a
    precedente = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        courante = [i]
        for j, cb in enumerate(b, start=1):
            courante.append(min(precedente[j] + 1, courante[j - 1] + 1, precedente[j - 1] + (ca != cb)))
        precedente = courante
    return precedente[-1]


def cer(reference: str, hypothese: str) -> float:
    r, h = normaliser(reference), normaliser(hypothese)
    return distance(r, h) / max(len(r), 1)


def meme_reponse(ref: dict, hyp: dict) -> bool:
    if ref.get("type", "qcm") == "qcm":
        return ref.get("bonne_reponse") == hyp.get("bonne_reponse")
    vr, vh = ref.get("reponse_numerique"), hyp.get("reponse_numerique")
    if vr is not None and vh is not None:
        return abs(vr - vh) <= 0.01 * max(abs(vr), 1e-9)
    return normaliser(ref.get("reponse")) == normaliser(hyp.get("reponse"))


def evaluer(dossier: Path, taches: set[str] | None = None) -> dict:
    hyp = charger(dossier)
    ref = charger(REFERENCE)
    prefixes = {k.rsplit("-q", 1)[0] for k in hyp}
    ref = {k: v for k, v in ref.items() if k.rsplit("-q", 1)[0] in prefixes}
    communes = sorted(set(ref) & set(hyp))
    if not communes:
        return {"erreur": "aucune question commune avec la référence"}
    qcm = [k for k in communes if ref[k].get("type", "qcm") == "qcm"]
    cers = [cer(texte_complet(ref[k]), texte_complet(hyp[k])) for k in communes]
    return {
        "questions_reference": len(ref),
        "questions_extraites": len(hyp),
        "couverture": round(len(communes) / max(len(ref), 1), 3),
        "en_trop": sorted(set(hyp) - set(ref)),
        "manquantes": sorted(set(ref) - set(hyp)),
        "cer_enonce_median": round(statistics.median(cers), 3),
        "cer_enonce_moyen": round(statistics.mean(cers), 3),
        "enonces_cer_sup_10pc": sum(c > 0.10 for c in cers),
        "options_identiques": round(sum(
            [normaliser(o) for o in ref[k]["options"]] == [normaliser(o) for o in hyp[k].get("options", [])]
            for k in qcm) / max(len(qcm), 1), 3),
        "accord_reponse": round(sum(meme_reponse(ref[k], hyp[k]) for k in communes) / len(communes), 3),
        "accord_chapitre": round(sum(ref[k]["chapitre"] == hyp[k].get("chapitre") for k in communes) / len(communes), 3),
        "accord_type": round(sum(ref[k].get("type", "qcm") == hyp[k].get("type", "qcm") for k in communes) / len(communes), 3),
        "desaccords_reponse": [k for k in communes if not meme_reponse(ref[k], hyp[k])],
    }


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    dossier = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "data/extraction/evaluation")
    resultat = evaluer(dossier)
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    sortie = ROOT / "data" / "extraction" / "evaluation.json"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps(resultat, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
