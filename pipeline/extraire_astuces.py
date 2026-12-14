"""Décomposition de chaque exercice en astuces (techniques) : étiquettes « argent ».

Pour chaque question dont la correction à l'aveugle est en accord avec la réponse stockée
(data/solutions/solutions.json, verification == "accord"), le modèle reçoit l'énoncé, le
contexte, les propositions, la bonne réponse, la correction vérifiée (et la figure), et rend :

- "type_exercice" : étiquette canonique courte du type d'exercice ;
- "astuces"       : techniques utilisées, chacune avec un nom générique réutilisable, une
                    description générique, un rôle ("cle" : le coup décisif ; "routine" : un
                    calcul standard) et l'étape de cette correction où elle sert ;
- "prerequis"     : notions de cours nécessaires ;
- "piege"         : le piège classique de l'exercice, ou "".

Ces étiquettes servent de base à une taxonomie des astuces et à l'entraînement de notre
propre classifieur multi-étiquettes ; cette étape ne produit que les étiquettes argent.

Appels en lots (-50 %), en cache par modèle et version de consigne
(data/extraction/cache_astuces), journalisés dans data/extraction/journal.jsonl. Résultat :
data/astuces/astuces.json {cle: {...}} et data/astuces/noms.csv (noms distincts, pour le
regroupement).

Depuis la racine du dépôt :
    python pipeline/extraire_astuces.py --plan                          # nombre, coût Haiku et Sonnet
    python pipeline/extraire_astuces.py --lot soumettre --pilote 50 --budget 0.2
    python pipeline/extraire_astuces.py --lot soumettre --pilote 50 --modele sonnet --budget 1
    python pipeline/extraire_astuces.py --lot recuperer                  # range les lots terminés
    python pipeline/extraire_astuces.py --bilan --pilote 50              # valide, écrit astuces.json et noms.csv
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rediger_solutions as rs  # noqa: E402
from diagnostiquer_distracteurs import (  # noqa: E402
    EFFORT, JETONS_PAR_CARACTERE, JETONS_PAR_FIGURE, MODELES, REFLEXION_COUPEE, cout_lot)
from fournisseur_claude import contenu as blocs_contenu, systeme  # noqa: E402
from fournisseurs import charger_env  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SOLUTIONS = ROOT / "data" / "solutions" / "solutions.json"
REFERENTIEL = ROOT / "data" / "referentiel" / "chapitres.json"
TRAVAIL = ROOT / "data" / "extraction"
CACHE = TRAVAIL / "cache_astuces"
LOTS = TRAVAIL / "lots_astuces"
SORTIE = ROOT / "data" / "astuces" / "astuces.json"
NOMS = ROOT / "data" / "astuces" / "noms.csv"

MODELE = MODELES["haiku"]
VERSION = "v1"  # version de la consigne : dans la clé de cache et le nom du fichier
MAX_TOKENS = 4000
SORTIE_ESTIMEE = 450  # jetons par question, tant qu'aucun pilote n'a mesuré mieux
ROLES = ("cle", "routine")
MAX_CLES = 3

CONSIGNE = """Tu es professeur de mathématiques et de physique-chimie et tu prépares des élèves \
de 2e année du baccalauréat marocain (sciences mathématiques, sciences physiques) aux concours \
d'entrée des écoles d'ingénieurs ENSA et ENSAM.

On te donne UNE question de concours : énoncé, éventuel contexte commun, propositions s'il \
s'agit d'un QCM, la bonne réponse, une correction vérifiée et parfois la figure. Décompose la \
résolution en ASTUCES : les techniques, méthodes et coups qu'un élève doit connaître pour la \
réussir. Ces astuces servent à construire un catalogue commun à des centaines d'exercices.

Rends :
- "type_exercice" : étiquette courte et canonique du type d'exercice, par exemple « Limite en un \
point, forme indéterminée 0/0 » ou « Chute libre avec vitesse initiale » ;
- "astuces" : la liste des techniques utilisées, dans l'ordre de la correction. Pour chacune :
  - "nom" : 2 à 6 mots, en français, GÉNÉRIQUE et réutilisable d'un exercice à l'autre (par \
exemple « Expression conjuguée », « Télescopage », « Conservation de l'énergie mécanique », \
« Changement de variable ») ; jamais propre à l'exercice (pas « calcul de la limite de cet \
exercice ») et jamais le nom du chapitre lui-même ;
  - "description" : une phrase générique qui décrit la technique SANS les données de l'exercice ;
  - "role" : "cle" pour le coup décisif sans lequel l'exercice est difficile, "routine" pour une \
étape de calcul standard ; 1 à 3 astuces "cle" au plus ;
  - "etape" : l'étape de CETTE correction où elle sert, en quelques mots ;
- "prerequis" : les notions de cours nécessaires, en noms courts ;
- "piege" : le piège classique de cet exercice en une phrase courte, ou "" s'il n'y en a pas.

Réponds UNIQUEMENT par un objet JSON, sans texte autour :
{"type_exercice": "…", "astuces": [{"nom": "…", "description": "…", "role": "cle", "etape": "…"}],
 "prerequis": ["…"], "piege": "…"}
Dans les chaînes JSON, les antislashs LaTeX s'écrivent \\\\."""


# ================================================================= sélection
def charger_questions() -> list[dict]:
    """Questions utilisables (mêmes exclusions que rediger_solutions), tous types et matières,
    dont la correction à l'aveugle est en accord avec la réponse stockée."""
    solutions = {}
    if SOLUTIONS.exists():
        solutions = json.loads(SOLUTIONS.read_text(encoding="utf-8")).get("solutions", {})
    retenues = []
    for q in rs.charger_questions():
        s = solutions.get(q["id"]) or {}
        if s.get("verification") != "accord" or not (s.get("solution") or "").strip():
            continue
        retenues.append(dict(q, solution_verifiee=s["solution"]))
    return retenues


def chapitres() -> dict[str, str]:
    if not REFERENTIEL.exists():
        return {}
    ref = json.loads(REFERENTIEL.read_text(encoding="utf-8"))
    return {c["id"]: c["nom"] for liste in ref.get("matieres", {}).values() for c in liste}


# ================================================================= requêtes
def bonne_reponse(q: dict) -> str:
    options, bonne = q.get("options") or [], q.get("bonne_reponse")
    if q.get("type") == "qcm" and isinstance(bonne, int) and 0 <= bonne < len(options):
        return f"{chr(65 + bonne)} : {options[bonne]}"
    reponse = q.get("reponse") or ""
    return f"{reponse} ({q['unite']})" if q.get("unite") else reponse


def demande(q: dict) -> str:
    lignes = [f"Concours {q['concours']} {q.get('annee') or ''}, {q['matiere']}."]
    if q.get("contexte"):
        lignes += ["", "Contexte commun :", q["contexte"]]
    lignes += ["", "Question :", q["enonce"]]
    if q.get("type") == "qcm" and q.get("options"):
        lignes += ["", "Propositions :"] + [f"{chr(65 + i)} : {o}" for i, o in enumerate(q["options"])]
    fig = q.get("figure") or {}
    if fig.get("description"):
        lignes += ["", f"Description de la figure : {fig['description']}"]
    lignes += ["", f"Bonne réponse : {bonne_reponse(q)}", "", "Correction vérifiée :", q["solution_verifiee"]]
    return "\n".join(lignes)


def contenu(q: dict) -> list[dict]:
    image = rs.image_figure(q)
    return blocs_contenu([("Figure de l'énoncé :", image.read_bytes())] if image else [], demande(q))


def fichier_cache(q: dict, modele: str = MODELE) -> Path:
    image = rs.image_figure(q)
    h = hashlib.sha256()
    for part in (modele, json.dumps(REFLEXION_COUPEE.get(modele)), EFFORT, VERSION, CONSIGNE, demande(q)):
        h.update(part.encode("utf-8"))
    if image:
        h.update(image.read_bytes())
    return CACHE / f"{q['id']}-{modele.removeprefix('claude-')}-{VERSION}-{h.hexdigest()[:12]}.json"


def parametres(q: dict, modele: str = MODELE) -> dict:
    return {
        "model": modele,
        "max_tokens": MAX_TOKENS,
        "system": systeme(CONSIGNE),
        "thinking": REFLEXION_COUPEE[modele],
        "output_config": {"effort": EFFORT},
        "messages": [{"role": "user", "content": contenu(q)}],
    }


def sortie_mesuree(questions: list[dict], modele: str) -> tuple[float, int] | None:
    jetons = []
    for q in questions:
        chemin = fichier_cache(q, modele)
        if chemin.exists():
            n = json.loads(chemin.read_text(encoding="utf-8")).get("_jetons_sortie")
            if isinstance(n, int) and n > 0:
                jetons.append(n)
    return (sum(jetons) / len(jetons), len(jetons)) if jetons else None


def estimation(questions: list[dict], modele: str, sortie_par_question: float | None = None) -> float:
    """Coût probable en lot (-50 %), sans compter sur le cache de prompt."""
    caracteres = sum(len(CONSIGNE) + len(demande(q)) for q in questions)
    figures = sum(1 for q in questions if rs.image_figure(q))
    return cout_lot(modele, caracteres * JETONS_PAR_CARACTERE + figures * JETONS_PAR_FIGURE,
                    len(questions) * (sortie_par_question or SORTIE_ESTIMEE))


# ================================================================= lecture et validation
def lire_reponse(texte: str) -> dict:
    """JSON tolérant (antislashs LaTeX) ; ValueError si la liste "astuces" manque."""
    donnees = rs.restaurer_latex(rs.lire_json_souple(texte, ancre="type_exercice"))
    if not isinstance(donnees, dict) or not isinstance(donnees.get("astuces"), list):
        raise ValueError('pas de liste "astuces"')
    return donnees


def cle_nom(nom: str) -> str:
    """Clé de regroupement d'un nom : casse, accents, espaces et ponctuation finale ignorés."""
    sans_accents = "".join(c for c in unicodedata.normalize("NFD", nom) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[.;:!?«»\"']", " ", sans_accents)).strip().casefold()


def propre(texte) -> str:
    return re.sub(r"\s+", " ", str(texte or "")).strip()


def valider(q: dict, r: dict, noms_chapitres: dict[str, str] | None = None) -> tuple[dict, list[str]]:
    """(résultat normalisé, problèmes) ; le résultat n'est retenu que sans problème."""
    if not isinstance(r, dict):
        return {}, ["pas un objet"]
    problemes = []
    type_exercice = propre(r.get("type_exercice"))
    if not type_exercice:
        problemes.append("type_exercice vide")
    chapitre = (noms_chapitres or {}).get(q.get("chapitre") or "", "")
    interdits = {cle_nom(chapitre), cle_nom(re.sub(r"\(.*?\)", "", chapitre))} - {""}
    astuces, vus = [], set()
    brutes = r.get("astuces") if isinstance(r.get("astuces"), list) else []
    if not brutes:
        problemes.append("aucune astuce")
    for n, a in enumerate(brutes, 1):
        if not isinstance(a, dict):
            problemes.append(f"astuce {n} : pas un objet")
            continue
        nom, description = propre(a.get("nom")), propre(a.get("description"))
        role, etape = propre(a.get("role")).lower(), propre(a.get("etape"))
        if not nom:
            problemes.append(f"astuce {n} : nom vide")
            continue
        if cle_nom(nom) in interdits:
            problemes.append(f"astuce {n} : nommée d'après le chapitre (« {nom} »)")
        if not description:
            problemes.append(f"astuce {n} ({nom}) : description vide")
        if role not in ROLES:
            problemes.append(f"astuce {n} ({nom}) : rôle inconnu « {role} »")
        if cle_nom(nom) in vus:  # même astuce citée deux fois : on garde la première
            continue
        vus.add(cle_nom(nom))
        astuces.append({"nom": nom, "description": description, "role": role, "etape": etape})
    nb_cles = sum(1 for a in astuces if a["role"] == "cle")
    if astuces and nb_cles == 0:
        problemes.append("aucune astuce « cle »")
    if nb_cles > MAX_CLES:
        problemes.append(f"{nb_cles} astuces « cle » (au plus {MAX_CLES})")
    prerequis = r.get("prerequis")
    if not isinstance(prerequis, list):
        problemes.append("prerequis n'est pas une liste")
        prerequis = []
    piege = r.get("piege")
    if piege is not None and not isinstance(piege, str):
        problemes.append("piege n'est pas un texte")
    resultat = {"type_exercice": type_exercice, "astuces": astuces,
                "prerequis": [p for p in (propre(x) for x in prerequis) if p], "piege": propre(piege)}
    return resultat, problemes


# ================================================================= bilan
def agreger(resultats: dict[str, dict], questions: dict[str, dict]) -> list[dict]:
    """Une ligne par (nom, rôle, matière, chapitre) : nom et description les plus fréquents, effectif."""
    groupes: dict[tuple, dict] = defaultdict(lambda: {"noms": Counter(), "descriptions": Counter(), "count": 0})
    for cle, r in resultats.items():
        q = questions[cle]
        for a in r["astuces"]:
            g = groupes[(cle_nom(a["nom"]), a["role"], q["matiere"], q.get("chapitre") or "")]
            g["noms"][a["nom"]] += 1
            g["descriptions"][a["description"]] += 1
            g["count"] += 1
    lignes = [{"nom": g["noms"].most_common(1)[0][0], "description": g["descriptions"].most_common(1)[0][0],
               "role": role, "matiere": matiere, "chapitre": chapitre, "count": g["count"]}
              for (_, role, matiere, chapitre), g in groupes.items()]
    return sorted(lignes, key=lambda l: (-l["count"], cle_nom(l["nom"]), l["role"], l["matiere"], l["chapitre"]))


def bilan(questions: list[dict], modele: str) -> None:
    noms_chapitres = chapitres()
    resultats, invalides, jetons = {}, [], []
    for q in questions:
        chemin = fichier_cache(q, modele)
        if not chemin.exists():
            continue
        r = json.loads(chemin.read_text(encoding="utf-8"))
        resultat, problemes = valider(q, r, noms_chapitres)
        if problemes:
            invalides.append((q["id"], problemes))
            continue
        resultats[q["id"]] = resultat
        jetons.append(r.get("_jetons_sortie") or 0)
    if not resultats and not invalides:
        print(f"aucune réponse en cache pour {modele} : rien n'est écrit")
        return
    print(f"{modele} : {len(resultats)} question(s) valide(s), {len(invalides)} invalide(s), "
          f"sur {len(questions)} sélectionnée(s)")
    for cle, problemes in invalides:
        print(f"  invalide {cle} : {' ; '.join(problemes)}")
    if not resultats:
        print("aucune réponse valide : rien n'est écrit")
        return
    lignes = agreger(resultats, {q["id"]: q for q in questions})
    par_nom = Counter()
    cles_par_nom = Counter()
    affiche: dict[str, Counter] = defaultdict(Counter)
    for r in resultats.values():
        for a in r["astuces"]:
            par_nom[cle_nom(a["nom"])] += 1
            cles_par_nom[cle_nom(a["nom"])] += a["role"] == "cle"
            affiche[cle_nom(a["nom"])][a["nom"]] += 1
    total = sum(par_nom.values())
    print(f"jetons de sortie moyens : {sum(jetons) / len(jetons):.0f}")
    print(f"{total} astuces citées, {len(par_nom)} nom(s) distinct(s), "
          f"{sum(1 for n in par_nom.values() if n == 1)} cité(s) une seule fois ; "
          f"{len({r['type_exercice'] for r in resultats.values()})} type(s) d'exercice distinct(s)")
    print("30 noms les plus cités (effectif, dont « cle ») :")
    for cle, n in par_nom.most_common(30):
        print(f"  {n:5} {cles_par_nom[cle]:5}  {affiche[cle].most_common(1)[0][0]}")
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(resultats, ensure_ascii=False, indent=1), encoding="utf-8")
    with NOMS.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=["nom", "description", "role", "matiere", "chapitre", "count"])
        ecrivain.writeheader()
        ecrivain.writerows(lignes)
    print(f"écrit dans {SORTIE.relative_to(ROOT)} et {NOMS.relative_to(ROOT)} ({len(lignes)} ligne(s))")


def plan(questions: list[dict], pilote: list[dict]) -> None:
    figures = sum(1 for q in questions if rs.image_figure(q))
    types = Counter(q.get("type") or "?" for q in questions)
    print(f"{len(questions)} question(s) en accord (dont {figures} avec figure) : "
          + ", ".join(f"{t} {n}" for t, n in sorted(types.items())))
    for modele in MODELES.values():
        mesure = sortie_mesuree(questions, modele)
        sortie = mesure[0] if mesure else SORTIE_ESTIMEE
        origine = f"mesurée sur {mesure[1]} réponse(s)" if mesure else "estimée"
        restant = [q for q in questions if not fichier_cache(q, modele).exists()]
        restant_pilote = [q for q in pilote if not fichier_cache(q, modele).exists()]
        print(f"  {modele:18} sortie {sortie:.0f} jetons/question ({origine}) ; en lot : "
              f"tout {estimation(restant, modele, sortie):.2f} $ ({len(questions) - len(restant)} en cache), "
              f"pilote de {len(pilote)} {estimation(restant_pilote, modele, sortie):.3f} $")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--lot", choices=["soumettre", "recuperer"])
    ap.add_argument("--bilan", action="store_true")
    ap.add_argument("--reparer", action="store_true", help="relire les réponses illisibles des lots récupérés")
    ap.add_argument("--modele", choices=sorted(MODELES) + sorted(MODELES.values()), default="haiku",
                    help="haiku (défaut) ou sonnet, ou l'identifiant complet")
    ap.add_argument("--pilote", type=int, help="ne traiter qu'un échantillon stratifié de N questions")
    ap.add_argument("--budget", type=float, default=2.0, help="plafond en dollars pour cet envoi")
    args = ap.parse_args()
    charger_env()
    modele = MODELES.get(args.modele, args.modele)

    toutes = charger_questions()
    questions = rs.pilote(toutes, args.pilote) if args.pilote else toutes
    if args.plan or not (args.lot or args.bilan or args.reparer):
        plan(toutes, rs.pilote(toutes, args.pilote or 50))
    if args.lot == "soumettre":
        mesure = sortie_mesuree(questions, modele)
        rs.soumettre(questions, args.budget, modele=modele, lots=LOTS, prefixe="a",
                     fichier=lambda q: fichier_cache(q, modele), params=lambda q: parametres(q, modele),
                     estimer=lambda qs: estimation(qs, modele, mesure[0] if mesure else None))
    elif args.lot == "recuperer":
        rs.recuperer(modele=modele, lots=LOTS, cache=CACHE, etape="astuces", lire=lire_reponse)
    if args.reparer:
        rs.reparer(modele=modele, lots=LOTS, cache=CACHE, lire=lire_reponse)
    if args.bilan:
        bilan(questions, modele)


if __name__ == "__main__":
    main()
