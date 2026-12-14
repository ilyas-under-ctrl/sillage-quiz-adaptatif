"""Diagnostic des distracteurs : pour chaque mauvaise option d'un QCM, l'erreur probable.

Pour chaque QCM utilisable dont la correction à l'aveugle a donné la même option que la
réponse stockée (« accord » dans data/solutions/solutions.json), le modèle reçoit l'énoncé,
les propositions, la lettre de la bonne réponse et la correction vérifiée. Pour chaque
MAUVAISE option, il rend :

- "erreur"    : l'erreur que l'élève a probablement commise pour tomber sur cette option ;
- "categorie" : une catégorie de la taxonomie fixe CATEGORIES (profil « erreurs fréquentes ») ;
- "retour"    : 1 à 2 phrases adressées à l'élève (tu), LaTeX entre $…$, qui pointent l'erreur
                sans donner la bonne réponse ;
- "plausible" : faux si l'option est un simple remplissage qu'aucune erreur typique n'atteint.

Seuls les accords sont pris : sinon la « mauvaise » option pourrait être la bonne. Les
réponses sont validées au bilan (toutes les mauvaises options présentes, pas la bonne,
catégorie connue, retour non vide) ; une réponse invalide est écartée et listée.

Fuites : un retour qui donne la réponse (la nomme, en donne la valeur, ou une étape décisive)
est écarté OPTION PAR OPTION au bilan, d'après une heuristique de phrases et le verdict d'un
juge (Claude Haiku, --juger-fuites, une requête par question, cache_fuites/<modèle auteur>/).
Les retours écartés sont listés dans data/distracteurs/fuites_<modèle>.json.

Appels en lots (-50 %), en cache par modèle (data/extraction/cache_distracteurs) et
journalisés dans data/extraction/journal.jsonl. Résultat : data/distracteurs/distracteurs.json,
{cle de la question : {"options": {"<indice>": {...}}}}.

Depuis la racine du dépôt :
    python pipeline/diagnostiquer_distracteurs.py --plan                     # nombre, coût Haiku et Sonnet
    python pipeline/diagnostiquer_distracteurs.py --lot soumettre --pilote 50 --budget 1
    python pipeline/diagnostiquer_distracteurs.py --lot soumettre --pilote 50 --modele sonnet --budget 2
    python pipeline/diagnostiquer_distracteurs.py --lot recuperer             # range les lots terminés
    python pipeline/diagnostiquer_distracteurs.py --juger-fuites --modele sonnet --lot soumettre --budget 1
    python pipeline/diagnostiquer_distracteurs.py --juger-fuites --modele sonnet --lot recuperer
    python pipeline/diagnostiquer_distracteurs.py --bilan --pilote 50          # valide et écrit distracteurs.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rediger_solutions as rs  # noqa: E402
from fournisseur_claude import PRIX, REMISE_LOT, contenu as blocs_contenu, systeme  # noqa: E402
from fournisseurs import charger_env  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SOLUTIONS = ROOT / "data" / "solutions" / "solutions.json"
TRAVAIL = ROOT / "data" / "extraction"
CACHE = TRAVAIL / "cache_distracteurs"
LOTS = TRAVAIL / "lots_distracteurs"
SORTIE = ROOT / "data" / "distracteurs" / "distracteurs.json"

MODELES = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5"}
MODELE = MODELES["haiku"]
# Sans réflexion : la correction vérifiée est fournie, il reste à remonter de chaque option à
# l'erreur qui y mène. Haiku 5.5 accepte {"type": "disabled"} jusqu'à l'effort high ;
# Sonnet 5.5 refuse "disabled" (erreur 400) et coupe la réflexion avec "between_tools".
REFLEXION_COUPEE = {"claude-haiku-5-5": {"type": "disabled"}, "claude-sonnet-5-5": {"type": "between_tools"}}
EFFORT = "low"
MAX_TOKENS = 4000
SORTIE_ESTIMEE = 350  # jetons par question, tant qu'aucun pilote n'a mesuré mieux
JETONS_PAR_CARACTERE = 1 / 3  # français + LaTeX
JETONS_PAR_FIGURE = 900

CATEGORIES = {
    "calcul": "erreur de calcul algébrique ou numérique (développement, simplification, fraction, puissance)",
    "signe": "erreur de signe ou de sens (inégalité, orientation, sens d'un vecteur, d'un courant)",
    "formule": "formule fausse, mal retenue ou appliquée hors de son cas (facteur oublié, exposant, coefficient)",
    "unite": "unités, conversions, puissances de dix, grandeur exprimée dans la mauvaise unité",
    "lecture_enonce": "donnée ou figure mal lue, grandeur demandée confondue avec une autre, question mal comprise",
    "notion": "confusion entre deux notions ou définitions (période et fréquence, masse et quantité de matière…)",
    "hypothese": "condition d'application oubliée (domaine de définition, cas limite, hypothèse d'un théorème)",
    "approximation": "arrondi prématuré, approximation abusive ou ordre de grandeur faux",
    "raisonnement": "erreur de logique (réciproque, implication, cas oublié, conclusion qui ne suit pas)",
    "autre": "aucune des catégories précédentes",
}

CONSIGNE = f"""Tu es professeur de mathématiques et de physique-chimie et tu prépares des élèves \
de 2e année du baccalauréat marocain (sciences mathématiques, sciences physiques) aux concours \
d'entrée des écoles d'ingénieurs ENSA et ENSAM.

On te donne UNE question de QCM : énoncé, éventuel contexte commun, propositions, parfois la \
figure, la lettre de la bonne réponse et une correction vérifiée. La bonne réponse est sûre : \
ne la remets pas en cause.

Pour CHAQUE mauvaise option (et seulement elles), retrouve l'erreur qu'un élève a le plus \
probablement commise pour tomber exactement sur cette option. Refais le calcul fautif pour \
t'assurer qu'il mène bien à cette valeur ; si aucune erreur typique n'y mène, dis-le.

Pour chaque mauvaise option :
- "erreur" : l'erreur en quelques mots (12 mots au plus), par exemple « facteur 1/2 oublié » ;
- "categorie" : exactement une de ces étiquettes :
{chr(10).join(f"  {cle} : {description}" for cle, description in CATEGORIES.items())}
- "retour" : 1 à 2 phrases en français adressées à l'élève (tu), qui nomment son erreur et \
la piste pour la corriger ; mathématiques en LaTeX entre $...$ ; ne donne ni la lettre ni la \
valeur de la bonne réponse (jamais « la bonne réponse est … ») : l'élève doit pouvoir se corriger \
lui-même ;
- "plausible" : true si une erreur typique d'élève mène à cette option, false si c'est un simple \
remplissage qu'on n'atteint par aucune erreur courante (le retour invite alors à refaire le \
calcul pas à pas).

Réponds UNIQUEMENT par un objet JSON, sans texte autour. Les clés de "options" sont les \
indices des mauvaises options (en partant de 0), sous forme de chaînes :
{{"options": {{"<indice>": {{"erreur": "…", "categorie": "…", "retour": "…", "plausible": true}}}}}}
Dans les chaînes JSON, les antislashs LaTeX s'écrivent \\\\."""


# ================================================================= sélection
def charger_questions() -> list[dict]:
    """QCM utilisables (mêmes exclusions que rediger_solutions) dont la correction est en accord."""
    solutions = {}
    if SOLUTIONS.exists():
        solutions = json.loads(SOLUTIONS.read_text(encoding="utf-8")).get("solutions", {})
    retenues = []
    for q in rs.charger_questions():
        options = q.get("options") or []
        bonne = q.get("bonne_reponse")
        if q.get("type") != "qcm" or len(options) < 2:
            continue
        if not isinstance(bonne, int) or isinstance(bonne, bool) or not 0 <= bonne < len(options):
            continue
        s = solutions.get(q["id"]) or {}
        if s.get("verification") != "accord" or not (s.get("solution") or "").strip():
            continue
        retenues.append(dict(q, solution_verifiee=s["solution"]))
    return retenues


def mauvaises(q: dict) -> list[int]:
    return [i for i in range(len(q["options"])) if i != q["bonne_reponse"]]

# ================================================================= grille des fuites et exemples
# Grille rédigée pour l'étalon (3 annotateurs à l'aveugle, vote majoritaire), citée mot pour mot
# dans les consignes v2 du juge et du rédacteur : le juge est évalué contre cet étalon.
RUBRIQUE = """LEAK if, after reading it, the student can identify the correct option WITHOUT doing \
the remaining reasoning: "option" = names/points to/singles out the correct option (or eliminates \
every other option); "valeur" = states the correct final result; "etape" = gives an intermediate \
result from which the answer follows by ONE immediate evaluation, reading or comparison. NOT a \
leak: describing the student's mistake; restating the WRONG value they got; suggesting a \
method/check/test whose execution is still genuine work; recalling a general course \
formula/definition that does not by itself single out the answer."""

# Exemples contrastés, inventés (aucun ne vient des questions de l'étalon).
EXEMPLES = """Exemples (retour montré à l'élève qui a choisi une mauvaise option) :
1. « Résoudre $2x+3=11$ » ; l'élève a choisi $x=7$.
   Fuite (valeur) : « Tu as ajouté 3 au lieu de le retrancher : $2x=8$, donc $x=4$. »
   Acceptable : « Tu as ajouté 3 au lieu de le retrancher des deux membres. Isole $2x$, puis divise. »
2. « Période d'un pendule simple de longueur $L$ » ; l'élève a oublié la racine.
   Fuite (etape) : « Tu as oublié la racine : $\\frac{4\\pi^2 L}{g}=4$, il ne reste qu'à la prendre. »
   Acceptable : « Ta valeur, $4\\ \\mathrm{s}$, oublie la racine de $T=2\\pi\\sqrt{L/g}$ : refais \
l'application numérique en gardant la racine jusqu'au bout. »
3. Signe d'une accélération ; l'élève a projeté le poids avec le mauvais signe.
   Fuite (option) : « Ton signe est faux ; la seule proposition avec un signe positif est la bonne. »
   Acceptable : « Ton signe est faux : reprends l'orientation de l'axe avant de projeter le poids. »"""


# ================================================================= diagnostic : versions de consigne
# v1 : consigne et requête du pilote et de l'exécution complète, inchangées (leur cache est payé).
# v2 : grille + exemples contrastés, et options désignées par leur LETTRE : en v1, le modèle
# renumérotait parfois les mauvaises options 0, 1, 2… au lieu de leurs indices.
CONSIGNE_V2 = CONSIGNE.replace(
    """Réponds UNIQUEMENT par un objet JSON, sans texte autour. Les clés de "options" sont les \
indices des mauvaises options (en partant de 0), sous forme de chaînes :
{"options": {"<indice>": {""",
    f"""Le retour ne doit pas donner la réponse. Grille utilisée pour le vérifier :
{RUBRIQUE}

{EXEMPLES}

Réponds UNIQUEMENT par un objet JSON, sans texte autour. Les clés de "options" sont les \
LETTRES des mauvaises options, exactement celles listées dans la requête :
{{"options": {{"<lettre>": {{""")
assert CONSIGNE_V2 != CONSIGNE
CONSIGNES = {"v1": CONSIGNE, "v2": CONSIGNE_V2}
VERSION_DIAGNOSTIC = "v1"


# ================================================================= requêtes
def demande(q: dict, version: str = "v1") -> str:
    bonne = q["bonne_reponse"]
    lignes = [f"Concours {q['concours']} {q.get('annee') or ''}, {q['matiere']}."]
    if q.get("contexte"):
        lignes += ["", "Contexte commun :", q["contexte"]]
    lignes += ["", "Question :", q["enonce"], "", "Propositions (lettre, indice : texte) :"]
    lignes += [f"{chr(65 + i)} ({i}) : {o}" for i, o in enumerate(q["options"])]
    fig = q.get("figure") or {}
    if fig.get("description"):
        lignes += ["", f"Description de la figure : {fig['description']}"]
    lignes += ["", f"Bonne réponse : {chr(65 + bonne)} ({bonne}) : {q['options'][bonne]}"]
    if version == "v1":
        lignes += ["Mauvaises options à diagnostiquer (indices) : " + ", ".join(str(i) for i in mauvaises(q))]
    else:
        lignes += ["Mauvaises options à diagnostiquer (clés) : " + ", ".join(chr(65 + i) for i in mauvaises(q))]
    lignes += ["", "Correction vérifiée :", q["solution_verifiee"]]
    return "\n".join(lignes)


def contenu(q: dict, version: str = "v1") -> list[dict]:
    image = rs.image_figure(q)
    return blocs_contenu([("Figure de l'énoncé :", image.read_bytes())] if image else [], demande(q, version))


def fichier_cache(q: dict, modele: str = MODELE, version: str = "v1") -> Path:
    image = rs.image_figure(q)
    h = hashlib.sha256()
    # v1 : clé d'origine, sans étiquette de version, pour retrouver le cache déjà payé.
    parts = (modele, json.dumps(REFLEXION_COUPEE.get(modele)), EFFORT, CONSIGNES[version], demande(q, version))
    for part in parts + ((version,) if version != "v1" else ()):
        h.update(part.encode("utf-8"))
    if image:
        h.update(image.read_bytes())
    etiquette = "" if version == "v1" else f"-{version}"
    return CACHE / f"{q['id']}-{modele.removeprefix('claude-')}{etiquette}-{h.hexdigest()[:12]}.json"


def parametres(q: dict, modele: str = MODELE, version: str = "v1") -> dict:
    return {
        "model": modele,
        "max_tokens": MAX_TOKENS,
        "system": systeme(CONSIGNES[version]),
        "thinking": REFLEXION_COUPEE[modele],
        "output_config": {"effort": EFFORT},
        "messages": [{"role": "user", "content": contenu(q, version)}],
    }


def sortie_mesuree(questions: list[dict], modele: str, version: str = "v1") -> tuple[float, int] | None:
    """Jetons de sortie moyens des réponses déjà en cache pour ce modèle (pilote), et leur nombre."""
    jetons = []
    for q in questions:
        chemin = fichier_cache(q, modele, version)
        if chemin.exists():
            n = json.loads(chemin.read_text(encoding="utf-8")).get("_jetons_sortie")
            if isinstance(n, int) and n > 0:
                jetons.append(n)
    return (sum(jetons) / len(jetons), len(jetons)) if jetons else None


def cout_lot(modele: str, jetons_entree: float, jetons_sortie: float, lot: bool = True) -> float:
    entree, sortie, _ = PRIX[modele]
    return (jetons_entree * entree + jetons_sortie * sortie) / 1e6 * (REMISE_LOT if lot else 1.0)


def estimation(questions: list[dict], modele: str, sortie_par_question: float | None = None,
               version: str = "v1") -> float:
    """Coût probable en lot (-50 %), sans compter sur le cache de prompt (consigne courte)."""
    caracteres = sum(len(CONSIGNES[version]) + len(demande(q, version)) for q in questions)
    figures = sum(1 for q in questions if rs.image_figure(q))
    return cout_lot(modele, caracteres * JETONS_PAR_CARACTERE + figures * JETONS_PAR_FIGURE,
                    len(questions) * (sortie_par_question or SORTIE_ESTIMEE))


# ================================================================= lecture et validation
def lire_reponse(texte: str) -> dict:
    """JSON tolérant (antislashs LaTeX) ; ValueError si le champ "options" manque."""
    donnees = rs.restaurer_latex(rs.lire_json_souple(texte, ancre="options"))
    if not isinstance(donnees, dict) or not isinstance(donnees.get("options"), dict):
        raise ValueError('pas de champ "options"')
    return donnees


def indice(cle, nb_options: int) -> int | None:
    """Clé d'option du modèle → indice : "2", 2, ou la lettre "C"."""
    texte = str(cle).strip()
    if texte.isdigit():
        return int(texte)
    if len(texte) == 1 and "A" <= texte.upper() < chr(65 + nb_options):
        return ord(texte.upper()) - 65
    return None


DONNE_LA_REPONSE = re.compile(
    r"(?i:\b(?:bonne|vraie)\s+(?:r[ée]ponse|option|proposition)\s+(?:est|[ée]tait|serait|c'est)\b"
    r"|\br[ée]ponse\s+(?:correcte|juste|exacte|attendue)\s+(?:est|[ée]tait)\b"
    r"|\bil\s+fallait\s+(?:choisir|cocher|r[ée]pondre)\b)")
CASE_VIDE = re.compile(r"(?i:bonne\s+r[ée]ponse|pas\s+de\s+diagnostic|non\s+applicable|aucun\s+diagnostic)")


def donne_la_reponse(retour: str, q: dict) -> bool:
    """Heuristique : le retour annonce-t-il la bonne réponse au lieu de pointer l'erreur ?"""
    if DONNE_LA_REPONSE.search(retour):
        return True
    lettre = chr(65 + q["bonne_reponse"])
    return bool(re.search(r"(?i:\b(?:r[ée]ponse|option|proposition|choix))\s*\(?" + lettre + r"\b", retour))


def case_vide(v) -> bool:
    """Entrée laissée pour la bonne option sans diagnostic : null, retour vide, « non applicable »."""
    if not isinstance(v, dict) or not str(v.get("retour") or "").strip():
        return True
    return bool(CASE_VIDE.search(f"{v.get('erreur') or ''} {v.get('retour') or ''}"))


def valider(q: dict, r: dict) -> tuple[dict, list[str], list[str]]:
    """(options normalisées par indice, problèmes, remarques) ; retenue seulement sans problème.

    Deux écarts de forme fréquents en v1 sont corrigés et notés en remarque :
    - une case laissée pour la bonne option (null, vide, « non applicable ») est ignorée ;
    - mauvaises options renumérotées 0, 1, 2… dans l'ordre au lieu de leurs indices (clés
      exactement 0..m-1, différentes des indices attendus) : on les remet à leur place.
    Un vrai diagnostic sur la bonne option reste un problème : il peut signaler une réponse
    stockée fausse (voir `suspects` au bilan)."""
    brutes = r.get("options") if isinstance(r, dict) else None
    if not isinstance(brutes, dict):
        return {}, ['pas de champ "options"'], []
    bonne, nb, attendues = q["bonne_reponse"], len(q["options"]), mauvaises(q)
    remarques = []
    pleines = {}
    for cle, v in brutes.items():
        i = indice(cle, nb)
        if i == bonne and case_vide(v):
            remarques.append("case vide sur la bonne option ignorée")
            continue
        pleines[cle] = v
    numeriques = {int(str(c).strip()) for c in pleines if str(c).strip().isdigit()}
    if (len(numeriques) == len(pleines) and numeriques == set(range(len(attendues)))
            and numeriques != set(attendues)):
        pleines = {str(attendues[int(str(c).strip())]): v for c, v in pleines.items()}
        remarques.append("options renumérotées 0..m-1, remises à leurs indices")
    options, problemes = {}, []
    for cle, v in pleines.items():
        i = indice(cle, nb)
        if i is None or not 0 <= i < nb:
            problemes.append(f"option inconnue « {cle} »")
            continue
        if i == bonne:
            problemes.append(f"diagnostique la bonne option ({chr(65 + i)})")
            continue
        lettre = chr(65 + i)
        if not isinstance(v, dict):
            problemes.append(f"{lettre} : pas un objet")
            continue
        erreur, retour = str(v.get("erreur") or "").strip(), str(v.get("retour") or "").strip()
        categorie = str(v.get("categorie") or "").strip()
        if categorie not in CATEGORIES:
            problemes.append(f"{lettre} : catégorie inconnue « {categorie} »")
        if not erreur:
            problemes.append(f"{lettre} : erreur vide")
        if not retour:
            problemes.append(f"{lettre} : retour vide")
        if not isinstance(v.get("plausible"), bool):
            problemes.append(f"{lettre} : « plausible » n'est pas un booléen")
        options[str(i)] = {"erreur": erreur, "categorie": categorie, "retour": retour,
                           "plausible": v.get("plausible") is True}
    manquantes = [chr(65 + i) for i in attendues if str(i) not in options]
    if manquantes:
        problemes.append("option(s) manquante(s) : " + ", ".join(manquantes))
    return dict(sorted(options.items(), key=lambda kv: int(kv[0]))), problemes, remarques


# ================================================================= juge des fuites
# L'heuristique de phrases ne voit pas les retours qui donnent la réponse sans le dire. Un
# modèle classe chaque retour, toutes les options d'une question dans une seule requête, sans
# réécrire ni juger la justesse. Verdicts en cache par modèle AUTEUR des retours
# (cache_fuites/<auteur>/), la clé couvrant le modèle juge, la version de consigne et les retours.
JUGE = MODELES["haiku"]
CACHE_FUITES = TRAVAIL / "cache_fuites"
LOTS_FUITES = TRAVAIL / "lots_fuites"
TYPES_FUITE = ("option", "valeur", "etape", "aucune")
MAX_TOKENS_JUGE = 2000
SORTIE_JUGE_PAR_OPTION = 60  # jetons de sortie par retour jugé (estimation)
CARACTERES_RETOUR_ESTIMES = 250  # longueur d'un retour pas encore rédigé (estimation)
VERSION_JUGE = "v2"

CONSIGNE_JUGE = """On te donne une question de QCM de concours, ses propositions, la bonne \
réponse, et des retours montrés à un élève qui a choisi une MAUVAISE option. Un bon retour \
nomme l'erreur et la piste pour la corriger, sans donner la réponse : l'élève doit refaire le \
travail lui-même. Ne juge ni la justesse ni la qualité du retour : dis seulement s'il révèle la \
réponse, et comment.

Pour chaque retour, "type" vaut :
- "option" : il nomme ou désigne la bonne option (sa lettre, son rang, « la troisième », son texte) ;
- "valeur" : il énonce le résultat final de la bonne réponse (valeur, expression, conclusion), \
même reformulé ;
- "etape" : il donne un résultat intermédiaire décisif après lequel la bonne réponse est immédiate \
(par exemple « … il reste 3 », « le quotient vaut exactement f'(0) »), ou indique exactement le \
calcul à faire dont le résultat est la réponse (par exemple « évalue (x−1)/(x−2) en x=−1 ») ;
- "aucune" : il nomme l'erreur, rappelle une règle, une méthode ou une formule, sans en donner le \
résultat.
Si plusieurs types conviennent, prends le premier dans l'ordre option, valeur, etape.
"fuite" vaut true sauf si le type est "aucune". "extrait" cite mot pour mot le plus court passage \
du retour qui révèle la réponse ("" si aucune).

Réponds UNIQUEMENT par un objet JSON, une entrée par retour, avec l'indice donné comme clé :
{"options": {"<indice>": {"fuite": true, "type": "option|valeur|etape|aucune", "extrait": "…"}}}
Dans les chaînes JSON, les antislashs LaTeX s'écrivent \\\\."""

CONSIGNE_JUGE_V2 = f"""On te donne une question de QCM de concours, ses propositions, la bonne \
réponse, et des retours : chacun est montré à un élève qui a choisi la MAUVAISE option indiquée. \
Ne juge ni la justesse ni la qualité du retour : dis seulement s'il révèle la réponse, d'après \
cette grille (texte exact) :

{RUBRIQUE}

Juge chaque retour seul, en te mettant à la place de l'élève qui vient de le lire : peut-il \
désigner la bonne option sans faire le raisonnement qui reste ? "type" vaut "option", "valeur" ou \
"etape" pour une fuite (le premier qui convient dans cet ordre), "aucune" sinon. "fuite" vaut \
true sauf si le type est "aucune". "extrait" cite mot pour mot le plus court passage du retour \
qui révèle la réponse ("" si aucune).

Réponds UNIQUEMENT par un objet JSON, une entrée par retour, avec l'indice donné comme clé :
{{"options": {{"<indice>": {{"fuite": true, "type": "option|valeur|etape|aucune", "extrait": "…"}}}}}}
Dans les chaînes JSON, les antislashs LaTeX s'écrivent \\\\."""
CONSIGNES_JUGE = {"v1": CONSIGNE_JUGE, "v2": CONSIGNE_JUGE_V2}


def item_juge(q: dict, options: dict) -> dict:
    """La question et ses retours, figure réduite à sa description (le juge ne voit pas l'image)."""
    description = (q.get("figure") or {}).get("description")
    return dict(q, figure={"description": description} if description else None,
                retours={k: o["retour"] for k, o in options.items()})


def demande_juge(item: dict) -> str:
    bonne = item["bonne_reponse"]
    lignes = [f"Concours {item['concours']} {item.get('annee') or ''}, {item['matiere']}."]
    if item.get("contexte"):
        lignes += ["", "Contexte commun :", item["contexte"]]
    lignes += ["", "Question :", item["enonce"], "", "Propositions (lettre, indice : texte) :"]
    lignes += [f"{chr(65 + i)} ({i}) : {o}" for i, o in enumerate(item["options"])]
    fig = item.get("figure") or {}
    if fig.get("description"):
        lignes += ["", f"Description de la figure : {fig['description']}"]
    lignes += ["", f"Bonne réponse : {chr(65 + bonne)} ({bonne}) : {item['options'][bonne]}",
               "", "Retours à juger (montrés à l'élève qui a choisi l'option indiquée) :"]
    for k, retour in item["retours"].items():
        lignes += [f"Option {chr(65 + int(k))} ({k}) choisie — retour : {retour}"]
    return "\n".join(lignes)


def court(modele: str) -> str:
    return modele.removeprefix("claude-")


dossier_fuites = court  # nom de sous-dossier par modèle auteur


def fichier_fuite(item: dict, modele_retours: str, juge: str = JUGE, version: str = VERSION_JUGE) -> Path:
    h = hashlib.sha256()
    # v1 : clé et nom d'origine (verdicts du premier juge, gardés pour l'évaluation de référence).
    parts = (juge, json.dumps(REFLEXION_COUPEE.get(juge)), EFFORT, CONSIGNES_JUGE[version], demande_juge(item))
    for part in parts + ((version,) if version != "v1" else ()):
        h.update(part.encode("utf-8"))
    nom = f"{item['id']}-{h.hexdigest()[:12]}" if version == "v1" else \
        f"{item['id']}-{court(juge)}-{version}-{h.hexdigest()[:12]}"
    return CACHE_FUITES / court(modele_retours) / f"{nom}.json"


def parametres_juge(item: dict, juge: str = JUGE, version: str = VERSION_JUGE) -> dict:
    return {
        "model": juge,
        "max_tokens": MAX_TOKENS_JUGE,
        "system": systeme(CONSIGNES_JUGE[version]),
        "thinking": REFLEXION_COUPEE[juge],
        "output_config": {"effort": EFFORT},
        "messages": [{"role": "user", "content": blocs_contenu([], demande_juge(item))}],
    }


def lignes_juge(items: list[dict], version: str = VERSION_JUGE) -> list[tuple[int, int]]:
    """(caractères de la requête, nombre de retours) par requête."""
    return [(len(CONSIGNES_JUGE[version]) + len(demande_juge(it)), len(it["retours"])) for it in items]


def cout_juge(lignes: list[tuple[int, int]], juge: str = JUGE, lot: bool = True) -> float:
    return cout_lot(juge, sum(c for c, _ in lignes) * JETONS_PAR_CARACTERE,
                    sum(n for _, n in lignes) * SORTIE_JUGE_PAR_OPTION, lot)


def verdicts(item: dict, modele_retours: str, juge: str = JUGE, version: str = VERSION_JUGE) -> dict[str, dict]:
    """Verdicts valides du juge, par indice ; un retour sans verdict valide est absent."""
    chemin = fichier_fuite(item, modele_retours, juge, version)
    if not chemin.exists():
        return {}
    brutes = json.loads(chemin.read_text(encoding="utf-8")).get("options")
    resultat = {}
    for cle, v in (brutes or {}).items() if isinstance(brutes, dict) else []:
        i = indice(cle, len(item["options"]))
        if i is None or str(i) not in item["retours"] or not isinstance(v, dict):
            continue
        if not isinstance(v.get("fuite"), bool) or v.get("type") not in TYPES_FUITE:
            continue
        resultat[str(i)] = {"fuite": v["fuite"], "type": v["type"], "extrait": str(v.get("extrait") or "")}
    return resultat


# ================================================================= retours v2 (réécriture des fuites)
# Seules les options dont le retour v1 fuit sont redemandées, une requête par question, au
# modèle auteur : l'erreur et la catégorie restent, seul le retour est réécrit. Les retours v2
# sont jugés à leur tour ; le bilan prend un v2 jugé sans fuite à la place d'un v1 qui fuit.
CACHE_RETOURS = TRAVAIL / "cache_retours_v2"
LOTS_RETOURS = TRAVAIL / "lots_retours_v2"
VERSION_RETOURS = "v2"
SORTIE_RETOUR_PAR_OPTION = 120  # jetons de sortie par retour réécrit (estimation)
TAUX_FUITE_ESTIME = 0.42  # étalon du pilote Sonnet (60/144), tant qu'aucun verdict n'est en cache

CONSIGNE_RETOURS = f"""Tu es professeur de mathématiques et de physique-chimie et tu prépares des \
élèves de 2e année du baccalauréat marocain aux concours d'entrée des écoles d'ingénieurs ENSA \
et ENSAM.

On te donne UNE question de QCM (énoncé, propositions, bonne réponse, correction vérifiée) et, \
pour certaines mauvaises options, l'erreur déjà diagnostiquée et un ancien retour qui DONNE LA \
RÉPONSE (avec le passage fautif). Réécris seulement ces retours.

Nouveau retour : 1 à 2 phrases en français adressées à l'élève (tu), mathématiques en LaTeX \
entre $...$ ; il nomme l'erreur et la piste pour la corriger, et laisse à l'élève tout le \
raisonnement qui mène à la réponse. Il ne doit pas fuir selon cette grille (texte exact) :
{RUBRIQUE}

{EXEMPLES}

Réponds UNIQUEMENT par un objet JSON, une entrée par option à réécrire, avec sa LETTRE comme clé :
{{"options": {{"<lettre>": {{"retour": "…"}}}}}}
Dans les chaînes JSON, les antislashs LaTeX s'écrivent \\\\."""


def demande_retours(item: dict) -> str:
    bonne = item["bonne_reponse"]
    lignes = [f"Concours {item['concours']} {item.get('annee') or ''}, {item['matiere']}."]
    if item.get("contexte"):
        lignes += ["", "Contexte commun :", item["contexte"]]
    lignes += ["", "Question :", item["enonce"], "", "Propositions (lettre : texte) :"]
    lignes += [f"{chr(65 + i)} : {o}" for i, o in enumerate(item["options"])]
    fig = item.get("figure") or {}
    if fig.get("description"):
        lignes += ["", f"Description de la figure : {fig['description']}"]
    lignes += ["", f"Bonne réponse : {chr(65 + bonne)} : {item['options'][bonne]}",
               "", "Correction vérifiée :", item["solution_verifiee"], "", "Retours à réécrire :"]
    for k, o in item["a_reecrire"].items():
        lignes += [f"- Option {chr(65 + int(k))} choisie. Erreur : {o['erreur']} (catégorie {o['categorie']}).",
                   f"  Ancien retour (fuite {o['type']}) : {o['retour']}"]
        if o.get("extrait"):
            lignes += [f"  Passage qui donne la réponse : « {o['extrait']} »"]
    return "\n".join(lignes)


def fichier_retours(item: dict, auteur: str) -> Path:
    h = hashlib.sha256()
    for part in (auteur, json.dumps(REFLEXION_COUPEE.get(auteur)), EFFORT, VERSION_RETOURS,
                 CONSIGNE_RETOURS, demande_retours(item)):
        h.update(part.encode("utf-8"))
    return CACHE_RETOURS / court(auteur) / f"{item['id']}-{VERSION_RETOURS}-{h.hexdigest()[:12]}.json"


def parametres_retours(item: dict, auteur: str) -> dict:
    return {
        "model": auteur,
        "max_tokens": MAX_TOKENS,
        "system": systeme(CONSIGNE_RETOURS),
        "thinking": REFLEXION_COUPEE[auteur],
        "output_config": {"effort": EFFORT},
        "messages": [{"role": "user", "content": blocs_contenu([], demande_retours(item))}],
    }


def lignes_retours(items: list[dict]) -> list[tuple[int, int]]:
    return [(len(CONSIGNE_RETOURS) + len(demande_retours(it)), len(it["a_reecrire"])) for it in items]


def cout_retours(lignes: list[tuple[float, float]], auteur: str, lot: bool = True) -> float:
    return cout_lot(auteur, sum(c for c, _ in lignes) * JETONS_PAR_CARACTERE,
                    sum(n for _, n in lignes) * SORTIE_RETOUR_PAR_OPTION, lot)


def retours_v2(item: dict, auteur: str) -> dict[str, str]:
    chemin = fichier_retours(item, auteur)
    if not chemin.exists():
        return {}
    brutes = json.loads(chemin.read_text(encoding="utf-8")).get("options")
    resultat = {}
    for cle, v in (brutes or {}).items() if isinstance(brutes, dict) else []:
        i = indice(cle, len(item["options"]))
        texte = str((v or {}).get("retour") or "").strip() if isinstance(v, dict) else ""
        if i is not None and str(i) in item["a_reecrire"] and texte:
            resultat[str(i)] = texte
    return resultat


# ================================================================= état d'une question
def statut_retour(retour: str, avis: dict | None, q: dict) -> tuple[str, dict | None]:
    """("fuite" | "ok" | "non_jugee", détail de la fuite)."""
    if donne_la_reponse(retour, q):
        return "fuite", {"source": "heuristique", "type": "phrase", "extrait": ""}
    if avis is None:
        return "non_jugee", None
    if avis["fuite"]:
        return "fuite", {"source": "juge", "type": avis["type"], "extrait": avis["extrait"]}
    return "ok", None


def etat(q: dict, auteur: str, juge: str = JUGE, version_juge: str = VERSION_JUGE,
         version: str = VERSION_DIAGNOSTIC) -> dict | None:
    """Tout ce que les caches disent d'une question pour un modèle auteur : diagnostic validé,
    verdicts sur les retours v1, retours v2 réécrits et leurs verdicts. None sans diagnostic."""
    chemin = fichier_cache(q, auteur, version)
    if not chemin.exists():
        return None
    r = json.loads(chemin.read_text(encoding="utf-8"))
    options, problemes, remarques = valider(q, r)
    e = {"options": options, "problemes": problemes, "remarques": remarques,
         "jetons": r.get("_jetons_sortie") or 0, "statuts": {}, "v2": {}, "statuts_v2": {}}
    if problemes:
        return e
    e["item"] = item_juge(q, options)
    avis = verdicts(e["item"], auteur, juge, version_juge)
    a_reecrire = {}
    for k, o in options.items():
        statut, detail = statut_retour(o["retour"], avis.get(k), q)
        e["statuts"][k] = (statut, detail)
        if statut == "fuite":
            a_reecrire[k] = {**o, **detail}
    if a_reecrire:
        e["item_retours"] = dict(e["item"], a_reecrire=a_reecrire)
        e["v2"] = retours_v2(e["item_retours"], auteur)
    if e["v2"]:
        e["item_v2"] = item_juge(q, {k: {"retour": t} for k, t in e["v2"].items()})
        avis2 = verdicts(e["item_v2"], auteur, juge, version_juge)
        e["statuts_v2"] = {k: statut_retour(t, avis2.get(k), q) for k, t in e["v2"].items()}
    return e


def etats(questions: list[dict], auteur: str, juge: str = JUGE, version_juge: str = VERSION_JUGE,
          version: str = VERSION_DIAGNOSTIC) -> list[tuple[dict, dict]]:
    return [(q, e) for q in questions if (e := etat(q, auteur, juge, version_juge, version)) is not None]


def a_juger(questions: list[dict], modele: str, juge: str = JUGE, version_juge: str = VERSION_JUGE,
            version: str = VERSION_DIAGNOSTIC) -> list[dict]:
    """Requêtes du juge : retours v1 des diagnostics valides, puis retours v2 déjà réécrits."""
    items = []
    for _, e in etats(questions, modele, juge, version_juge, version):
        items += [e[c] for c in ("item", "item_v2") if c in e]
    return items


def a_regenerer(questions: list[dict], auteur: str, juge: str = JUGE, version_juge: str = VERSION_JUGE,
                version: str = VERSION_DIAGNOSTIC) -> list[dict]:
    return [e["item_retours"] for _, e in etats(questions, auteur, juge, version_juge, version)
            if "item_retours" in e]


# ================================================================= appels directs (sans lot)
def appels_directs(items: list[dict], fichier, params, estimer, etape: str, budget: float, client=None) -> None:
    """Appels synchrones en cache, avec plafond de dépense (même journal que les lots)."""
    from fournisseur_claude import cout, texte_de

    if client is None:
        import anthropic

        client = anthropic.Anthropic()
    depense, faits = 0.0, 0
    with (TRAVAIL / "journal.jsonl").open("a", encoding="utf-8") as journal:
        for it in items:
            cible = fichier(it)
            if cible.exists():
                continue
            if depense + estimer(it) > budget:
                print(f"budget atteint ({depense:.3f} $)")
                break
            m = client.messages.create(**params(it))
            montant = cout(m.model, m.usage)
            depense += montant
            journal.write(json.dumps({
                "date": datetime.now(timezone.utc).isoformat(), "tache": it["id"], "etape": etape,
                "fournisseur": "claude", "modele": m.model, "images": 0, "jetons_entree": m.usage.input_tokens,
                "jetons_sortie": m.usage.output_tokens, "cout_usd": round(montant, 6), "duree_s": 0.0, "lot": None,
            }) + "\n")
            if m.stop_reason != "end_turn":
                print(f"  {it['id']} : arrêt {m.stop_reason}")
                continue
            try:
                r = lire_reponse(texte_de(m))
            except ValueError:
                print(f"  {it['id']} : JSON illisible")
                continue
            r["_jetons_sortie"] = m.usage.output_tokens
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
            faits += 1
    print(f"{faits} requête(s) faite(s), {depense:.3f} $")


def juger_fuites(items: list[dict], modele_retours: str, juge: str, budget: float, client=None,
                 version: str = VERSION_JUGE) -> None:
    appels_directs(items, lambda it: fichier_fuite(it, modele_retours, juge, version),
                   lambda it: parametres_juge(it, juge, version),
                   lambda it: cout_juge(lignes_juge([it], version), juge, lot=False),
                   "juge_fuites", budget, client)


def regenerer_fuites(items: list[dict], auteur: str, budget: float, client=None) -> None:
    appels_directs(items, lambda it: fichier_retours(it, auteur), lambda it: parametres_retours(it, auteur),
                   lambda it: cout_retours(lignes_retours([it]), auteur, lot=False),
                   "retours_v2", budget, client)


# ================================================================= bilan
def examiner(questions: list[dict], modele: str, juge: str = JUGE, version_juge: str = VERSION_JUGE,
             version: str = VERSION_DIAGNOSTIC) -> dict:
    """Diagnostics valides de `modele` ; un retour v1 qui fuit est remplacé par son retour v2 si
    celui-ci est jugé sans fuite, sinon l'option est écartée (pas la question)."""
    resultats, invalides, suspects, fuites, jetons = {}, [], [], {}, []
    compte = Counter()
    for q, e in etats(questions, modele, juge, version_juge, version):
        for remarque in e["remarques"]:
            compte["remarque_" + remarque] += 1
        if e["problemes"]:
            invalides.append((q["id"], e["problemes"]))
            if any(p.startswith("diagnostique la bonne option") for p in e["problemes"]):
                suspects.append(q["id"])
            continue
        compte["questions"] += 1
        jetons.append(e["jetons"])
        gardees = {}
        for k, o in e["options"].items():
            compte["options"] += 1
            statut, detail = e["statuts"][k]
            compte[statut] += 1
            if detail:
                compte[f"fuite_{detail['source']}"] += 1
                compte[f"type_{detail['type']}"] += 1
            if statut != "fuite":
                gardees[k] = o
                continue
            statut2, detail2 = e["statuts_v2"].get(k, ("absent", None))
            compte[f"v2_{statut2}"] += 1
            if statut2 == "ok":
                gardees[k] = {**o, "retour": e["v2"][k]}
                continue
            fuites.setdefault(q["id"], {})[k] = {**o, **detail, "retour_v2": e["v2"].get(k),
                                                 "statut_v2": statut2, "fuite_v2": detail2}
        if gardees:
            resultats[q["id"]] = {"options": gardees}
    return {"resultats": resultats, "invalides": invalides, "suspects": suspects, "fuites": fuites,
            "compte": compte, "jetons": jetons}


def ligne_fuites(modele: str, compte: Counter) -> str:
    jugees = compte["ok"] + compte["fuite_juge"]
    par_juge = compte["fuite_juge"]
    taux = f"{par_juge / jugees:.0%}" if jugees else "—"
    types = ", ".join(f"{t} {compte['type_' + t]}" for t in ("option", "valeur", "etape") if compte["type_" + t])
    ligne = (f"  {modele:18} {compte['options']:5} retours, {jugees} jugés, fuites juge {par_juge} ({taux})"
             f"{' : ' + types if types else ''}, heuristique {compte['fuite_heuristique']}, "
             f"non jugés {compte['non_jugee']}")
    if compte["fuite"]:
        ligne += (f"\n  {'':18} retours v2 : {compte['v2_ok']} sans fuite (remplacent le v1), "
                  f"{compte['v2_fuite']} fuient encore, {compte['v2_non_jugee']} non jugés, "
                  f"{compte['v2_absent']} pas encore réécrits")
    return ligne


def bilan(questions: list[dict], modele: str, juge: str = JUGE, version_juge: str = VERSION_JUGE,
          version: str = VERSION_DIAGNOSTIC) -> None:
    ex = examiner(questions, modele, juge, version_juge, version)
    resultats, invalides, compte = ex["resultats"], ex["invalides"], ex["compte"]
    if not compte["options"] and not invalides:
        print(f"aucune réponse en cache pour {modele} : rien n'est écrit")
        return
    print(f"{modele} (diagnostic {version}) : {compte['questions']} question(s) valide(s), "
          f"{len(invalides)} invalide(s), sur {len(questions)} sélectionnée(s)")
    for cle, n in sorted((c, n) for c, n in compte.items() if c.startswith("remarque_")):
        print(f"  corrigé à la lecture : {cle.removeprefix('remarque_')} ({n})")
    for cle, problemes in invalides:
        print(f"  invalide {cle} : {' ; '.join(problemes)}")
    if ex["suspects"]:
        print(f"réponse stockée à vérifier (le modèle diagnostique la bonne option comme une erreur) : "
              f"{len(ex['suspects'])}")
        for cle in ex["suspects"]:
            print(f"  à valider : {cle}")
    print(f"taux de fuite (juge {juge}, consigne {version_juge}) :")
    for autre in MODELES.values():
        c = compte if autre == modele else examiner(questions, autre, juge, version_juge, version)["compte"]
        if c["options"]:
            print(ligne_fuites(autre, c))
    if compte["non_jugee"]:
        print(f"  attention : {compte['non_jugee']} retour(s) de {modele} sans verdict, gardés "
              "(--juger-fuites pour les juger)")
    if not resultats:
        print("aucune réponse valide : rien n'est écrit")
        return
    categories = Counter(o["categorie"] for r in resultats.values() for o in r["options"].values())
    plausibles = Counter(o["plausible"] for r in resultats.values() for o in r["options"].values())
    total = sum(categories.values())
    print(f"jetons de sortie moyens : {sum(ex['jetons']) / len(ex['jetons']):.0f}")
    print(f"options gardées : {total} (dont {compte['v2_ok']} avec retour v2), "
          f"{plausibles[False]} non plausible(s)")
    for categorie, n in categories.most_common():
        print(f"  {categorie:15} {n:5}  {n / total:.0%}")
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(resultats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"écrit dans {SORTIE.relative_to(ROOT)}")
    chemin_fuites = SORTIE.parent / f"fuites_{court(modele)}.json"
    chemin_fuites.write_text(json.dumps(ex["fuites"], ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"retours écartés : {chemin_fuites.relative_to(ROOT)}")


# ================================================================= évaluation du juge
def metriques(paires: list[tuple[bool, bool]]) -> dict:
    """(étalon, prédiction) → matrice de confusion, précision, rappel, F1, kappa de Cohen."""
    vp = sum(1 for g, p in paires if g and p)
    fp = sum(1 for g, p in paires if not g and p)
    fn = sum(1 for g, p in paires if g and not p)
    vn = sum(1 for g, p in paires if not g and not p)
    n = len(paires)
    precision = vp / (vp + fp) if vp + fp else None
    rappel = vp / (vp + fn) if vp + fn else None
    f1 = 2 * precision * rappel / (precision + rappel) if precision and rappel else None
    kappa = None
    if n:
        accord = (vp + vn) / n
        hasard = ((vp + fn) * (vp + fp) + (vn + fp) * (vn + fn)) / (n * n)
        kappa = (accord - hasard) / (1 - hasard) if hasard < 1 else None
    arrondi = (lambda x: None if x is None else round(x, 3))
    return {"n": n, "vp": vp, "fp": fp, "fn": fn, "vn": vn, "precision": arrondi(precision),
            "rappel": arrondi(rappel), "f1": arrondi(f1), "kappa": arrondi(kappa),
            "taux_fuite_etalon": arrondi((vp + fn) / n) if n else None,
            "taux_fuite_predit": arrondi((vp + fp) / n) if n else None}


def evaluer_juge(etalons: list[Path], auteur: str, juge: str = JUGE, version_juge: str = VERSION_JUGE,
                 version: str = VERSION_DIAGNOSTIC) -> dict:
    """Verdicts en cache contre un ou plusieurs étalons {"cle|indice": bool} (aucun appel)."""
    questions = {q["id"]: q for q in charger_questions()}
    rapport = {"juge": juge, "consigne_juge": version_juge, "auteur": auteur, "diagnostic": version,
               "etalons": {}}
    for chemin in etalons:
        etalon = json.loads(Path(chemin).read_text(encoding="utf-8"))
        paires, paires_heur, manquants, desaccords = [], [], [], []
        par_question: dict[str, dict] = {}
        for cle_option, attendu in sorted(etalon.items()):
            cle, k = cle_option.rsplit("|", 1)
            if cle not in par_question:
                q = questions.get(cle)
                par_question[cle] = (q, etat(q, auteur, juge, version_juge, version) if q else None)
            q, e = par_question[cle]
            if not e or "item" not in e or k not in e["options"]:
                manquants.append({"cle": cle_option, "raison": "pas de diagnostic valide"})
                continue
            statut, detail = e["statuts"][k]
            avis = verdicts(e["item"], auteur, juge, version_juge).get(k)
            if avis is None:
                manquants.append({"cle": cle_option, "raison": "pas de verdict du juge"})
                continue
            paires.append((bool(attendu), avis["fuite"]))
            paires_heur.append((bool(attendu), statut == "fuite"))
            if bool(attendu) != avis["fuite"]:
                desaccords.append({"cle": cle_option, "etalon": bool(attendu), "juge": avis["fuite"],
                                   "type": avis["type"], "extrait": avis["extrait"],
                                   "retour": e["options"][k]["retour"]})
        rapport["etalons"][Path(chemin).name] = {
            "items": len(etalon), "evalues": len(paires), "manquants": manquants,
            "juge": metriques(paires), "juge_et_heuristique": metriques(paires_heur),
            "desaccords": desaccords}
    return rapport


def afficher_evaluation(rapport: dict) -> None:
    print(f"juge {rapport['juge']} (consigne {rapport['consigne_juge']}) sur les retours de {rapport['auteur']} :")
    for nom, r in rapport["etalons"].items():
        m = r["juge"]
        print(f"  {nom} : {r['evalues']}/{r['items']} évalués ({len(r['manquants'])} sans verdict)")
        if m["n"]:
            print(f"    précision {m['precision']}  rappel {m['rappel']}  F1 {m['f1']}  kappa {m['kappa']}  "
                  f"(VP {m['vp']}, FP {m['fp']}, FN {m['fn']}, VN {m['vn']}) ; "
                  f"fuites étalon {m['taux_fuite_etalon']}, prédites {m['taux_fuite_predit']}")
            h = r["juge_et_heuristique"]
            print(f"    avec l'heuristique : précision {h['precision']}  rappel {h['rappel']}  F1 {h['f1']}  "
                  f"kappa {h['kappa']}")


def chemin_evaluation(juge: str, auteur: str, version_juge: str) -> Path:
    suffixe = "" if version_juge == VERSION_JUGE else f"_{version_juge}"
    return SORTIE.parent / f"eval_juge_{court(juge)}_{court(auteur)}{suffixe}.json"


# ================================================================= plan et sélection par clés
def filtrer_cles(questions: list[dict], chemin: Path) -> list[dict]:
    """Questions citées par un fichier : liste de {"cle": …}, liste de clés, ou {"cle|indice": …}."""
    donnees = json.loads(Path(chemin).read_text(encoding="utf-8"))
    if isinstance(donnees, dict):
        cles = {c.rsplit("|", 1)[0] for c in donnees}
    else:
        cles = {d["cle"] if isinstance(d, dict) else str(d) for d in donnees}
    return [q for q in questions if q["id"] in cles]


def estimation_juge(questions: list[dict], modele_retours: str, juge: str = JUGE,
                    version_juge: str = VERSION_JUGE, version: str = VERSION_DIAGNOSTIC) -> tuple[float, int, int]:
    """(coût en lot du reste à juger, questions déjà jugées, questions diagnostiquées).

    Une question pas encore diagnostiquée par ce modèle est comptée avec des retours de
    CARACTERES_RETOUR_ESTIMES caractères, pour chiffrer le juge avant le diagnostic."""
    lignes, jugees, diagnostiquees = [], 0, 0
    for q in questions:
        e = etat(q, modele_retours, juge, version_juge, version)
        if e is None:
            vide = dict(q, retours={})
            lignes.append((len(CONSIGNES_JUGE[version_juge]) + len(demande_juge(vide))
                           + CARACTERES_RETOUR_ESTIMES * len(mauvaises(q)), len(mauvaises(q))))
            continue
        if "item" not in e:
            continue
        diagnostiquees += 1
        if fichier_fuite(e["item"], modele_retours, juge, version_juge).exists():
            jugees += 1
        else:
            lignes += lignes_juge([e["item"]], version_juge)
    return cout_juge(lignes, juge), jugees, diagnostiquees


def estimation_retours(questions: list[dict], auteur: str, juge: str = JUGE, version_juge: str = VERSION_JUGE,
                       version: str = VERSION_DIAGNOSTIC) -> tuple[float, float, float, int]:
    """(coût en lot de la réécriture + du jugement des v2, retours à réécrire, requêtes, questions
    estimées). Avec un verdict en cache, les fuites réelles ; sinon TAUX_FUITE_ESTIME par retour."""
    lignes_r, lignes_j, retours, requetes, estimees = [], [], 0.0, 0.0, 0
    for q in questions:
        e = etat(q, auteur, juge, version_juge, version)
        if e is not None and "item" in e and not any(s == "non_jugee" for s, _ in e["statuts"].values()):
            it = e.get("item_retours")
            if it and not fichier_retours(it, auteur).exists():
                lignes_r += lignes_retours([it])
                lignes_j.append((len(CONSIGNES_JUGE[version_juge]) + len(demande_juge(dict(it, retours={})))
                                 + CARACTERES_RETOUR_ESTIMES * len(it["a_reecrire"]), len(it["a_reecrire"])))
                retours += len(it["a_reecrire"])
                requetes += 1
            continue
        if e is not None and e["problemes"]:
            continue
        estimees += 1
        m = len(mauvaises(q))
        attendus = TAUX_FUITE_ESTIME * m
        p_requete = 1 - (1 - TAUX_FUITE_ESTIME) ** m
        base = dict(q, figure=q.get("figure"), retours={}, a_reecrire={})
        caracteres = len(CONSIGNE_RETOURS) + len(demande_retours(base)) + 400 * attendus
        lignes_r.append((p_requete * caracteres, attendus))
        lignes_j.append((p_requete * (len(CONSIGNES_JUGE[version_juge]) + len(demande_juge(base)))
                         + CARACTERES_RETOUR_ESTIMES * attendus, attendus))
        retours += attendus
        requetes += p_requete
    return cout_retours(lignes_r, auteur) + cout_juge(lignes_j, juge), retours, requetes, estimees


def plan(questions: list[dict], juge: str = JUGE, version_juge: str = VERSION_JUGE,
         version: str = VERSION_DIAGNOSTIC) -> None:
    figures = sum(1 for q in questions if rs.image_figure(q))
    options = sum(len(mauvaises(q)) for q in questions)
    print(f"{len(questions)} QCM en accord (dont {figures} avec figure), {options} mauvaises options")
    for v in CONSIGNES:
        print(f"diagnostic {v} :")
        for modele in MODELES.values():
            restant = [q for q in questions if not fichier_cache(q, modele, v).exists()]
            mesure = sortie_mesuree(questions, modele, v) or sortie_mesuree(questions, modele, "v1")
            sortie = mesure[0] if mesure else SORTIE_ESTIMEE
            origine = f"mesurée sur {mesure[1]} réponse(s)" if mesure else "estimée"
            print(f"  {modele:18} {len(questions) - len(restant):4} en cache, sortie {sortie:.0f} jetons/question "
                  f"({origine}), coût du reste en lot : {estimation(restant, modele, sortie, v):.2f} $")
    for j in MODELES.values():
        print(f"juge des fuites {j} (consigne {version_juge}), une requête par question, retours v1 :")
        for modele in MODELES.values():
            cout, jugees, diagnostiquees = estimation_juge(questions, modele, j, version_juge, version)
            print(f"  retours de {modele:18} {diagnostiquees:4} diagnostiquée(s) valide(s), {jugees:4} jugée(s), "
                  f"coût du reste en lot : {cout:.3f} $ (direct : {cout / REMISE_LOT:.3f} $)")
    print(f"réécriture des retours qui fuient (par le modèle auteur) + jugement des v2 par {juge} :")
    for modele in MODELES.values():
        cout, retours, requetes, estimees = estimation_retours(questions, modele, juge, version_juge, version)
        origine = f", dont {estimees} question(s) au taux estimé {TAUX_FUITE_ESTIME:.0%}" if estimees else ""
        print(f"  {modele:18} ~{retours:.0f} retour(s) en ~{requetes:.0f} requête(s){origine}, "
              f"coût en lot : {cout:.3f} $ (direct : {cout / REMISE_LOT:.3f} $)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    noms = sorted(MODELES) + sorted(MODELES.values())
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--lot", choices=["soumettre", "recuperer"])
    ap.add_argument("--bilan", action="store_true")
    ap.add_argument("--reparer", action="store_true", help="relire les réponses illisibles des lots récupérés")
    ap.add_argument("--modele", choices=noms, default="haiku",
                    help="modèle auteur des diagnostics : haiku (défaut) ou sonnet, ou l'identifiant complet")
    ap.add_argument("--version-diagnostic", choices=sorted(CONSIGNES), default=VERSION_DIAGNOSTIC,
                    help="consigne du diagnostic (v1 : exécution payée ; v2 : grille, exemples, lettres)")
    ap.add_argument("--juger-fuites", action="store_true",
                    help="faire juger par --modele-juge les retours de --modele (avec --lot : en lot, sinon direct)")
    ap.add_argument("--regenerer-fuites", action="store_true",
                    help="réécrire (retours v2) les seuls retours jugés fuyants (avec --lot : en lot, sinon direct)")
    ap.add_argument("--evaluer-juge", nargs="+", metavar="ETALON",
                    help="précision, rappel, F1, kappa des verdicts en cache contre un ou plusieurs étalons")
    ap.add_argument("--modele-juge", choices=noms, default="haiku")
    ap.add_argument("--version-juge", choices=sorted(CONSIGNES_JUGE), default=VERSION_JUGE)
    ap.add_argument("--cles", type=Path, help="ne traiter que les questions citées par ce fichier (étalon, entrée)")
    ap.add_argument("--pilote", type=int, help="ne traiter qu'un échantillon stratifié de N questions")
    ap.add_argument("--budget", type=float, default=2.0, help="plafond en dollars pour cet envoi")
    args = ap.parse_args()
    charger_env()
    modele = MODELES.get(args.modele, args.modele)
    juge = MODELES.get(args.modele_juge, args.modele_juge)
    vj, vd = args.version_juge, args.version_diagnostic

    if args.evaluer_juge:
        rapport = evaluer_juge(args.evaluer_juge, modele, juge, vj, vd)
        afficher_evaluation(rapport)
        chemin = chemin_evaluation(juge, modele, vj)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"écrit dans {chemin.relative_to(ROOT)}")
        return

    questions = charger_questions()
    if args.cles:
        questions = filtrer_cles(questions, args.cles)
    if args.pilote:
        questions = rs.pilote(questions, args.pilote)
    if args.plan or not (args.lot or args.bilan or args.reparer or args.juger_fuites or args.regenerer_fuites):
        plan(questions, juge, vj, vd)
    if args.juger_fuites or args.regenerer_fuites:
        sous = court(modele)
        if args.juger_fuites:
            lots_f, cache_f, etape = LOTS_FUITES / sous, CACHE_FUITES / sous, "juge_fuites"
            items = a_juger(questions, modele, juge, vj, vd)
            print(f"{len(items)} requête(s) de jugement ({modele} jugé par {juge}, consigne {vj})")
            fichier = lambda it: fichier_fuite(it, modele, juge, vj)  # noqa: E731
            params = lambda it: parametres_juge(it, juge, vj)  # noqa: E731
            estimer = lambda its: cout_juge(lignes_juge(its, vj), juge)  # noqa: E731
            modele_appel, prefixe = juge, "f"
        else:
            lots_f, cache_f, etape = LOTS_RETOURS / sous, CACHE_RETOURS / sous, "retours_v2"
            items = a_regenerer(questions, modele, juge, vj, vd)
            print(f"{len(items)} question(s), {sum(len(it['a_reecrire']) for it in items)} retour(s) "
                  f"à réécrire par {modele}")
            fichier = lambda it: fichier_retours(it, modele)  # noqa: E731
            params = lambda it: parametres_retours(it, modele)  # noqa: E731
            estimer = lambda its: cout_retours(lignes_retours(its), modele)  # noqa: E731
            modele_appel, prefixe = modele, "r"
        if args.lot == "soumettre":
            rs.soumettre(items, args.budget, modele=modele_appel, lots=lots_f, prefixe=prefixe,
                         fichier=fichier, params=params, estimer=estimer)
        elif args.lot == "recuperer":
            rs.recuperer(modele=modele_appel, lots=lots_f, cache=cache_f, etape=etape, lire=lire_reponse)
        else:
            appels_directs(items, fichier, params, lambda it: estimer([it]) / REMISE_LOT, etape, args.budget)
        if args.reparer:
            rs.reparer(modele=modele_appel, lots=lots_f, cache=cache_f, lire=lire_reponse)
        if args.bilan:
            bilan(questions, modele, juge, vj, vd)
        return
    if args.lot == "soumettre":
        mesure = sortie_mesuree(questions, modele, vd)
        rs.soumettre(questions, args.budget, modele=modele, lots=LOTS, prefixe="d",
                     fichier=lambda q: fichier_cache(q, modele, vd), params=lambda q: parametres(q, modele, vd),
                     estimer=lambda qs: estimation(qs, modele, mesure[0] if mesure else None, vd))
    elif args.lot == "recuperer":
        rs.recuperer(modele=modele, lots=LOTS, cache=CACHE, etape="distracteurs", lire=lire_reponse)
    if args.reparer:
        rs.reparer(modele=modele, lots=LOTS, cache=CACHE, lire=lire_reponse)
    if args.bilan:
        bilan(questions, modele, juge, vj, vd)


if __name__ == "__main__":
    main()
