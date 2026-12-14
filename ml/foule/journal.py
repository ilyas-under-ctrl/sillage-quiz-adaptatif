"""Journal JSONL reprenable : une ligne par (modèle, banque, question, échantillon)."""

from __future__ import annotations

import json
from pathlib import Path


def cle(ligne: dict) -> tuple:
    return (ligne["modele"], ligne["banque"], str(ligne["id"]), int(ligne["echantillon"]))


def lire(chemin: Path) -> list[dict]:
    """Lignes valides du journal ; une dernière ligne tronquée (arrêt brutal)
    est ignorée au lieu de faire échouer la reprise."""
    if not chemin.exists():
        return []
    lignes = []
    with chemin.open(encoding="utf-8") as f:
        for brut in f:
            brut = brut.strip()
            if not brut:
                continue
            try:
                lignes.append(json.loads(brut))
            except json.JSONDecodeError:
                continue
    return lignes


def deja_faits(chemin: Path) -> set[tuple]:
    return {cle(l) for l in lire(chemin)}


def a_faire(items: list[dict], modele: str, n_echantillons: int, faits: set[tuple]) -> list[tuple[dict, int]]:
    """Paires (item, échantillon) absentes du journal."""
    return [
        (it, s)
        for it in items
        for s in range(n_echantillons)
        if (modele, it["banque"], str(it["id"]), s) not in faits
    ]


def ajouter(chemin: Path, lignes: list[dict]) -> None:
    """Ajoute des lignes et vide le tampon tout de suite (reprise fiable)."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    # Après un arrêt brutal, la dernière ligne peut être coupée sans « \n » :
    # on repart sur une ligne neuve pour ne pas coller la suivante dessus.
    if chemin.exists() and chemin.stat().st_size:
        with chemin.open("rb") as f:
            f.seek(-1, 2)
            coupe = f.read(1) != b"\n"
    else:
        coupe = False
    with chemin.open("a", encoding="utf-8") as f:
        if coupe:
            f.write("\n")
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")
        f.flush()
