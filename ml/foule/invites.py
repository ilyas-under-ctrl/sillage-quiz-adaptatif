"""Invites (prompts) : chinois pour XES3G5M, français pour nos annales.

On autorise un raisonnement court mais on impose une dernière ligne fixe,
facile à extraire. Si le modèle n'y arrive pas dans le budget de jetons, le
runner relance une courte continuation forcée (``RELANCE``).
"""

from __future__ import annotations

from .reponses import LETTRES

SYSTEME = {
    "fr": "Tu es un élève de classe préparatoire qui passe un concours d'entrée. "
    "Raisonne brièvement, puis conclus.",
    "zh": "你是一名正在做数学题的小学生。请简短地思考，然后给出答案。",
}

CONSIGNE = {
    ("fr", "qcm"): "Raisonne en quelques lignes au plus, puis termine par une ligne "
    "exactement de la forme « Réponse finale : X » où X est la lettre de l'option choisie.",
    ("fr", "numerique"): "Raisonne en quelques lignes au plus, puis termine par une ligne "
    "exactement de la forme « Réponse finale : v » où v est la valeur numérique.",
    ("zh", "qcm"): "请简短推理（不超过几行），最后一行必须严格写成“答案：X”，X 为所选选项的字母。",
    ("zh", "numerique"): "请简短推理（不超过几行），最后一行必须严格写成“答案：v”，v 为数值（只写数字）。",
}

# Continuation forcée quand aucune réponse n'a été extraite.
RELANCE = {"fr": "\n\nRéponse finale :", "zh": "\n\n答案："}


def texte_question(item: dict) -> str:
    """Énoncé complet (contexte, énoncé, options lettrées, consigne)."""
    morceaux = []
    if item.get("contexte"):
        morceaux.append(item["contexte"].strip())
    morceaux.append(item["enonce"].strip())
    if item["format"] == "qcm":
        morceaux.append("\n".join(f"{LETTRES[i]}. {o}" for i, o in enumerate(item["options"])))
    morceaux.append(CONSIGNE[(item["langue"], item["format"])])
    return "\n\n".join(morceaux)


def messages(item: dict) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEME[item["langue"]]},
        {"role": "user", "content": texte_question(item)},
    ]
