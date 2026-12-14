"""Référence à règles : le retour contient-il le texte (ou la valeur) de la bonne option ?

Normalisation commune au retour et aux options : LaTeX simplifié (\\dfrac → \\frac, \\left/\\right,
espaces fines, {,} → virgule, \\mathrm{…} → …), dollars retirés, espaces retirées autour des opérateurs et réduites ailleurs, minuscules. Une
occurrence de la bonne option est comptée seulement si elle n'est pas incluse dans une recopie de
l'option choisie (redire la valeur fausse de l'élève n'est pas une fuite), et avec des bornes : « 0 » ne
doit pas correspondre dans « 10 ». S'y ajoute l'heuristique de phrases du pipeline
(« la bonne réponse est … », « option C »).

Seul paramètre : la longueur minimale de la bonne option normalisée (en dessous, « $0$ » ou
« Vrai » correspondent partout) ; il est choisi sur DEV.
"""

from __future__ import annotations

import re

from .donnees import Exemple

REMPLACEMENTS = [
    (r"\\dfrac|\\tfrac", r"\\frac"), (r"\\left|\\right|\\displaystyle", ""), (r"\{,\}", ","),
    (r"\\[,;:! ]|~", ""), (r"\\mathrm\{([^{}]*)\}|\\text\{([^{}]*)\}|\\operatorname\{([^{}]*)\}", r"\1\2\3"),
    (r"\\cdot|\\times", "*"), (r"\$", " "), (r"\s*([=+\-*/^_{}()\[\],;:<>|])\s*", r"\1"), (r"\s+", " "),
]


def normaliser(texte: str) -> str:
    s = texte or ""
    for motif, remplacement in REMPLACEMENTS:
        s = re.sub(motif, remplacement, s)
    return s.lower().strip().rstrip(".").strip()


def _occurrences(aiguille: str, botte: str) -> list[tuple[int, int]]:
    """Occurrences bornées : pas de chiffre/lettre collé avant le début ni après la fin."""
    if not aiguille:
        return []
    avant = r"(?<![0-9a-z])" if re.match(r"[0-9a-z]", aiguille) else ""
    apres = r"(?![0-9a-z])" if re.search(r"[0-9a-z]$", aiguille) else ""
    return [m.span() for m in re.finditer(avant + re.escape(aiguille) + apres, botte)]


def contient_bonne(x: Exemple, min_long: int = 3) -> bool:
    bonne = normaliser(x.options[x.bonne])
    if len(bonne) < min_long:
        return False
    retour = normaliser(x.retour)
    choisie = normaliser(x.options[x.option])
    recopies = _occurrences(choisie, retour) if choisie and choisie != bonne else []
    # une occurrence de la bonne option ne compte pas si elle est incluse dans une recopie de la choisie
    return any(not any(a <= c and d <= b for a, b in recopies) for c, d in _occurrences(bonne, retour))


def predire(exemples: list[Exemple], min_long: int = 3, heuristique=None) -> list[bool]:
    """heuristique : donne_la_reponse(retour, question) du pipeline, si fournie."""
    sortie = []
    for x in exemples:
        h = bool(heuristique and heuristique(x.retour, {"bonne_reponse": x.bonne}))
        sortie.append(h or contient_bonne(x, min_long))
    return sortie
