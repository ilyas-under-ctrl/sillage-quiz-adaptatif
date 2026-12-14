"""Bac à sable d'exécution des petits programmes SymPy (vérification des réponses).

Un programme de vérification (écrit par un modèle, ou généré par
pipeline/verifier_cas.py) doit affecter sa réponse à la variable `reponse`
(et, pour un QCM aux options non numériques, l'indice calculé à `option`).

Deux barrières successives :

1. analyse statique (module `ast`) : seuls quelques types de nœuds sont admis ;
   imports limités à sympy, math et fractions ; aucun nom ni attribut commençant
   par « _ » ; liste de noms interdits (open, exec, eval, compile, getattr,
   __import__, os, sys, subprocess, socket, lambdify, sympify…) ; chaînes
   littérales restreintes à des noms de symboles (SymPy évalue les chaînes qu'on
   lui passe : `sympify("__import__('os')…")` serait une évasion). Un programme
   refusé n'est jamais exécuté ;
2. exécution dans un sous-processus `python -I` (sans variables d'environnement
   héritées, donc sans clé d'API, dans un dossier temporaire vide), avec un délai
   maximal ; builtins réduits et import restreint ; l'analyseur de chaînes de
   SymPy est bridé (`parse_expr` n'accepte que des noms et opérateurs, sans
   parenthèses). Sous Windows le processus est placé dans un « job object »
   (mémoire limitée, aucun processus enfant) ; sous Linux/macOS, limites
   `resource` (mémoire, temps CPU).

La valeur rendue est sérialisée dans le sous-processus (texte et évaluations
numériques en chaînes décimales de 30 chiffres) : le processus parent ne fait
jamais `eval` ni `sympify` de la sortie.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field

DELAI_PAR_DEFAUT = 10.0
MEMOIRE_MAX = 1024 * 1024 * 1024  # 1 Go : SymPy importé occupe ~150 Mo
MARQUEUR = "@@RESULTAT_CAS@@"

MODULES_AUTORISES = {"sympy", "math", "fractions"}

NOMS_INTERDITS = {
    # évaluation et introspection
    "exec", "eval", "compile", "open", "getattr", "setattr", "delattr", "hasattr", "globals", "locals",
    "vars", "dir", "input", "breakpoint", "help", "exit", "quit", "memoryview", "type", "object", "super",
    "classmethod", "staticmethod", "property", "format", "format_map", "chr", "bytes", "bytearray",
    "__import__", "__builtins__", "builtins", "importlib",
    # système
    "os", "sys", "subprocess", "socket", "shutil", "pathlib", "ctypes", "pickle", "marshal", "io",
    "multiprocessing", "threading", "signal", "system", "popen", "spawn",
    # getattr déguisés et accès aux modules chargés (ex. fractions.operator.attrgetter("sys"))
    "operator", "attrgetter", "methodcaller", "itemgetter", "modules", "types", "inspect", "gc",
    # SymPy : fonctions qui évaluent du texte ou exécutent du code généré, sous-modules à risque
    "sympify", "parse_expr", "parse_latex", "lambdify", "preview", "init_printing", "init_session",
    "codegen", "autowrap", "ufuncify", "binary_function", "plot", "textplot", "testing", "utilities",
    "external", "interactive", "parsing", "plotting", "printing", "runtests", "doctest",
    # cadres d'exécution accessibles depuis un générateur ou une fonction
    "gi_frame", "gi_code", "gi_yieldfrom", "f_globals", "f_locals", "f_builtins", "f_back", "f_code",
    "tb_frame", "tb_next", "cr_frame", "cr_code", "ag_frame", "ag_code", "func_globals", "mro",
}

NOEUDS_AUTORISES = (
    ast.Module, ast.Expr, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.For, ast.While, ast.If, ast.Break,
    ast.Continue, ast.Pass, ast.FunctionDef, ast.Return, ast.arguments, ast.arg, ast.Lambda, ast.Call,
    ast.keyword, ast.Name, ast.Load, ast.Store, ast.Attribute, ast.Subscript, ast.Slice, ast.Constant,
    ast.List, ast.Tuple, ast.Set, ast.Dict, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp,
    ast.comprehension, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.Starred,
    ast.Assert, ast.NamedExpr, ast.Import, ast.ImportFrom, ast.alias,
    ast.operator, ast.unaryop, ast.boolop, ast.cmpop,
)

# Chaînes littérales admises : des noms de symboles (« x », « a b c », « x:3 »)
# et des nombres (« 1/3 », « 0.5 ») ; pas de parenthèses, guillemets ni crochets.
CHAINE_SURE = re.compile(r"[A-Za-z0-9_ ,:+\-*/^.]*")


def verifier_programme(code: str) -> list[str]:
    """Liste des violations de la politique du bac à sable (vide si le programme est admis)."""
    try:
        arbre = ast.parse(code)
    except SyntaxError as exc:
        return [f"syntaxe invalide : {exc.msg} (ligne {exc.lineno})"]
    violations: list[str] = []

    def signaler(noeud: ast.AST, message: str) -> None:
        violations.append(f"ligne {getattr(noeud, 'lineno', '?')} : {message}")

    for noeud in ast.walk(arbre):
        if not isinstance(noeud, NOEUDS_AUTORISES):
            signaler(noeud, f"construction interdite ({type(noeud).__name__})")
            continue
        if isinstance(noeud, ast.Import):
            for alias in noeud.names:
                if alias.name not in MODULES_AUTORISES:
                    signaler(noeud, f"import interdit : {alias.name}")
        elif isinstance(noeud, ast.ImportFrom):
            if noeud.level or noeud.module not in MODULES_AUTORISES:
                signaler(noeud, f"import interdit : {noeud.module}")
            for alias in noeud.names:
                if alias.name != "*" and (alias.name.startswith("_") or alias.name in NOMS_INTERDITS):
                    signaler(noeud, f"import interdit : {noeud.module}.{alias.name}")
        if isinstance(noeud, ast.alias) and noeud.asname and (noeud.asname.startswith("_") or noeud.asname in NOMS_INTERDITS):
            signaler(noeud, f"alias interdit : {noeud.asname}")
        elif isinstance(noeud, ast.Name):
            if noeud.id.startswith("_") or noeud.id in NOMS_INTERDITS:
                signaler(noeud, f"nom interdit : {noeud.id}")
        elif isinstance(noeud, ast.Attribute):
            if noeud.attr.startswith("_") or noeud.attr in NOMS_INTERDITS:
                signaler(noeud, f"attribut interdit : {noeud.attr}")
        elif isinstance(noeud, (ast.FunctionDef, ast.arg)):
            nom = noeud.name if isinstance(noeud, ast.FunctionDef) else noeud.arg
            if nom.startswith("_") or nom in NOMS_INTERDITS:
                signaler(noeud, f"nom interdit : {nom}")
        elif isinstance(noeud, ast.keyword) and noeud.arg and noeud.arg.startswith("_"):
            signaler(noeud, f"argument interdit : {noeud.arg}")
        elif isinstance(noeud, ast.Constant):
            if isinstance(noeud.value, bytes):
                signaler(noeud, "octets littéraux interdits")
            elif isinstance(noeud.value, str) and (not CHAINE_SURE.fullmatch(noeud.value) or "__" in noeud.value
                                                   or len(noeud.value) > 200):
                signaler(noeud, f"chaîne littérale interdite : {noeud.value[:40]!r}")
    return violations


# --------------------------------------------------------------- sérialisation
# Code partagé : exécuté dans le sous-processus (valeur du programme) et dans le
# processus parent (valeurs des réponses stockées), pour que les deux côtés soient
# évalués exactement de la même façon (mêmes points d'échantillonnage).
CODE_SERIALISATION = r'''
import fractions as _fractions
import sympy as _sp
from sympy.core.function import AppliedUndef as _AppliedUndef

BASES = (3, 4, 5, 6, 8)
NB_POINTS = 4


def point(nom, k):
    """Valeur entière donnée au symbole `nom` au k-ième point d'échantillonnage."""
    return BASES[k] + sum(map(ord, nom)) % 3


def _decimal(v):
    v = _sp.Float(v, 30)
    if v.is_zero:
        return "0"
    return _sp.sstr(v, full_prec=True).replace("E", "e")


def _nombre(x):
    """[partie réelle, partie imaginaire] en chaînes décimales, ou None."""
    try:
        if x in (_sp.oo, -_sp.oo):
            return ["oo" if x == _sp.oo else "-oo", "0"]
        z = _sp.N(x, 30)
        if z in (_sp.oo, -_sp.oo):
            return ["oo" if z == _sp.oo else "-oo", "0"]
        if not z.is_number or z.has(_sp.zoo, _sp.nan, _sp.oo, -_sp.oo):
            return None
        re_, im_ = z.as_real_imag()
        re_, im_ = _sp.N(re_, 30), _sp.N(im_, 30)
        if not (re_.is_finite and im_.is_finite):
            return None
        return [_decimal(re_), _decimal(im_)]
    except Exception:
        return None


def _evaluer(e):
    try:
        # |f(x)| sous une intégrale : SymPy intègre bien la forme par morceaux, mal la valeur absolue.
        e = e.replace(lambda a: isinstance(a, _sp.Integral) and a.has(_sp.Abs), lambda a: a.rewrite(_sp.Piecewise))
    except Exception:
        pass
    try:
        e2 = e.doit()
    except Exception:
        e2 = e
    return _nombre(e2)


def serialiser(v, profondeur=0):
    if profondeur > 3:
        return {"genre": "autre", "texte": "structure trop imbriquée"}
    if v is None:
        return {"genre": "aucune"}
    if isinstance(v, bool) or isinstance(v, _sp.logic.boolalg.BooleanAtom):
        return {"genre": "booleen", "valeur": bool(v)}
    if isinstance(v, str):
        return {"genre": "texte", "texte": v[:200]}
    if isinstance(v, (list, tuple, _sp.Tuple)):
        return {"genre": "tuple", "elements": [serialiser(e, profondeur + 1) for e in list(v)[:50]]}
    if isinstance(v, (set, frozenset, _sp.FiniteSet)) or v == _sp.S.EmptySet:
        return {"genre": "ensemble", "elements": [serialiser(e, profondeur + 1) for e in list(v)[:50]]}
    if isinstance(v, _fractions.Fraction):
        v = _sp.Rational(v.numerator, v.denominator)
    elif isinstance(v, (int, float, complex)):
        v = _sp.sympify(v)
    if not isinstance(v, _sp.Expr) or v.has(_AppliedUndef):
        return {"genre": "autre", "texte": str(v)[:300]}
    symboles = sorted(v.free_symbols, key=lambda s: s.name)
    if not symboles:
        return {"genre": "scalaire", "texte": str(v)[:300], "symboles": [], "valeurs": [_evaluer(v)]}
    valeurs = []
    for k in range(NB_POINTS):
        try:
            valeurs.append(_evaluer(v.subs({s: point(s.name, k) for s in symboles})))
        except Exception:
            valeurs.append(None)
    return {"genre": "scalaire", "texte": str(v)[:300], "symboles": [s.name for s in symboles], "valeurs": valeurs}
'''

HARNAIS = CODE_SERIALISATION + r'''
import builtins as _builtins
import io as _io
import json as _json
import re as _re
import sys as _sys
import sympy.parsing.sympy_parser as _parseur

_MARQUEUR = "@@RESULTAT_CAS@@"
_donnees = _json.loads(_sys.stdin.read())

# SymPy évalue les chaînes (sympify, S("..."), solve("...")) via parse_expr puis
# eval_expr : seules des chaînes sans parenthèses ni guillemets passent.
_SURE = _re.compile(r"[A-Za-z0-9_ ,:+\-*/^.]*")
_etat = {"autorise": False}
_parse_origine, _eval_origine = _parseur.parse_expr, _parseur.eval_expr


def _parse_garde(s, *args, **kwargs):
    if not isinstance(s, str) or len(s) > 200 or "__" in s or not _SURE.fullmatch(s):
        raise ValueError("chaine refusee par le bac a sable")
    _etat["autorise"] = True
    try:
        return _parse_origine(s, *args, **kwargs)
    finally:
        _etat["autorise"] = False


def _eval_garde(code, local_dict, global_dict):
    if not _etat["autorise"]:
        raise ValueError("evaluation de chaine refusee par le bac a sable")
    return _eval_origine(code, local_dict, global_dict)


_parseur.parse_expr, _parseur.eval_expr = _parse_garde, _eval_garde

_INTERDITS = {"open", "exec", "eval", "compile", "getattr", "setattr", "delattr", "globals", "locals", "vars",
              "dir", "input", "breakpoint", "help", "exit", "quit", "memoryview", "__import__", "type",
              "object", "super", "classmethod", "staticmethod", "property", "format", "chr", "bytes",
              "bytearray", "__build_class__", "__loader__", "__spec__"}
_import_origine = _builtins.__import__
_BLOQUES = set(_donnees.get("interdits", []))
_FILTRES = {}


def _filtrer(module):
    """Copie d'un module autorisé : noms publics seulement, sans sous-module ni nom interdit
    (fractions expose operator et sys ; `from sympy import *` exposerait sympy.utilities…)."""
    import types as _types
    copie = _types.ModuleType(module.__name__)
    publics = getattr(module, "__all__", None) or [n for n in dir(module) if not n.startswith("_")]
    gardes = []
    for nom in publics:
        if nom.startswith("_") or nom in _BLOQUES:
            continue
        try:
            valeur = getattr(module, nom)
        except AttributeError:
            continue
        if isinstance(valeur, _types.ModuleType):
            continue
        setattr(copie, nom, valeur)
        gardes.append(nom)
    copie.__all__ = gardes
    return copie


def _import_restreint(nom, globals=None, locals=None, fromlist=(), level=0):
    if level or nom not in ("sympy", "math", "fractions"):
        raise ImportError("import interdit : " + str(nom))
    if nom not in _FILTRES:
        _FILTRES[nom] = _filtrer(_import_origine(nom, globals, locals, fromlist, level))
    return _FILTRES[nom]


_b = {k: v for k, v in vars(_builtins).items() if k not in _INTERDITS}
_b["__import__"] = _import_restreint
_espace = {"__builtins__": _b, "__name__": "__programme__"}

_sortie = _io.StringIO()
_resultat = {"statut": "ok"}
_sys.stdout = _sortie
try:
    exec(compile(_donnees["code"], "<programme>", "exec"), _espace)
except BaseException as _exc:  # noqa: BLE001 - tout échec du programme est rapporté
    _resultat = {"statut": "erreur", "erreur": (type(_exc).__name__ + ": " + str(_exc))[:500]}
finally:
    _sys.stdout = _sys.__stdout__

if _resultat["statut"] == "ok":
    try:
        _resultat["valeur"] = serialiser(_espace.get("reponse"))
        _option = _espace.get("option")
        _resultat["option"] = _option if isinstance(_option, int) and not isinstance(_option, bool) else None
    except BaseException as _exc:  # noqa: BLE001
        _resultat = {"statut": "erreur", "erreur": ("serialisation : " + type(_exc).__name__ + ": " + str(_exc))[:500]}
_resultat["sortie"] = _sortie.getvalue()[:2000]
print(_MARQUEUR + _json.dumps(_resultat, ensure_ascii=True))
'''


@dataclass
class Resultat:
    statut: str  # "ok", "refuse", "erreur", "delai_depasse"
    raisons: list[str] = field(default_factory=list)
    valeur: dict | None = None
    option: int | None = None
    sortie: str = ""
    duree_s: float = 0.0

    def resume(self) -> dict:
        return {"statut": self.statut, "raisons": self.raisons, "valeur": self.valeur, "option": self.option,
                "duree_s": round(self.duree_s, 2)}


def _environnement_minimal() -> dict[str, str]:
    env = {}
    if os.name == "nt":  # sans SYSTEMROOT, Python ne démarre pas sous Windows
        for cle in ("SYSTEMROOT", "SystemRoot"):
            if os.environ.get(cle):
                env["SYSTEMROOT"] = os.environ[cle]
                break
    return env


def _limites_posix(delai: float):
    def appliquer():
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMOIRE_MAX, MEMOIRE_MAX))
        cpu = int(delai) + 2
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
    return appliquer


def _job_windows(processus: subprocess.Popen):
    """Place le processus dans un job object : mémoire limitée, pas d'enfant, tué à la fermeture."""
    import ctypes
    from ctypes import wintypes

    class IoCounters(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("r_ops", "w_ops", "o_ops", "r_bytes", "w_bytes", "o_bytes")]

    class LimitesBase(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class LimitesEtendues(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", LimitesBase), ("IoInfo", IoCounters),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = k32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = LimitesEtendues()
    # 0x100 mémoire par processus, 0x8 nombre de processus actifs, 0x2000 tuer à la fermeture
    info.BasicLimitInformation.LimitFlags = 0x100 | 0x8 | 0x2000
    # Le python.exe d'un venv Windows est un lanceur qui démarre l'interpréteur de base :
    # deux processus actifs au plus (lanceur + interpréteur), aucun autre.
    info.BasicLimitInformation.ActiveProcessLimit = 2 if sys.prefix != sys.base_prefix else 1
    info.ProcessMemoryLimit = MEMOIRE_MAX
    ok = k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
    ok = ok and k32.AssignProcessToJobObject(job, wintypes.HANDLE(int(processus._handle)))
    if not ok:
        k32.CloseHandle(job)
        return None
    return job


def executer(code: str, delai: float = DELAI_PAR_DEFAUT) -> Resultat:
    """Vérifie puis exécute `code` dans un sous-processus isolé ; ne lève pas d'exception."""
    violations = verifier_programme(code)
    if violations:
        return Resultat("refuse", violations)
    dossier = tempfile.mkdtemp(prefix="cas-")
    debut = time.time()
    job = None
    try:
        options: dict = {}
        if os.name == "nt":
            options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        else:
            options["preexec_fn"] = _limites_posix(delai)
        processus = subprocess.Popen(
            [sys.executable, "-I", "-c", HARNAIS], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, cwd=dossier, env=_environnement_minimal(), **options)
        if os.name == "nt":
            try:
                job = _job_windows(processus)
            except Exception:  # noqa: BLE001 - limite mémoire au mieux ; le délai reste la barrière
                job = None
        # Le programme ne commence qu'à la lecture de stdin : le job est en place avant.
        try:
            sortie, erreurs = processus.communicate(
                json.dumps({"code": code, "interdits": sorted(NOMS_INTERDITS)}).encode(), timeout=delai)
        except subprocess.TimeoutExpired:
            processus.kill()
            processus.communicate()
            return Resultat("delai_depasse", [f"délai de {delai:g} s dépassé"], duree_s=time.time() - debut)
        duree = time.time() - debut
        texte = sortie.decode("ascii", errors="replace")
        lignes = [ligne for ligne in texte.splitlines() if ligne.startswith(MARQUEUR)]
        if not lignes:
            message = erreurs.decode("utf-8", errors="replace").strip().splitlines()[-3:]
            return Resultat("erreur", ["le sous-processus n'a rien rendu"] + message, duree_s=duree)
        donnees = json.loads(lignes[-1][len(MARQUEUR):])
        if donnees.get("statut") != "ok":
            return Resultat("erreur", [donnees.get("erreur", "erreur inconnue")], sortie=donnees.get("sortie", ""),
                            duree_s=duree)
        return Resultat("ok", valeur=donnees.get("valeur"), option=donnees.get("option"),
                        sortie=donnees.get("sortie", ""), duree_s=duree)
    finally:
        if job:
            import ctypes
            ctypes.WinDLL("kernel32").CloseHandle(job)
        shutil.rmtree(dossier, ignore_errors=True)


def serialiseur_local():
    """Fonctions de CODE_SERIALISATION exécutées dans ce processus (code de confiance)."""
    espace: dict = {}
    exec(compile(CODE_SERIALISATION, "<serialisation>", "exec"), espace)  # noqa: S102 - code du module
    return espace
