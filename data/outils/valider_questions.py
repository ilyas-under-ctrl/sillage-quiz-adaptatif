"""Valide les fichiers de questions de la banque.

Usage, depuis la racine du dépôt :
    python data/outils/valider_questions.py data/questions

Chaque fichier JSON contient un objet {"sujet": {...}, "questions": [...]}.
Le script vérifie chaque question et affiche un bilan par matière, chapitre,
statut et origine. Il se termine en erreur si une question est invalide.

Format d'une question :
    id                  identifiant unique, ex. "ensa-2025-maths-q02"
    concours            "ENSA" ou "ENSAM"
    matiere             "mathematiques", "physique" ou "chimie"
    chapitre            identifiant du référentiel, ex. "M09"
    annee               année du sujet (null pour une variante)
    filiere             "SM", "PC" ou null
    origine             "annale" ou "variante"
    source              {"fichier", "page", "question_originale"} pour une annale
    groupe              identifiant de l'exercice partagé, ou null
    contexte            énoncé commun de l'exercice (LaTeX), ou null
    depend_de           id d'une question dont la réponse est nécessaire, ou null
    enonce              énoncé propre à la question (LaTeX)
    options             liste de 2 à 6 propositions (LaTeX)
    bonne_reponse       indice de la bonne option, à partir de 0
    explication         correction rédigée (LaTeX)
    difficulte_estimee  entier de 1 (très facile) à 5 (très difficile)
    forme               "A", "B" ou null (réservée aux tests diagnostiques)
    statut              "brouillon", "a_valider", "valide" ou "rejete"
    annotateur          qui a saisi ou annoté la question
    notes               remarques libres

Champs facultatifs (ajoutés pour les réponses courtes et le pipeline d'extraction ;
un fichier qui ne les contient pas reste valide) :
    type                "qcm" (par défaut) ou "reponse_courte"
    reponse             réponse attendue d'une question à réponse courte (LaTeX)
    reponse_numerique   valeur numérique de la réponse courte, si elle en a une
    tolerance           tolérance relative pour la comparaison numérique (ex. 0.01)
    unite               unité de la réponse courte, ou null
    figure              null, ou {"page": "data/pages/<fichier>/p02.png",
                        "bbox": [x0, y0, x1, y1] en fractions de la page,
                        "fichier": "figures/<id>.png", "description": "..."}
    provenance_reponse  "corrige" (corrigé publié), "modele" (résolue par un modèle)
                        ou "equipe" (résolue par l'équipe)
    confiance_extraction  confiance du transcripteur dans la saisie, de 0 à 1
    langue              "fr" ou "ar"
    reponse_corrige     réponse du corrigé publié quand elle est fausse (la bonne
                        réponse est alors dans bonne_reponse / reponse)
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENTIEL = ROOT / "referentiel" / "chapitres.json"

CHAMPS = {
    "id", "concours", "matiere", "chapitre", "annee", "filiere", "origine", "source",
    "groupe", "contexte", "depend_de", "enonce", "options", "bonne_reponse",
    "explication", "difficulte_estimee", "forme", "statut", "annotateur", "notes",
}
CHAMPS_FACULTATIFS = {
    "type", "reponse", "reponse_numerique", "tolerance", "unite", "figure",
    "provenance_reponse", "confiance_extraction", "langue", "reponse_corrige",
}
VALEURS_FACULTATIVES = {
    "type": {"qcm", "reponse_courte"},
    "provenance_reponse": {"corrige", "modele", "equipe", None},
    "langue": {"fr", "ar"},
}
VALEURS = {
    "concours": {"ENSA", "ENSAM"},
    "matiere": {"mathematiques", "physique", "chimie"},
    # SE et ST : séries sciences expérimentales et sciences techniques des anciens
    # sujets ENSAM, qui avaient une épreuve distincte de celle des SM.
    "filiere": {"SM", "PC", "SE", "ST", None},
    "origine": {"annale", "variante"},
    "forme": {"A", "B", None},
    "statut": {"brouillon", "a_valider", "valide", "rejete"},
}

# Correspondance entre la difficulté annotée et la difficulté b de l'échelle IRT.
DIFFICULTE_VERS_B = {1: -2.0, 2: -1.0, 3: 0.0, 4: 1.0, 5: 2.0}


def charger_chapitres() -> dict[str, str]:
    """Retourne {identifiant de chapitre: matière}."""
    data = json.loads(REFERENTIEL.read_text(encoding="utf-8"))
    return {ch["id"]: matiere for matiere, chapitres in data["matieres"].items() for ch in chapitres}


def erreurs_question(q: dict, chapitres: dict[str, str]) -> list[str]:
    """Retourne la liste des problèmes d'une question (vide si elle est valide)."""
    errs: list[str] = []
    manquants = CHAMPS - q.keys()
    inconnus = q.keys() - CHAMPS - CHAMPS_FACULTATIFS
    if manquants:
        errs.append(f"champs manquants : {sorted(manquants)}")
    if inconnus:
        errs.append(f"champs inconnus : {sorted(inconnus)}")
    if manquants:
        return errs

    for champ, permis in VALEURS.items():
        if q[champ] not in permis:
            errs.append(f"{champ} = {q[champ]!r} hors de {sorted(map(str, permis))}")
    if q["chapitre"] not in chapitres:
        errs.append(f"chapitre inconnu : {q['chapitre']!r}")
    elif chapitres[q["chapitre"]] != q["matiere"]:
        errs.append(f"le chapitre {q['chapitre']} n'appartient pas à {q['matiere']}")

    for champ, permis in VALEURS_FACULTATIVES.items():
        if champ in q and q[champ] not in permis:
            errs.append(f"{champ} = {q[champ]!r} hors de {sorted(map(str, permis))}")

    options = q["options"]
    if q.get("type", "qcm") == "reponse_courte":
        if not str(q.get("reponse") or "").strip():
            errs.append("une question à réponse courte doit indiquer sa réponse attendue")
        if options:
            errs.append("une question à réponse courte n'a pas d'options")
        if q["bonne_reponse"] is not None:
            errs.append("bonne_reponse doit valoir null pour une réponse courte")
        valeur = q.get("reponse_numerique")
        if valeur is not None and not isinstance(valeur, (int, float)):
            errs.append("reponse_numerique doit être un nombre ou null")
    elif not isinstance(options, list) or not 2 <= len(options) <= 6 or not all(isinstance(o, str) and o.strip() for o in options):
        errs.append("options : liste de 2 à 6 textes non vides attendue")
    elif len(set(options)) != len(options):
        errs.append("options en double")
    elif not (isinstance(q["bonne_reponse"], int) and 0 <= q["bonne_reponse"] < len(options)):
        errs.append("bonne_reponse doit être un indice valide des options")

    figure = q.get("figure")
    if figure is not None:
        bbox = figure.get("bbox") if isinstance(figure, dict) else None
        if not (isinstance(bbox, list) and len(bbox) == 4 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in bbox)
                and bbox[0] < bbox[2] and bbox[1] < bbox[3]):
            errs.append("figure.bbox : [x0, y0, x1, y1] en fractions de la page attendu")
        elif not str(figure.get("page") or "").strip():
            errs.append("figure.page : image de la page attendue")
    confiance = q.get("confiance_extraction")
    if confiance is not None and not (isinstance(confiance, (int, float)) and 0 <= confiance <= 1):
        errs.append("confiance_extraction doit appartenir à [0, 1]")

    if not isinstance(q["enonce"], str) or not q["enonce"].strip():
        errs.append("enonce vide")
    if q["difficulte_estimee"] not in DIFFICULTE_VERS_B:
        errs.append("difficulte_estimee doit valoir 1, 2, 3, 4 ou 5")

    if q["origine"] == "annale":
        if not isinstance(q["annee"], int):
            errs.append("une annale doit avoir une année")
        source = q["source"] or {}
        if not source.get("fichier"):
            errs.append("une annale doit indiquer son fichier source")
    elif q["forme"] is not None:
        errs.append("une variante ne peut pas appartenir à une forme diagnostique")

    if q["statut"] == "valide":
        if not str(q["explication"]).strip():
            errs.append("une question validée doit avoir une explication")
        if q["depend_de"]:
            errs.append("une question validée ne peut pas dépendre d'une autre (IRT : réponses indépendantes)")
    if q["groupe"] and not str(q["contexte"] or "").strip():
        errs.append("une question d'un groupe doit reprendre le contexte de l'exercice")
    return errs


def main(dossier: Path) -> int:
    """Valide tous les fichiers JSON du dossier et affiche un bilan."""
    chapitres = charger_chapitres()
    vus: set[str] = set()
    questions: list[dict] = []
    nb_erreurs = 0

    fichiers = [dossier] if dossier.is_file() else sorted(dossier.rglob("*.json"))
    for fichier in fichiers:
        try:
            data = json.loads(fichier.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"{fichier}: JSON invalide ({exc})")
            nb_erreurs += 1
            continue
        for q in data.get("questions", []):
            errs = erreurs_question(q, chapitres)
            qid = q.get("id", "?")
            if qid in vus:
                errs.append("identifiant déjà utilisé")
            vus.add(qid)
            for err in errs:
                print(f"{fichier.name} / {qid} : {err}")
            nb_erreurs += len(errs)
            questions.append(q)

    print(f"\n{len(questions)} questions, {nb_erreurs} erreur(s)")
    for champ in ("matiere", "statut", "origine", "concours", "forme"):
        print(f"  par {champ} : {dict(Counter(q.get(champ) for q in questions))}")
    print(f"  par chapitre : {dict(sorted(Counter(q.get('chapitre') for q in questions).items()))}")
    return 1 if nb_erreurs else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "questions"))
