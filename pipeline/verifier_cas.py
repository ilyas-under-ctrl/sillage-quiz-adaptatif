"""Vérification automatique des réponses par calcul formel (SymPy).

Signal indépendant pour les validateurs humains : la question reste « a_valider »,
ce script n'écrit jamais dans data/questions. Résultat dans
data/extraction/verification_cas.json (un enregistrement par question + bilan).

Niveau 1 (déterministe, sans modèle) :
- reponse_vs_numerique : pour une réponse courte, `reponse` (LaTeX) analysée par
  SymPy doit valoir `reponse_numerique` (à la tolérance près) ;
- options : pour un QCM, chaque option est évaluée ; options de même valeur,
  option mathématique non analysable, membre de gauche incohérent (« $L = …$ »
  parmi des « $S = …$ ») ;
- calcul_direct : l'énoncé contient une seule égalité « NOM = expression close »
  (intégrale, nombre complexe…) et demande sa valeur : l'expression est
  recalculée dans le bac à sable et comparée à la réponse stockée.

Niveau 2 (modèle, fournisseur au choix, mathématiques seulement) : le modèle écrit
un court programme SymPy qui recalcule la réponse à partir de l'énoncé (sans voir
la réponse stockée) ; le programme passe par pipeline/cas_bac_a_sable.py et sa
valeur est comparée à la réponse stockée. Appels en cache et journalisés comme
pour l'extraction (data/extraction/cache, data/extraction/journal.jsonl).

Statut par question : « verifie », « desaccord », « non_verifiable » ou
« en_attente » (le niveau 2 pourrait trancher mais n'a pas été exécuté).

Exemples, depuis la racine du dépôt :
    python pipeline/verifier_cas.py                         # niveau 1
    python pipeline/verifier_cas.py --simulation            # + plan du niveau 2, sans appel
    python pipeline/verifier_cas.py --fournisseur gemini    # + niveau 2 (GEMINI_API_KEY)
    python pipeline/verifier_cas.py --fournisseur anthropic --ids ensa-2025-maths-q15
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import mpmath
import sympy as sp
from sympy.core.function import AppliedUndef

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cas_bac_a_sable as bac  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "data" / "questions"
TRAVAIL = ROOT / "data" / "extraction"
SORTIE = TRAVAIL / "verification_cas.json"

_SER = bac.serialiseur_local()
serialiser = _SER["serialiser"]

TOL_EXACTE = 1e-8  # deux calculs exacts : seul le bruit numérique est toléré
TOL_ABS = 1e-10  # cible nulle (ex. g'(x) = 0)
NOMBRE = re.compile(r"-?\d+(\.\d*)?(e[+-]?\d+)?|-?oo")


class NonAnalysable(Exception):
    pass


# =============================================================== LaTeX -> SymPy
def segments_math(texte: str) -> tuple[list[str], list[str]]:
    """Découpe un texte en segments mathématiques ($…$, $$…$$) et morceaux de texte."""
    morceaux = re.split(r"\$\$(.+?)\$\$|\$(.+?)\$", texte, flags=re.S)
    maths, hors = [], []
    for i, m in enumerate(morceaux):
        if m is None:
            continue
        if i % 3 == 0:
            hors.append(m)
        else:
            maths.append(m)
    return maths, hors


def _retirer_commande(s: str, commande: str, garder=lambda contenu: None) -> str:
    """Retire \\commande{…} (accolades imbriquées) ; `garder` peut rendre un remplacement."""
    sortie, i = [], 0
    motif = "\\" + commande + "{"
    while True:
        j = s.find(motif, i)
        if j < 0:
            sortie.append(s[i:])
            return "".join(sortie)
        sortie.append(s[i:j])
        k, profondeur = j + len(motif), 1
        while k < len(s) and profondeur:
            profondeur += {"{": 1, "}": -1}.get(s[k], 0)
            k += 1
        contenu = s[j + len(motif):k - 1]
        remplacement = garder(contenu)
        sortie.append(" " if remplacement is None else remplacement)
        i = k


def normaliser(s: str) -> str:
    s = s.strip().strip("$").strip()
    s = s.replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")
    s = re.sub(r"\\(displaystyle|limits|big|Big|bigg|Bigg)(?![A-Za-z])", "", s)
    s = re.sub(r"\\(left|right)[.](?![A-Za-z])", "", s)
    s = re.sub(r"\\(left|right)(?![A-Za-z])", "", s)
    s = re.sub(r"\\[,;:! ]|~|\\q?quad(?![A-Za-z])", " ", s)
    s = s.replace("{,}", ".")
    s = re.sub(r"\^\s*\{?\\circ\}?|°", "", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*\\%", r"(\1/100)", s)
    s = re.sub(r"\\times(?![A-Za-z])", r"\\cdot ", s)
    for commande in ("mathrm", "text", "textrm", "operatorname", "mathbf"):
        s = _retirer_commande(s, commande, lambda c: c if c in ("e", "i") else None)
    s = re.sub(r"\\(mu|Omega)\s*$", "", s.strip())
    s = s.replace("+\\infty", "\\infty")
    # « n(n+1) » serait lu comme l'application d'une fonction n
    s = re.sub(r"(?<![\\A-Za-z])([A-Za-z])\s*\(", r"\1\\cdot(", s)
    return s.strip()


_NON_VALEUR = re.compile(
    r"\\(le|ge|leq|geq|neq|ne|in|notin|subset|subseteq|cup|cap|emptyset|varnothing|mathbb|Rightarrow|"
    r"Leftrightarrow|iff|equiv|mod|pmod|begin|forall|exists|lim|to|mapsto|circ)(?![A-Za-z])|[<>]|\\\{")


def _membres(s: str) -> list[str]:
    """Découpe sur les « = » de premier niveau."""
    parties, profondeur, debut = [], 0, 0
    for i, c in enumerate(s):
        if c in "({[":
            profondeur += 1
        elif c in ")}]":
            profondeur -= 1
        elif c == "=" and profondeur == 0:
            parties.append(s[debut:i])
            debut = i + 1
    parties.append(s[debut:])
    return [p.strip() for p in parties]


def _virgules(s: str) -> list[str]:
    parties, profondeur, debut = [], 0, 0
    for i, c in enumerate(s):
        if c in "({[":
            profondeur += 1
        elif c in ")}]":
            profondeur -= 1
        elif c == "," and profondeur == 0:
            parties.append(s[debut:i])
            debut = i + 1
    parties.append(s[debut:])
    return [p.strip() for p in parties]


def _constantes(expr: sp.Basic) -> sp.Basic:
    """i, e et pi lus comme symboles libres par l'analyseur LaTeX."""
    lies = set()
    for sous in sp.preorder_traversal(expr):
        if isinstance(sous, (sp.Sum, sp.Product, sp.Integral)):
            lies |= {v.name for v in sous.variables}
    table = {"i": sp.I, "e": sp.E, "pi": sp.pi}
    remplacements = {s: table[s.name] for s in expr.free_symbols if s.name in table and s.name not in lies}
    return expr.xreplace(remplacements) if remplacements else expr


def expression(latex: str) -> sp.Expr:
    """Expression LaTeX (déjà normalisée) -> expression SymPy ; lève NonAnalysable."""
    from sympy.parsing.latex import parse_latex
    from sympy.parsing.latex.errors import LaTeXParsingError

    if not latex or _NON_VALEUR.search(latex):
        raise NonAnalysable(latex)
    try:
        expr = parse_latex(latex)
    except (LaTeXParsingError, Exception) as exc:  # noqa: BLE001 - l'analyseur ANTLR lève des types variés
        raise NonAnalysable(f"{latex} ({type(exc).__name__})") from None
    if not isinstance(expr, sp.Expr) or expr.has(AppliedUndef):
        raise NonAnalysable(latex)
    expr = _constantes(expr)
    if any(len(s.name) > 1 and not re.fullmatch(r"[A-Za-z]_?\{?\w+\}?", s.name) for s in expr.free_symbols):
        raise NonAnalysable(latex)
    return expr


def valeur_math(segment: str) -> sp.Basic:
    """Valeur d'un segment mathématique : dernier membre d'une égalité ; ensemble, n-uplet ou scalaire."""
    s = normaliser(segment)
    parties = _virgules(s)
    if len(parties) > 1 and all(len(_membres(p)) > 1 for p in parties):
        # « a = 1, b = 1, c = 1, d = 0 » : n-uplet des valeurs, dans l'ordre
        return sp.Tuple(*[valeur_math(p) for p in parties])
    membres = _membres(s)
    droite = membres[-1]
    if not droite or (len(membres) > 1 and re.fullmatch(r"[\d.\s]+", membres[0])):
        # membre de gauche numérique (« 100 = 99 + 99/99 ») : une identité, pas une valeur
        raise NonAnalysable(segment)
    if re.fullmatch(r"\\(varnothing|emptyset)", droite):
        return sp.S.EmptySet
    m = re.fullmatch(r"\\\{(.*)\\\}", droite)
    if m:
        return sp.FiniteSet(*[_element(e) for e in _virgules(m.group(1))])
    return _element(droite)


def _element(s: str) -> sp.Basic:
    m = re.fullmatch(r"\((.*)\)", s)
    if m and len(_virgules(m.group(1))) > 1:
        return sp.Tuple(*[expression(e) for e in _virgules(m.group(1))])
    return expression(s)


def valeur_texte(texte: str) -> sp.Basic:
    """Valeur d'une réponse ou d'une option : segments mathématiques entourés d'au plus une unité."""
    maths, hors = segments_math(texte)
    if not maths:
        raise NonAnalysable(texte)
    if any(re.search(r"\d", h) for h in hors):
        raise NonAnalysable(texte)
    if len(maths) > 1 and any(re.search(r"[A-Za-zÀ-ÿ]", h) for h in hors):
        # plusieurs segments dans une phrase (« la limite n'existe pas : … et … ») : pas une valeur
        raise NonAnalysable(texte)
    valeurs = [valeur_math(m) for m in maths]
    return valeurs[0] if len(valeurs) == 1 else sp.Tuple(*valeurs)


def hors_math(texte: str) -> str:
    """Texte hors mathématiques, ponctuation ôtée (sert à reconnaître une unité commune)."""
    return re.sub(r"[\s;,.:]+", " ", " ".join(segments_math(texte)[1])).strip().lower()


def membre_gauche(option: str) -> str | None:
    maths, hors = segments_math(option)
    if not maths:
        return None
    membres = _membres(normaliser(maths[0]))
    if len(membres) > 1:
        return re.sub(r"\s+", "", membres[0])
    if len(hors) > 1 and hors[1].lstrip().startswith("="):
        return re.sub(r"\s+", "", normaliser(maths[0]))
    return None


# =============================================================== comparaison
def _nombre(paire) -> mpmath.mpc | str | None:
    if paire is None:
        return None
    re_, im_ = paire
    if not (NOMBRE.fullmatch(re_) and NOMBRE.fullmatch(im_)):
        return None
    if "oo" in re_:
        return re_
    return mpmath.mpc(mpmath.mpf(re_), mpmath.mpf(im_))


def _proches(a, b, rel: float, abs_: float) -> bool:
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(a - b) <= max(abs_, rel * max(abs(a), abs(b)))


def egales(a: dict, b: dict, rel: float = TOL_EXACTE, abs_: float = TOL_ABS) -> bool | None:
    """Compare deux valeurs sérialisées ; None si elles ne sont pas comparables."""
    if a.get("genre") != b.get("genre"):
        if {a.get("genre"), b.get("genre")} == {"tuple", "ensemble"}:
            a, b = {**a, "genre": "ensemble"}, {**b, "genre": "ensemble"}
        else:
            return None
    genre = a["genre"]
    if genre == "booleen":
        return a["valeur"] == b["valeur"]
    if genre == "tuple":
        if len(a["elements"]) != len(b["elements"]):
            return False
        resultats = [egales(x, y, rel, abs_) for x, y in zip(a["elements"], b["elements"])]
        return None if None in resultats else all(resultats)
    if genre == "ensemble":
        if len(a["elements"]) != len(b["elements"]):
            return False
        restants = list(b["elements"])
        for x in a["elements"]:
            trouve = next((y for y in restants if egales(x, y, rel, abs_)), None)
            if trouve is None:
                return False
            restants.remove(trouve)
        return True
    if genre != "scalaire" or a["symboles"] != b["symboles"]:
        return None
    paires = [(_nombre(x), _nombre(y)) for x, y in zip(a["valeurs"], b["valeurs"])]
    paires = [(x, y) for x, y in paires if x is not None and y is not None]
    if len(paires) < (2 if a["symboles"] else 1):
        return None
    return all(_proches(x, y, rel, abs_) for x, y in paires)


def _module(v: dict):
    if v.get("genre") != "scalaire" or v["symboles"]:
        return None
    n = _nombre(v["valeurs"][0])
    return None if n is None or isinstance(n, str) else abs(n)


def correspondances(valeur: dict, options: list[dict | None]) -> tuple[list[int], str]:
    """Options égales à `valeur` : exactes, sinon approchées pour des options décimales."""
    exactes = [k for k, o in enumerate(options) if o is not None and egales(valeur, o)]
    if exactes:
        return exactes, "exacte"
    # Options décimales (« 1.089 % ») : tolérance = quart de l'écart minimal entre options.
    c = _module(valeur)
    modules = [_module(o) if o is not None and o.get("decimale") else None for o in options]
    if c is None or not any(m is not None for m in modules):
        return [], "aucune"
    approchees = []
    for k, m in enumerate(modules):
        if m is None:
            continue
        ecarts = [abs(m - n) for j, n in enumerate(modules) if j != k and n is not None]
        tolerance = min(ecarts) / 4 if ecarts else 0.005 * max(m, 1e-12)
        if abs(_nombre(valeur["valeurs"][0]) - _nombre(options[k]["valeurs"][0])) <= tolerance:
            approchees.append(k)
    return approchees, "approchee" if approchees else "aucune"


# =============================================================== niveau 1
def serialiser_sure(expr: sp.Basic) -> dict:
    """Sérialise dans ce processus les expressions simples ; les autres passent par le bac à sable."""
    if expr.has(sp.Integral, sp.Sum, sp.Product, sp.Limit, sp.Derivative):
        resultat = bac.executer("from sympy import *\nreponse = " + sp.srepr(expr))
        return resultat.valeur if resultat.statut == "ok" else {"genre": "autre", "texte": resultat.statut}
    return serialiser(expr)


def analyser_options(q: dict) -> dict:
    options = q.get("options") or []
    valeurs: list[dict | None] = []
    erreurs: dict[int, str] = {}
    for k, o in enumerate(options):
        try:
            v = serialiser_sure(valeur_texte(o))
            v["decimale"] = bool(re.search(r"\d[.]\d|\{,\}", o))
            valeurs.append(v if v.get("genre") in ("scalaire", "tuple") else None)
            if valeurs[-1] is None:
                erreurs[k] = "valeur non numérique"
        except NonAnalysable as exc:
            valeurs.append(None)
            erreurs[k] = str(exc)[:120]

    anomalies = []
    gauches = [membre_gauche(o) for o in options]
    comptes = Counter(g for g in gauches if g)
    if len(comptes) > 1:
        majoritaire, n = comptes.most_common(1)[0]
        if n > 1 and n >= sum(comptes.values()) / 2:
            autres = [k for k, g in enumerate(gauches) if g and g != majoritaire]
            anomalies.append({"code": "membre_gauche_incoherent", "options": autres,
                              "detail": f"« {majoritaire} = » attendu, trouvé {[gauches[k] for k in autres]}"})

    unite_commune = len({hors_math(o) for o in options}) == 1
    pur_math = all(not hors_math(o) for o in options)
    analysees = [k for k, v in enumerate(valeurs) if v is not None]
    numerique = bool(options) and len(analysees) == len(options) and unite_commune
    if not numerique and pur_math and len(analysees) >= max(2, len(options) - 1):
        # Options toutes mathématiques dont une seule résiste : probable faute de saisie.
        anomalies.append({"code": "option_non_analysable", "options": sorted(erreurs),
                          "detail": "; ".join(erreurs.values())})
    if numerique:
        doublons = [(i, j) for i in range(len(valeurs)) for j in range(i + 1, len(valeurs))
                    if egales(valeurs[i], valeurs[j], rel=1e-9) is True]
        if doublons:
            anomalies.append({"code": "options_de_meme_valeur", "options": sorted({k for d in doublons for k in d}),
                              "detail": str(doublons)})
    return {"numerique": numerique, "valeurs": valeurs, "anomalies": anomalies,
            "non_analysees": sorted(erreurs)}


def tolerance(q: dict) -> float:
    t = q.get("tolerance")
    return float(t) if isinstance(t, (int, float)) and t > 0 else 0.01


def controle_reponse_numerique(q: dict) -> dict | None:
    if q.get("type") != "reponse_courte" or q.get("reponse_numerique") is None:
        return None
    base = {"niveau": 1, "controle": "reponse_vs_numerique"}
    try:
        valeur = serialiser_sure(valeur_texte(q["reponse"]))
    except NonAnalysable:
        return {**base, "statut": "non_analysable", "raison": "reponse non analysable par SymPy"}
    cible = serialiser(sp.nsimplify(q["reponse_numerique"]) if isinstance(q["reponse_numerique"], int)
                       else sp.Float(q["reponse_numerique"]))
    verdict = egales(valeur, cible, rel=tolerance(q), abs_=1e-9)
    valeurs = {"reponse": valeur.get("texte"), "reponse_numerique": q["reponse_numerique"]}
    if verdict is None:
        return {**base, "statut": "non_analysable", "raison": "reponse non numérique", "valeurs": valeurs}
    return {**base, "statut": "coherent" if verdict else "incoherent", "valeurs": valeurs,
            "raison": "" if verdict else "reponse et reponse_numerique divergent"}


INDICES_CALCUL = re.compile(r"valeur|calculer|vaut|mettre sous la forme|est égal|déterminer la valeur", re.I)
NON_FIABLE = (sp.Limit, sp.Derivative)


def candidat_calcul_direct(q: dict) -> tuple[str, sp.Expr] | None:
    """Unique égalité « NOM = expression close » d'un énoncé qui demande une valeur."""
    if not INDICES_CALCUL.search(q.get("enonce", "")):
        return None
    egalites = []
    for m in segments_math(q["enonce"])[0]:
        membres = _membres(normaliser(m))
        if len(membres) == 2 and re.fullmatch(r"[A-Za-z](_\{?\w+\}?)?", membres[0].strip()):
            egalites.append((membres[0].strip(), membres[1]))
        elif len(membres) > 1:
            egalites.append(None)
    if len(egalites) != 1 or egalites[0] is None:
        return None
    nom, droite = egalites[0]
    try:
        expr = expression(droite)
    except NonAnalysable:
        return None
    if expr.free_symbols or expr.has(*NON_FIABLE) or expr.is_Number:
        return None
    return nom, expr


def valeur_stockee(q: dict) -> tuple[dict | None, str]:
    """Réponse stockée d'une réponse courte, sérialisée (exacte de préférence)."""
    try:
        v = serialiser_sure(valeur_texte(q["reponse"]))
        if v.get("genre") in ("scalaire", "tuple", "ensemble"):
            return v, "reponse"
    except NonAnalysable:
        pass
    if q.get("reponse_numerique") is not None:
        return serialiser(sp.Float(q["reponse_numerique"])), "reponse_numerique"
    return None, ""


def comparer_a_la_question(q: dict, valeur: dict, options: dict | None, option: int | None = None) -> dict:
    """Compare une valeur recalculée à la réponse stockée : statut, raison, détails."""
    if q.get("type") == "reponse_courte":
        stockee, champ = valeur_stockee(q)
        if stockee is None:
            return {"statut": "non_verifiable", "raison": "réponse stockée non comparable (texte, intervalle…)"}
        rel = TOL_EXACTE if champ == "reponse" else tolerance(q)
        verdict = egales(valeur, stockee, rel=rel)
        if verdict is None:
            return {"statut": "non_verifiable", "raison": "valeurs non comparables (forme ou variables différentes)"}
        detail = {"comparee_a": champ, "valeur_stockee": stockee.get("texte")}
        if verdict:
            return {"statut": "verifie", "raison": f"égale à {champ}", **detail}
        if q.get("reponse_corrige"):
            try:
                corrige = serialiser_sure(valeur_texte(q["reponse_corrige"]))
                if egales(valeur, corrige):
                    return {"statut": "desaccord", "raison": "egale_au_corrige_publie", **detail}
            except NonAnalysable:
                pass
        return {"statut": "desaccord", "raison": "valeur_differente", **detail}

    bonne = q.get("bonne_reponse")
    if options and options["numerique"] and valeur.get("genre") in ("scalaire", "tuple"):
        trouvees, mode = correspondances(valeur, options["valeurs"])
        detail = {"options_egales": trouvees, "correspondance": mode, "bonne_reponse": bonne}
        if trouvees == [bonne]:
            return {"statut": "verifie", "raison": f"égale à l'option {bonne} ({mode})", **detail}
        if bonne in trouvees:
            return {"statut": "non_verifiable", "raison": "plusieurs options ont cette valeur", **detail}
        if trouvees:
            return {"statut": "desaccord", "raison": "autre_option", **detail}
        return {"statut": "desaccord", "raison": "aucune_option", **detail}
    if option is not None:
        detail = {"option_calculee": option, "bonne_reponse": bonne}
        if not 0 <= option < len(q.get("options") or []):
            return {"statut": "non_verifiable", "raison": "indice d'option hors limites", **detail}
        if option == bonne:
            return {"statut": "verifie", "raison": f"le programme désigne l'option {bonne}", **detail}
        return {"statut": "desaccord", "raison": "autre_option", **detail}
    return {"statut": "non_verifiable", "raison": "options non numériques et aucun indice calculé"}


def controle_calcul_direct(q: dict, options: dict | None, delai: float) -> dict | None:
    candidat = candidat_calcul_direct(q)
    if candidat is None:
        return None
    nom, expr = candidat
    base = {"niveau": 1, "controle": "calcul_direct", "expression": f"{nom} = {expr}"}
    resultat = bac.executer("from sympy import *\nreponse = " + sp.srepr(expr), delai=delai)
    if resultat.statut != "ok" or (resultat.valeur or {}).get("genre") != "scalaire":
        return {**base, "statut": "non_verifiable", "raison": f"calcul impossible ({resultat.statut})"}
    return {**base, **comparer_a_la_question(q, resultat.valeur, options),
            "valeur_calculee": resultat.valeur.get("texte")}


def texte_valeur(valeur: dict | None) -> str | None:
    if not valeur:
        return None
    if valeur.get("genre") in ("tuple", "ensemble"):
        return "(" + " ; ".join(str(texte_valeur(e)) for e in valeur["elements"]) + ")"
    return valeur.get("texte")


def niveau1(q: dict, delai: float) -> tuple[list[dict], dict | None]:
    controles = []
    options = None
    if q.get("type", "qcm") == "qcm":
        options = analyser_options(q)
        controles.append({"niveau": 1, "controle": "options",
                          "statut": "anomalie" if options["anomalies"] else
                          ("ok" if options["numerique"] else "non_numerique"),
                          "anomalies": options["anomalies"],
                          "valeurs": [texte_valeur(v) for v in options["valeurs"]]})
    else:
        c = controle_reponse_numerique(q)
        if c:
            controles.append(c)
    if q.get("matiere") == "mathematiques":
        c = controle_calcul_direct(q, options, delai)
        if c:
            controles.append(c)
    return controles, options


# =============================================================== niveau 2
CONSIGNE = """Tu vérifies des réponses de QCM et de questions à réponse courte de concours marocains \
(ENSA, ENSAM, niveau 2e année bac sciences maths). Pour la question donnée, écris un court programme Python \
qui RECALCULE la réponse avec SymPy à partir de l'énoncé seul. Ne recopie pas une option : calcule.

Règles du programme :
- imports autorisés : sympy, math, fractions (ex. `from sympy import *`) ; rien d'autre ;
- interdits : fichiers, réseau, os, sys, eval, exec, getattr, sympify/parse_expr sur du texte, f-strings, \
noms commençant par « _ » ; chaînes seulement pour nommer des symboles (Symbol('x'), symbols('a b')) ;
- il doit s'exécuter en moins de 10 secondes ;
- il affecte la réponse à la variable `reponse` : expression SymPy exacte (Rational, sqrt, pi…), nombre, \
n-uplet (tuple) ou ensemble (FiniteSet) ; si la réponse dépend d'une variable de l'énoncé (n, x…), utilise \
le même nom de symbole ;
- pour un QCM dont les options ne sont pas des valeurs (affirmations, relations), affecte aussi à `option` \
l'indice (à partir de 0) de l'option que ton calcul établit ;
- le filtre refuse : try/except, classes, docstrings, texte dans print, sympy.abc, itertools ; utilise des commentaires # si besoin ;
- si la question ne se ramène pas à un calcul (démonstration, figure indispensable, logique verbale), \
écris `reponse = None`.

Réponds uniquement par un objet JSON : {"programme": "<code Python>", "remarque": "<une phrase>"}"""


def demande_verification(q: dict) -> str:
    morceaux = [f"Question {q['id']} ({q.get('type', 'qcm')}, chapitre {q.get('chapitre')})."]
    if q.get("contexte"):
        morceaux.append("Contexte commun :\n" + q["contexte"])
    morceaux.append("Énoncé :\n" + q["enonce"])
    if q.get("options"):
        morceaux.append("Options (indices à partir de 0) :\n" + "\n".join(f"{k}. {o}" for k, o in enumerate(q["options"])))
    if q.get("unite"):
        morceaux.append(f"Unité attendue : {q['unite']}")
    if q.get("figure"):
        morceaux.append("(La question s'appuie sur une figure non fournie ; si elle est indispensable, reponse = None.)")
    return "\n\n".join(morceaux)


def lire_json(texte: str) -> dict:
    bloc = re.search(r"```python\s*(.+?)```", texte, re.S)
    texte = re.sub(r"^```(?:json)?\s*|\s*```$", "", texte.strip())
    try:
        return json.loads(texte)
    except json.JSONDecodeError:
        debut, fin = texte.find("{"), texte.rfind("}")
        if debut >= 0 and fin > debut:
            try:
                return json.loads(texte[debut:fin + 1])
            except json.JSONDecodeError:
                pass
    return {"programme": bloc.group(1)} if bloc else {}


def eligibilite_niveau2(q: dict, options: dict | None) -> str | None:
    """Raison de non-éligibilité au niveau 2, ou None si la question est éligible."""
    if q.get("matiere") != "mathematiques":
        return "physique-chimie : contrôles de niveau 1 seulement"
    if q.get("type", "qcm") == "qcm":
        textes = {re.sub(r"\W", "", o).lower() for o in q.get("options") or []}
        if textes <= {"vrai", "faux"}:
            return "QCM vrai/faux sur un énoncé logique"
        return None
    if valeur_stockee(q)[0] is None:
        return "réponse stockée non comparable (texte, intervalle, fonction par morceaux…)"
    return None


class VerificateurModele:
    """Niveau 2 : programme écrit par un modèle, exécuté dans le bac à sable."""

    def __init__(self, fournisseur, simulation: bool = False, dossier: Path = TRAVAIL, delai: float = 10.0):
        self.f = fournisseur
        self.simulation = simulation
        self.cache = dossier / "cache"
        self.journal = dossier / "journal.jsonl"
        self.delai = delai
        self.appels = 0

    def fichier_cache(self, q: dict) -> Path:
        demande = demande_verification(q)
        h = hashlib.sha256(json.dumps([self.f.nom, self.f.modele, CONSIGNE, demande], ensure_ascii=False).encode())
        return self.cache / f"verification-cas-{q['id']}-{h.hexdigest()[:24]}.json"

    def programme(self, q: dict) -> tuple[dict | None, bool]:
        """(réponse du modèle, venue du cache) ; (None, False) en simulation sans cache."""
        demande = demande_verification(q)
        fichier = self.fichier_cache(q)
        if fichier.exists():
            return json.loads(fichier.read_text(encoding="utf-8")), True
        if self.simulation:
            return None, False
        appel = self.f.generer(CONSIGNE, [], demande)
        self.appels += 1
        resultat = lire_json(appel.texte)
        self.cache.mkdir(parents=True, exist_ok=True)
        fichier.write_text(json.dumps(resultat, ensure_ascii=False, indent=1), encoding="utf-8")
        with self.journal.open("a", encoding="utf-8") as j:
            j.write(json.dumps({
                "date": datetime.now(timezone.utc).isoformat(), "tache": q["id"], "etape": "verification_cas",
                "fournisseur": self.f.nom, "modele": self.f.modele, "images": 0,
                "jetons_entree": getattr(appel, "jetons_entree", None),
                "jetons_sortie": getattr(appel, "jetons_sortie", None),
                "duree_s": round(getattr(appel, "duree_s", 0.0), 1),
            }) + "\n")
        return resultat, False

    def verifier(self, q: dict, options: dict | None) -> dict:
        base = {"niveau": 2, "controle": "programme_modele", "fournisseur": f"{self.f.nom}:{self.f.modele}"}
        try:
            reponse, en_cache = self.programme(q)
        except Exception as exc:  # noqa: BLE001 - un échec d'API ne doit pas arrêter le lot
            return {**base, "statut": "non_execute", "raison": f"appel au modèle impossible : {str(exc)[:200]}"}
        if reponse is None:
            return {**base, "statut": "non_execute", "raison": "simulation : appel prévu"}
        code = reponse.get("programme")
        if not isinstance(code, str) or not code.strip():
            return {**base, "statut": "non_verifiable", "raison": "le modèle n'a pas rendu de programme", "cache": en_cache}
        resultat = bac.executer(code, delai=self.delai)
        details = {**base, "cache": en_cache, "programme": code, "remarque": reponse.get("remarque"),
                   "execution": resultat.resume()}
        if resultat.statut != "ok":
            return {**details, "statut": "non_verifiable",
                    "raison": f"programme {resultat.statut} : {'; '.join(resultat.raisons)[:300]}"}
        valeur = resultat.valeur or {"genre": "aucune"}
        if valeur["genre"] == "aucune" and resultat.option is None:
            return {**details, "statut": "non_verifiable", "raison": "le modèle juge la question hors de portée d'un calcul"}
        comparaison = comparer_a_la_question(q, valeur, options, resultat.option)
        return {**details, **comparaison, "valeur_calculee": valeur.get("texte")}


def creer_fournisseur(nom: str, modele: str | None):
    """Fournisseur de pipeline/fournisseurs.py (importé seulement ici : httpx, PIL)."""
    cles = {"gemini": ["GEMINI_API_KEY"], "anthropic": ["ANTHROPIC_API_KEY"], "openai": ["OPENAI_API_KEY", "OPENAI_BASE_URL"]}
    from fournisseurs import charger_env
    charger_env()  # .env de la racine (non versionné), sans écraser l'environnement
    if nom in cles and not any(os.environ.get(c) for c in cles[nom]):
        raise SystemExit(f"--fournisseur {nom} : définir {' ou '.join(cles[nom])} (ou utiliser --simulation)")
    from fournisseurs import creer
    return creer(nom, modele)


class FournisseurSimulation:
    nom = "simulation"

    def __init__(self, nom: str, modele: str | None):
        self.nom, self.modele = nom, modele or os.environ.get("EXTRACTION_MODELE") or {
            "gemini": "gemini-2.5-flash", "anthropic": "claude-sonnet-5-5", "openai": "gpt-4.1-mini"}.get(nom, "?")

    def generer(self, *args, **kwargs):
        raise RuntimeError("aucun appel en simulation")


# =============================================================== assemblage
def charger(dossier: Path, ids: set[str] | None = None) -> list[tuple[str, dict]]:
    questions = []
    fichiers = [dossier] if dossier.is_file() else sorted(dossier.rglob("*.json"))
    for fichier in fichiers:
        for q in json.loads(fichier.read_text(encoding="utf-8")).get("questions", []):
            if not ids or q.get("id") in ids:
                questions.append((fichier.relative_to(ROOT).as_posix() if fichier.is_relative_to(ROOT) else str(fichier), q))
    return questions


def statut_final(controles: list[dict], attente: bool) -> tuple[str, str]:
    desaccords = [c for c in controles if c.get("statut") in ("desaccord", "incoherent")]
    if desaccords:
        return "desaccord", "; ".join(f"{c['controle']} : {c.get('raison')}" for c in desaccords)
    verifies = [c for c in controles if c.get("statut") == "verifie"]
    if verifies:
        return "verifie", "; ".join(f"{c['controle']} : {c.get('raison')}" for c in verifies)
    if attente:
        return "en_attente", "aucun contrôle déterministe ne tranche ; niveau 2 non exécuté"
    raisons = [c.get("raison") for c in controles if c.get("niveau") == 2 and c.get("raison")]
    return "non_verifiable", raisons[0] if raisons else "aucun contrôle ne recalcule la réponse"


def verifier_question(fichier: str, q: dict, modele: VerificateurModele | None, delai: float) -> dict:
    controles, options = niveau1(q, delai)
    raison_n2 = eligibilite_niveau2(q, options)
    attente = False
    if raison_n2:
        controles.append({"niveau": 2, "controle": "programme_modele", "eligible": False, "statut": "non_verifiable",
                          "raison": raison_n2})
    elif modele is not None:
        c = {**modele.verifier(q, options), "eligible": True}
        controles.append(c)
        attente = c["statut"] == "non_execute"
    else:
        controles.append({"niveau": 2, "controle": "programme_modele", "eligible": True, "statut": "non_execute",
                          "raison": "niveau 2 non demandé (--fournisseur ou --simulation)"})
        attente = True
    if any(c.get("controle") == "calcul_direct" and c.get("statut") in ("verifie", "desaccord") for c in controles):
        attente = False
    statut, raison = statut_final(controles, attente)
    anomalies = [a["code"] for c in controles for a in c.get("anomalies", [])]
    return {"id": q["id"], "fichier": fichier, "matiere": q.get("matiere"), "type": q.get("type", "qcm"),
            "provenance_reponse": q.get("provenance_reponse"), "statut": statut, "raison": raison,
            "anomalies": anomalies, "controles": controles}


def bilan(resultats: list[dict], fournisseur: str | None, simulation: bool) -> dict:
    n = len(resultats)

    def controles(nom):
        return [c for r in resultats for c in r["controles"] if c["controle"] == nom]

    numerique = controles("reponse_vs_numerique")
    opts = controles("options")
    direct = controles("calcul_direct")
    n2 = controles("programme_modele")
    tranches = [r for r in resultats if r["statut"] in ("verifie", "desaccord")]
    par_provenance: dict[str, Counter] = defaultdict(Counter)
    for r in resultats:
        par_provenance[str(r["provenance_reponse"])][r["statut"]] += 1
    priorite = {"desaccord": 0, "en_attente": 2, "non_verifiable": 3, "verifie": 4}
    file = sorted(resultats, key=lambda r: (priorite[r["statut"]] - (1 if r["anomalies"] and r["statut"] != "desaccord" else 0), r["id"]))
    return {
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fournisseur": fournisseur, "simulation": simulation, "questions": n,
        "par_statut": dict(Counter(r["statut"] for r in resultats)),
        "par_provenance": {k: dict(v) for k, v in sorted(par_provenance.items())},
        "couverture": {
            "reponse_tranchee": {"questions": len(tranches), "part": round(len(tranches) / n, 3) if n else 0},
            "niveau1": {
                "questions_avec_un_controle_applicable": sum(
                    1 for r in resultats if any(c["niveau"] == 1 and c["statut"] not in ("non_numerique", "non_analysable")
                                                for c in r["controles"])),
                "reponse_vs_numerique": dict(Counter(c["statut"] for c in numerique)),
                "options_qcm": dict(Counter(c["statut"] for c in opts)),
                "calcul_direct": dict(Counter(c["statut"] for c in direct)),
            },
            "niveau2": {
                "eligibles": sum(1 for c in n2 if c.get("eligible")),
                "statuts": dict(Counter(c["statut"] for c in n2)),
            },
        },
        "desaccords": [{"id": r["id"], "provenance_reponse": r["provenance_reponse"], "raison": r["raison"]}
                       for r in resultats if r["statut"] == "desaccord"],
        "anomalies": {r["id"]: r["anomalies"] for r in resultats if r["anomalies"]},
        "file_validation": [r["id"] for r in file if r["statut"] == "desaccord" or r["anomalies"]],
    }


# =============================================================== lots (-50 %)
LOTS_CAS = TRAVAIL / "lots_cas"
MAX_TOKENS_N2 = 16000


def copies() -> set[str]:
    analyse = ROOT / "data" / "embeddings" / "analyse.json"
    if not analyse.exists():
        return set()
    return {d["b"] for d in json.loads(analyse.read_text(encoding="utf-8")).get("doublons", [])}


def soumettre_lot_n2(questions: list[tuple[str, dict]], modele: "VerificateurModele", budget: float,
                     pilote: int | None) -> None:
    """Envoie en lot les programmes de niveau 2 manquants (copies et questions dépendantes exclues)."""
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    from fournisseur_claude import PRIX, REMISE_LOT

    exclues = copies()
    en_vol = set()
    for chemin in LOTS_CAS.glob("*.json") if LOTS_CAS.exists() else []:
        info = json.loads(chemin.read_text(encoding="utf-8"))
        if not info.get("recupere"):
            en_vol |= {r["fichier"] for r in info["requetes"].values()}
    a_faire = []
    for _, q in questions:
        if q.get("depend_de") or q["id"] in exclues:
            continue
        _, options = niveau1(q, 5.0)
        if eligibilite_niveau2(q, options):
            continue
        fichier = modele.fichier_cache(q)
        if not fichier.exists() and fichier.name not in en_vol:
            a_faire.append(q)
    if pilote:
        a_faire = a_faire[::max(1, len(a_faire) // pilote)][:pilote]
    entree, sortie, _ = PRIX.get(modele.f.modele, max(PRIX.values()))
    prevu = len(a_faire) * (1500 * entree + 3000 * sortie) / 1e6 * REMISE_LOT
    print(f"{len(a_faire)} programme(s) à demander, coût estimé {prevu:.2f} $ (budget {budget:.2f} $)")
    if not a_faire:
        return
    if prevu > budget:
        raise SystemExit("estimation au-dessus du budget : rien n'est envoyé")
    requetes, meta = [], {}
    for n, q in enumerate(a_faire):
        params = modele.f.parametres(CONSIGNE, [], demande_verification(q))
        params["max_tokens"] = MAX_TOKENS_N2
        cid = f"c{n:05d}"
        requetes.append(Request(custom_id=cid, params=MessageCreateParamsNonStreaming(**params)))
        meta[cid] = {"cle": q["id"], "fichier": modele.fichier_cache(q).name}
    lot = modele.f.client.messages.batches.create(requests=requetes)
    LOTS_CAS.mkdir(parents=True, exist_ok=True)
    (LOTS_CAS / f"{lot.id}.json").write_text(json.dumps(
        {"lot": lot.id, "date": datetime.now(timezone.utc).isoformat(), "modele": modele.f.modele,
         "requetes": meta}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"lot {lot.id} : {len(requetes)} requête(s) envoyée(s)")


def recuperer_lots_n2(modele: "VerificateurModele") -> None:
    for chemin in sorted(LOTS_CAS.glob("*.json")) if LOTS_CAS.exists() else []:
        info = json.loads(chemin.read_text(encoding="utf-8"))
        if info.get("recupere"):
            continue
        etat = modele.f.etat_lot(info["lot"])
        if etat.processing_status != "ended":
            c = etat.request_counts
            print(f"lot {info['lot']} : en cours ({c.processing} en traitement, {c.succeeded} terminées)")
            continue
        ranges = rates = 0
        depense = 0.0
        modele.cache.mkdir(parents=True, exist_ok=True)
        with modele.journal.open("a", encoding="utf-8") as j:
            for cid, appel, erreur in modele.f.resultats_lot(info["lot"]):
                req = info["requetes"].get(cid)
                if req is None:
                    continue
                if appel is None:
                    rates += 1
                    continue
                depense += appel.cout or 0
                j.write(json.dumps({
                    "date": datetime.now(timezone.utc).isoformat(), "tache": req["cle"], "etape": "verification_cas",
                    "fournisseur": modele.f.nom, "modele": appel.modele_reel or modele.f.modele, "images": 0,
                    "jetons_entree": appel.jetons_entree, "jetons_sortie": appel.jetons_sortie,
                    "cache_lu": appel.cache_lu, "cache_ecrit": appel.cache_ecrit,
                    "cout_usd": round(appel.cout or 0, 5), "duree_s": 0.0, "lot": info["lot"],
                }) + "\n")
                if appel.tronque:
                    rates += 1
                    continue
                (modele.cache / req["fichier"]).write_text(
                    json.dumps(lire_json(appel.texte), ensure_ascii=False, indent=1), encoding="utf-8")
                ranges += 1
        info.update(recupere=True, cout_usd=round(depense, 4), ranges=ranges, rates=rates)
        chemin.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"lot {info['lot']} : {ranges} programme(s) en cache, {rates} raté(s), coût réel {depense:.2f} $")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Vérification des réponses par calcul formel (SymPy)")
    p.add_argument("--questions", default=str(QUESTIONS), help="dossier ou fichier de questions")
    p.add_argument("--ids", default="", help="identifiants séparés par des virgules")
    p.add_argument("--fournisseur", default=None, help="gemini, anthropic ou openai : active le niveau 2")
    p.add_argument("--modele", default=None)
    p.add_argument("--simulation", action="store_true", help="niveau 2 sans appel : affiche le plan")
    p.add_argument("--delai", type=float, default=10.0, help="délai d'exécution d'un programme (s)")
    p.add_argument("--sortie", default=str(SORTIE))
    p.add_argument("--lot", choices=["soumettre", "recuperer"], help="niveau 2 en lot (-50 %%), fournisseur anthropic")
    p.add_argument("--pilote", type=int, default=None, help="avec --lot soumettre : échantillon de N questions")
    p.add_argument("--budget", type=float, default=5.0, help="avec --lot soumettre : plafond en dollars")
    args = p.parse_args(argv)

    try:
        import antlr4  # noqa: F401
    except ImportError:
        raise SystemExit("analyseur LaTeX de SymPy absent : pip install antlr4-python3-runtime==4.11") from None

    modele = None
    if args.simulation:
        modele = VerificateurModele(FournisseurSimulation(args.fournisseur or "gemini", args.modele), simulation=True,
                                    delai=args.delai)
    elif args.fournisseur:
        modele = VerificateurModele(creer_fournisseur(args.fournisseur, args.modele), delai=args.delai)

    questions = charger(Path(args.questions), set(filter(None, args.ids.split(","))) or None)
    if args.lot:
        if modele is None or modele.f.nom != "claude":
            raise SystemExit("--lot demande --fournisseur anthropic")
        if args.lot == "soumettre":
            soumettre_lot_n2(questions, modele, args.budget, args.pilote)
        else:
            recuperer_lots_n2(modele)
        return 0
    debut = time.time()
    resultats = []
    for fichier, q in questions:
        r = verifier_question(fichier, q, modele, args.delai)
        resultats.append(r)
        marque = f" [{', '.join(r['anomalies'])}]" if r["anomalies"] else ""
        print(f"{r['id']:28} {r['statut']:15} {r['raison'][:90]}{marque}")
    nom = f"{modele.f.nom}:{modele.f.modele}" if modele else None
    resume = bilan(resultats, nom, args.simulation)
    sortie = Path(args.sortie)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps({"bilan": resume, "questions": resultats}, ensure_ascii=False, indent=1),
                      encoding="utf-8")
    print(f"\n{len(resultats)} questions en {time.time() - debut:.0f} s -> {sortie}")
    print(json.dumps({k: resume[k] for k in ("par_statut", "par_provenance", "couverture")}, ensure_ascii=False, indent=1))
    if args.simulation:
        prevus = [r["id"] for r in resultats for c in r["controles"]
                  if c["controle"] == "programme_modele" and c["statut"] == "non_execute"]
        print(f"\n[simulation] niveau 2 : {len(prevus)} appel(s) prévu(s) (texte seul), "
              f"{sum(1 for r in resultats for c in r['controles'] if c.get('cache'))} en cache")
    return 0


if __name__ == "__main__":
    sys.exit(main())
