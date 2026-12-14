"""Baseline : la difficulté notée directement par un modèle, comme pour notre banque.

Notre difficulté actuelle est une note de 1 à 5 donnée par Claude Opus 5.5 à l'extraction
(« 1 (application directe) à 5 (très difficile), pour un bachelier bien préparé »). Ici on pose
la même consigne sur les items NAEP, dont le taux de réussite réel est connu, pour savoir ce que
vaut cette note. On demande aussi le pourcentage de réussite estimé (baseline « DPCE » d'Acquaye
et al. 2026). Une réponse par item, mise en cache ; coût journalisé.

    python -m ml.foule.note_directe --grade 12 --budget 0.5     (lancer avec le .venv du pipeline)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "pipeline"))

MODELE = "claude-opus-5-5"
CACHE = RACINE / "data" / "externes" / "naep" / "cache_note_directe"
JOURNAL = RACINE / "data" / "extraction" / "journal.jsonl"
LETTRES = "ABCDEFGH"
CONSIGNE = (
    "You are annotating exam questions. For the multiple-choice mathematics question below, written for "
    "{grade}th-grade students in the United States:\n"
    "1. difficulte: an integer from 1 (direct application) to 5 (very difficult), for a well-prepared "
    "{grade}th-grade student;\n"
    "2. pourcentage: your estimate of the percentage (0-100) of {grade}th-grade students nationally who "
    "answer it correctly.\n"
    "Do not solve at length. Reply with JSON only: {{\"difficulte\": n, \"pourcentage\": p}}\n\n"
    "Question:\n{question}\n\n{options}"
)


def main() -> None:
    import anthropic
    from fournisseur_claude import cout, texte_de
    from fournisseurs import charger_env

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--grade", type=int, default=12)
    p.add_argument("--budget", type=float, default=0.5)
    a = p.parse_args()
    charger_env()
    client = anthropic.Anthropic()
    items = [it for it in json.loads((RACINE / "data" / "externes" / "naep" / f"items_g{a.grade}.json")
                                     .read_text(encoding="utf-8")) if not it["exclusions"]]
    CACHE.mkdir(parents=True, exist_ok=True)
    depense, notes = 0.0, {}
    for it in items:
        chemin = CACHE / f"{it['id']}_{MODELE}.json"
        if not chemin.exists():
            if depense >= a.budget:
                print(f"budget atteint ({depense:.2f} $) : arrêt")
                break
            options = "\n".join(f"{LETTRES[i]}. {o}" for i, o in enumerate(it["options"]))
            m = client.messages.create(
                model=MODELE, max_tokens=400,
                messages=[{"role": "user", "content": CONSIGNE.format(grade=a.grade, question=it["enonce"],
                                                                      options=options)}])
            c = cout(MODELE, m.usage)
            depense += c
            brut = texte_de(m)
            trouve = re.search(r"\{[^{}]*\}", brut, flags=re.S)
            chemin.write_text(json.dumps({"brut": brut, "json": json.loads(trouve.group(0)) if trouve else None},
                                         ensure_ascii=False), encoding="utf-8")
            with JOURNAL.open("a", encoding="utf-8") as j:
                j.write(json.dumps({"etape": "note_directe_naep", "modele": MODELE, "item": it["id"],
                                    "entree": m.usage.input_tokens, "sortie": m.usage.output_tokens,
                                    "cout": round(c, 6), "date": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")
        d = json.loads(chemin.read_text(encoding="utf-8")).get("json") or {}
        if isinstance(d.get("difficulte"), (int, float)) and isinstance(d.get("pourcentage"), (int, float)):
            notes[it["id"]] = {"difficulte": int(d["difficulte"]), "pourcentage": float(d["pourcentage"])}
    sortie = RACINE / "data" / "externes" / "naep" / f"note_directe_g{a.grade}.json"
    sortie.write_text(json.dumps(notes, indent=1), encoding="utf-8")
    print(f"{len(notes)}/{len(items)} items notés, dépense de cette exécution {depense:.3f} $ → {sortie}")


if __name__ == "__main__":
    main()
