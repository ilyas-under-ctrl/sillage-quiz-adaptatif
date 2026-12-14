"""Extraction de la réponse finale d'un modèle et correction automatique.

- QCM : on cherche la lettre d'option (A, B, …) sur la ligne « Réponse finale »
  (ou « 答案 »), puis dans un ``\\boxed{}``. On prend la DERNIÈRE occurrence :
  les petits modèles citent souvent plusieurs options en raisonnant.
- Numérique : même ligne finale ou ``\\boxed{}``, puis conversion d'une
  écriture LaTeX simple (fractions, nombres mixtes, virgule décimale,
  pourcentage, puissances de 10) en flottant ; correction avec tolérance.
"""

from __future__ import annotations

import math
import re

LETTRES = "ABCDEFGH"

# Ligne finale demandée dans les invites (français et chinois).
_FINALE = re.compile(
    r"(?:r[ée]ponse\s+finale|final\s+answer|最终答案|答案)\s*(?:est)?\s*[:：]?\s*(.+)",
    re.IGNORECASE,
)


def _contenus_boxed(texte: str) -> list[str]:
    """Contenus de chaque ``\\boxed{...}`` (accolades imbriquées gérées)."""
    sorties = []
    for m in re.finditer(r"\\boxed\s*\{", texte):
        i, prof = m.end(), 1
        while i < len(texte) and prof:
            if texte[i] == "{":
                prof += 1
            elif texte[i] == "}":
                prof -= 1
            i += 1
        if prof == 0:
            sorties.append(texte[m.end() : i - 1])
    return sorties


def _candidats(texte: str) -> list[str]:
    """Fragments susceptibles de contenir la réponse, du plus fiable au moins.

    Dernière ligne « Réponse finale : … » d'abord, puis le dernier ``\\boxed``.
    """
    candidats = []
    finales = list(_FINALE.finditer(texte))
    if finales:
        candidats.append(finales[-1].group(1).strip())
    boxed = _contenus_boxed(texte)
    if boxed:
        candidats.append(boxed[-1].strip())
    return candidats


def extraire_lettre(texte: str, n_options: int) -> str | None:
    """Lettre d'option choisie (« A »…), ou None si rien d'exploitable."""
    permises = LETTRES[:n_options]
    motif = re.compile(rf"(?<![A-Za-z])\(?([{permises}])\)?(?![A-Za-z])")
    for fragment in _candidats(texte):
        fragment = re.sub(r"\\(?:text|textbf|mathrm)\s*\{([^{}]*)\}", r"\1", fragment)
        trouve = motif.findall(fragment)
        if trouve:
            return trouve[0]
    return None


_FRAC = re.compile(r"\\[dt]?frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}")
_NOMBRE = re.compile(r"[-+−]?\d+(?:[.,]\d+)?(?:\s*/\s*\d+(?:[.,]\d+)?)?")


def nombre_latex(fragment: str) -> float | None:
    """Convertit une écriture LaTeX/texte simple en nombre.

    Gère ``\\frac{a}{b}`` / ``\\dfrac``, le nombre mixte ``2\\frac{1}{3}``,
    ``a/b``, la virgule décimale, ``\\times 10^{k}``, ``%`` et le signe.
    Renvoie None si aucun nombre n'est trouvé.
    """
    s = fragment.replace("$", "").replace("−", "-").replace("\\left", "").replace("\\right", "")
    s = s.replace("\\,", "").replace("\\!", "").replace("~", "")
    s = re.sub(r"\\(?:text|mathrm|textbf)\s*\{[^{}]*\}", " ", s)
    s = re.sub(r"(?<=\d)[  ](?=\d{3}\b)", "", s)  # séparateur de milliers « 12 000 »
    neg = re.match(r"\s*[-]", s) is not None

    m = _FRAC.search(s)
    if m:
        num, den = nombre_latex(m.group(1)), nombre_latex(m.group(2))
        if num is None or den in (None, 0):
            return None
        valeur = abs(num) / abs(den)
        avant = s[: m.start()].strip()
        entier = re.search(r"(\d+)\s*$", avant)
        if entier:  # nombre mixte 2\frac{1}{3}
            valeur += int(entier.group(1))
        if neg or (num < 0) != (den < 0):
            valeur = -valeur
        return valeur

    m = _NOMBRE.search(s)
    if not m:
        return None
    brut = m.group(0).replace(",", ".").replace(" ", "")
    if "/" in brut:
        a, b = brut.split("/")
        if float(b) == 0:
            return None
        valeur = float(a) / float(b)
    else:
        valeur = float(brut)
    reste = s[m.end() :]
    puissance = re.match(r"\s*(?:\\times|\\cdot|×|\*|x)\s*10\s*\^\s*\{?\s*([-+−]?\d+)\s*\}?", reste)
    if puissance:
        valeur *= 10 ** int(puissance.group(1).replace("−", "-"))
    elif re.match(r"\s*\\?%", reste):
        valeur /= 100
    return valeur


def extraire_nombre(texte: str) -> float | None:
    """Valeur numérique de la réponse finale, ou None."""
    for fragment in _candidats(texte):
        valeur = nombre_latex(fragment)
        if valeur is not None:
            return valeur
    return None


def correct_numerique(
    valeur: float | None, attendu: float, tolerance: float | None = None
) -> bool:
    """Juste si |valeur − attendu| ≤ tolérance × |attendu|.

    Même convention que ``backend/quiz/correction.py`` : la tolérance des
    fiches est RELATIVE (0,01 = 1 %) et un attendu nul exige |valeur| ≤ 1e-9.
    Sans tolérance (XES3G5M), un epsilon relatif de 1e-6 couvre les réponses
    exactes (entiers, fractions écrites en décimal arrondi exclues).
    """
    if valeur is None or not math.isfinite(valeur):
        return False
    if not attendu:
        return abs(valeur) <= 1e-9
    return abs(valeur - attendu) <= (tolerance or 1e-6) * abs(attendu)


def corriger(item: dict, texte: str) -> tuple[str | None, bool]:
    """Réponse extraite (texte) et justesse pour un item de banque."""
    if item["format"] == "qcm":
        lettre = extraire_lettre(texte, len(item["options"]))
        return lettre, lettre is not None and LETTRES.index(lettre) == item["bonne_option"]
    valeur = extraire_nombre(texte)
    juste = correct_numerique(valeur, item["valeur"], item.get("tolerance"))
    return (None if valeur is None else repr(valeur)), juste
