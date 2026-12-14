"""Correction des réponses des candidats.

Une réponse courte numérique est comparée avec une tolérance relative. La saisie
du candidat n'est jamais passée à eval ni à sympify : elle est analysée par un
petit évaluateur qui n'accepte que des nombres, + - * / ^, des parenthèses et
quelques fonctions (sqrt, ln, log, exp, sin, cos, tan, pi, e).
"""

from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import dataclass

from banque.models import Question

_FONCTIONS = {
    "sqrt": math.sqrt, "racine": math.sqrt, "ln": math.log, "log": math.log10, "exp": math.exp,
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "arctan": math.atan, "abs": abs,
}
_CONSTANTES = {"pi": math.pi, "e": math.e}
_BINAIRES = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
             ast.Div: operator.truediv, ast.Pow: operator.pow}
_UNAIRES = {ast.UAdd: operator.pos, ast.USub: operator.neg}
LONGUEUR_MAX = 80


class SaisieInvalide(ValueError):
    pass


def _normaliser(texte: str) -> str:
    t = texte.strip().replace("$", "").replace(" ", "").replace("\u2212", "-")
    t = t.replace("\\times", "*").replace("×", "*").replace("\\cdot", "*").replace("·", "*")
    t = t.replace("\\pi", "pi").replace("π", "pi").replace("\\sqrt", "sqrt").replace("√", "sqrt")
    t = t.replace("\\ln", "ln").replace("{", "(").replace("}", ")")
    t = re.sub(r"\\frac\((.+?)\)\((.+?)\)", r"((\1)/(\2))", t)
    # Virgule décimale française (« 3,2 ») et notation « 3,2.10^-3 ».
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    t = re.sub(r"(\d)\.10\^", r"\1*10^", t)
    t = t.replace("^", "**")
    return t


def evaluer(texte: str) -> float:
    """Valeur numérique d'une saisie, ou SaisieInvalide."""
    if not texte or len(texte) > LONGUEUR_MAX:
        raise SaisieInvalide("saisie vide ou trop longue")
    try:
        arbre = ast.parse(_normaliser(texte), mode="eval")
    except SyntaxError as exc:
        raise SaisieInvalide("expression illisible") from exc

    def calcul(noeud: ast.AST) -> float:
        if isinstance(noeud, ast.Expression):
            return calcul(noeud.body)
        if isinstance(noeud, ast.Constant) and isinstance(noeud.value, (int, float)) and not isinstance(noeud.value, bool):
            return float(noeud.value)
        if isinstance(noeud, ast.BinOp) and type(noeud.op) in _BINAIRES:
            gauche, droite = calcul(noeud.left), calcul(noeud.right)
            if isinstance(noeud.op, ast.Pow) and abs(droite) > 100:
                raise SaisieInvalide("exposant trop grand")
            valeur = _BINAIRES[type(noeud.op)](gauche, droite)
            if isinstance(valeur, complex):
                raise SaisieInvalide("résultat non réel")
            return valeur
        if isinstance(noeud, ast.UnaryOp) and type(noeud.op) in _UNAIRES:
            return _UNAIRES[type(noeud.op)](calcul(noeud.operand))
        if isinstance(noeud, ast.Name) and noeud.id in _CONSTANTES:
            return _CONSTANTES[noeud.id]
        if (isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Name) and noeud.func.id in _FONCTIONS
                and len(noeud.args) == 1 and not noeud.keywords):
            return float(_FONCTIONS[noeud.func.id](calcul(noeud.args[0])))
        raise SaisieInvalide("élément non autorisé dans l'expression")

    try:
        valeur = calcul(arbre)
    except (ZeroDivisionError, OverflowError, ValueError) as exc:
        raise SaisieInvalide("calcul impossible") from exc
    if isinstance(valeur, complex) or not math.isfinite(valeur):
        raise SaisieInvalide("valeur non finie")
    return valeur


@dataclass
class Resultat:
    correcte: bool | None  # None = « je ne sais pas » ou réponse à auto-évaluer
    auto_evaluation: bool = False
    message: str = ""


def corriger(question: Question, saisie: str | None, auto_evaluation: bool | None = None) -> Resultat:
    """Corrige une réponse. saisie vide = « je ne sais pas »."""
    if saisie is None or str(saisie).strip() == "":
        return Resultat(None, message="Sans réponse : 0 point au barème.")
    saisie = str(saisie).strip()

    if question.type == Question.Type.QCM:
        try:
            indice = int(saisie)
        except ValueError:
            raise SaisieInvalide("indice d'option attendu")
        if not 0 <= indice < len(question.options):
            raise SaisieInvalide("option inexistante")
        return Resultat(indice == question.bonne_reponse)

    if question.reponse_numerique is not None:
        valeur = evaluer(saisie)
        attendu = question.reponse_numerique
        tolerance = question.tolerance or 0.01
        ecart = abs(valeur - attendu) <= tolerance * max(abs(attendu), 1e-12) if attendu else abs(valeur) <= 1e-9
        return Resultat(bool(ecart))

    # Réponse symbolique (ensemble, expression) : comparaison simple, sinon le
    # candidat se juge lui-même après avoir vu la réponse attendue.
    if _normaliser(saisie) == _normaliser(question.reponse):
        return Resultat(True)
    if auto_evaluation is not None:
        return Resultat(bool(auto_evaluation), auto_evaluation=True)
    return Resultat(None, auto_evaluation=True, message="Compare ta réponse avec la réponse attendue.")


def points_bareme(correcte: bool | None) -> int:
    """Barème officiel ENSA / ENSAM : +2 juste, -1 faux, 0 sans réponse."""
    if correcte is None:
        return 0
    return 2 if correcte else -1
