"""Corrections détaillées par résolution indépendante (« à l'aveugle »).

Pour chaque question utilisable (ni copie d'une autre, ni dépendante d'une
question précédente), le modèle résout la question SANS voir la réponse stockée :
énoncé, contexte, propositions et figure seulement. Sa réponse finale est ensuite
comparée à la réponse stockée :

- « accord »    : même option, ou même valeur (calcul formel, tolérance de la question) ;
- « desaccord » : autre option ou autre valeur → la question remonte dans la file
                  de validation ;
- « incertain » : réponse non comparable, ou modèle peu sûr de lui.

La correction n'est montrée aux élèves qu'en cas d'accord. C'est la même famille
de modèles que l'extraction : on mesure un accord, pas une exactitude.

Appels en lots (-50 %), en cache (data/extraction/cache_solutions) et journalisés
dans data/extraction/journal.jsonl comme l'extraction. Résultat :
data/solutions/solutions.json (lu par `manage.py importer_questions`).

Depuis la racine du dépôt :
    python pipeline/rediger_solutions.py --plan                       # nombre de questions, coût estimé
    python pipeline/rediger_solutions.py --lot soumettre --pilote 50 --budget 3
    python pipeline/rediger_solutions.py --lot soumettre --budget 45
    python pipeline/rediger_solutions.py --lot recuperer               # range les lots terminés
    python pipeline/rediger_solutions.py --bilan                       # compare et écrit solutions.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extraire import lire_json  # noqa: E402
from fournisseurs import charger_env  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "data" / "questions"
FIGURES = ROOT / "data" / "figures"
ANALYSE = ROOT / "data" / "embeddings" / "analyse.json"
TRAVAIL = ROOT / "data" / "extraction"
CACHE = TRAVAIL / "cache_solutions"
LOTS = TRAVAIL / "lots_solutions"
SORTIE = ROOT / "data" / "solutions" / "solutions.json"

MODELE = "claude-opus-5-5"
MAX_TOKENS = 16000
SORTIE_ESTIMEE = 1000  # jetons par question : 776 en moyenne sur le pilote de 50 (Opus 5.5, effort medium)
CONFIANCE_MIN = 0.6
TAILLE_MAX_LOT = 80 * 1024 * 1024

CONSIGNE = """Tu es professeur de mathématiques et de physique-chimie et tu prépares des élèves \
de 2e année du baccalauréat marocain (sciences mathématiques, sciences physiques) aux concours \
d'entrée des écoles d'ingénieurs ENSA et ENSAM.

On te donne UNE question de concours : énoncé, éventuel contexte commun, propositions s'il \
s'agit d'un QCM, et parfois la figure de l'énoncé. Tu ne connais pas la réponse officielle. \
Résous la question toi-même, soigneusement, puis rédige la correction pour un élève.

Correction (champ "solution") :
- en français, 3 à 8 étapes courtes, du raisonnement au résultat ; chaque calcul est justifié
  (formule utilisée, propriété, loi physique) ;
- mathématiques en LaTeX entre $...$ (en ligne) ou $$...$$ (bloc) ; pas de HTML ;
- les unités dans les applications numériques ;
- pour un QCM : désigne les propositions par leur lettre (A, B, C…), jamais par leur indice ;
  termine par la lettre de l'option retenue ; une ligne pour écarter les autres options si
  c'est instructif (piège classique, erreur de signe, unité) ;
- si aucune option ne convient, ou si l'énoncé est ambigu ou incomplet, dis-le simplement.

Réponds UNIQUEMENT par un objet JSON, sans texte autour :
{"solution": "…", "option": <indice de l'option retenue, en partant de 0, ou null>,
 "reponse": "<réponse finale en LaTeX, sans $>", "valeur_numerique": <nombre ou null>,
 "confiance": <entre 0 et 1 : ta certitude que la réponse finale est juste>}
Dans les chaînes JSON, les retours à la ligne s'écrivent \\n et les antislashs LaTeX \\\\."""


# ================================================================= sélection
def charger_questions() -> list[dict]:
    copies = set()
    if ANALYSE.exists():
        copies = {d["b"] for d in json.loads(ANALYSE.read_text(encoding="utf-8")).get("doublons", [])}
    questions = []
    for fichier in sorted(QUESTIONS.rglob("*.json")):
        for q in json.loads(fichier.read_text(encoding="utf-8")).get("questions", []):
            if q.get("depend_de") or q["id"] in copies or q.get("statut") == "rejete":
                continue
            questions.append(q)
    return questions


def pilote(questions: list[dict], n: int) -> list[dict]:
    """Échantillon stratifié et reproductible : matière x type x figure."""
    strates: dict[tuple, list] = {}
    for q in questions:
        strates.setdefault((q["matiere"], q.get("type") or "qcm", bool(q.get("figure"))), []).append(q)
    rng = random.Random(30)
    choix: list[dict] = []
    for cle in sorted(strates):
        groupe = strates[cle]
        k = max(1, round(n * len(groupe) / len(questions)))
        choix += rng.sample(groupe, min(k, len(groupe)))
    return choix[:n]


# ================================================================= requêtes
def image_figure(q: dict) -> Path | None:
    fig = q.get("figure") or {}
    if fig.get("fichier") and (FIGURES / fig["fichier"]).is_file():
        return FIGURES / fig["fichier"]
    return None


def demande(q: dict) -> str:
    lignes = [f"Concours {q['concours']} {q.get('annee') or ''}, {q['matiere']}."]
    if q.get("contexte"):
        lignes += ["", "Contexte commun :", q["contexte"]]
    lignes += ["", "Question :", q["enonce"]]
    if q.get("type") == "qcm" and q.get("options"):
        lignes += ["", "Propositions (lettre, indice pour le champ option : texte) :"]
        lignes += [f"{chr(65 + i)} ({i}) : {o}" for i, o in enumerate(q["options"])]
    else:
        lignes += ["", "Question à réponse courte : donne la valeur ou l'expression exacte."]
        if q.get("unite"):
            lignes.append(f"Unité attendue : {q['unite']}")
    fig = q.get("figure") or {}
    if fig.get("description"):
        lignes += ["", f"Description de la figure : {fig['description']}"]
    return "\n".join(lignes)


def contenu(q: dict) -> list[dict]:
    import base64

    blocs: list[dict] = []
    image = image_figure(q)
    if image:
        blocs.append({"type": "text", "text": "Figure de l'énoncé :"})
        blocs.append({"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                  "data": base64.standard_b64encode(image.read_bytes()).decode()}})
    blocs.append({"type": "text", "text": demande(q)})
    return blocs


def fichier_cache(q: dict) -> Path:
    image = image_figure(q)
    h = hashlib.sha256()
    for part in (MODELE, CONSIGNE, demande(q)):
        h.update(part.encode("utf-8"))
    if image:
        h.update(image.read_bytes())
    return CACHE / f"{q['id']}-{h.hexdigest()[:12]}.json"


def parametres(q: dict) -> dict:
    return {
        "model": MODELE,
        "max_tokens": MAX_TOKENS,
        "system": [{"type": "text", "text": CONSIGNE, "cache_control": {"type": "ephemeral"}}],
        "output_config": {"effort": "medium"},
        "messages": [{"role": "user", "content": contenu(q)}],
    }


def estimation(nb: int, nb_figures: int) -> float:
    """Coût probable en lot (-50 %) : entrée ~700 jetons + ~900 par figure, sortie SORTIE_ESTIMEE."""
    from fournisseur_claude import PRIX, REMISE_LOT

    entree, sortie, _ = PRIX[MODELE]
    jetons_entree = nb * 700 + nb_figures * 900 + 1500
    return (jetons_entree * entree + nb * SORTIE_ESTIMEE * sortie) / 1e6 * REMISE_LOT


# ================================================================= lecture tolérante
# Le modèle oublie parfois de doubler l'antislash du LaTeX dans le JSON : « \frac » devient
# alors un saut de page suivi de « rac », « \sqrt » une séquence invalide. On double les
# antislashs invalides, puis on remet les commandes LaTeX qui ont été lues comme des
# caractères de contrôle (\f, \b, \t, \r, et \n devant neq, nabla, nu…).
NEWLINE_LATEX = re.compile(r"\n(?=(?:eq|abla|u|ot|ewline|exists|i|leq|geq|parallel|ormalsize)\b)")


def restaurer_latex(v):
    """Remet les commandes LaTeX lues comme caractères de contrôle, à toute profondeur."""
    if isinstance(v, str):
        v = v.replace("\x0c", "\\f").replace("\x08", "\\b").replace("\t", "\\t").replace("\r", "\\r")
        return NEWLINE_LATEX.sub(r"\\n", v)
    if isinstance(v, dict):
        return {k: restaurer_latex(x) for k, x in v.items()}
    if isinstance(v, list):
        return [restaurer_latex(x) for x in v]
    return v


def lire_json_souple(texte: str, ancre: str = "solution") -> dict:
    try:
        return lire_json(texte)
    except ValueError:
        pass
    # Texte libre avant le JSON (le modèle rédige parfois la correction, puis le bloc ```json) :
    # on garde le dernier bloc qui commence par la clé `ancre`.
    blocs = list(re.finditer(r'\{\s*"' + re.escape(ancre) + '"', texte))
    debut = blocs[-1].start() if blocs else -1
    if debut > 0:
        fin = texte.rfind("}")
        try:
            return lire_json(texte[debut:fin + 1])
        except ValueError:
            texte = texte[debut:fin + 1]
    repare = re.sub(r'\\(?![\\"/bfnrtu])', r"\\\\", texte)
    repare = re.sub(r"\\u(?![0-9a-fA-F]{4})", r"\\\\u", repare)
    return restaurer_latex(lire_json(repare))


# ================================================================= lots
# Les trois fonctions servent aussi à d'autres étapes (diagnostiquer_distracteurs.py) : chaque
# argument nommé laissé à None prend la valeur de cette étape-ci, lue au moment de l'appel.
def soumettre(questions: list[dict], budget: float, *, modele: str | None = None, lots: Path | None = None,
              fichier=None, params=None, estimer=None, prefixe: str = "s", client=None) -> None:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    from fournisseur_claude import Claude

    modele = modele or MODELE
    lots = lots or LOTS
    fichier = fichier or fichier_cache
    params_de = params or parametres
    estimer = estimer or (lambda qs: estimation(len(qs), sum(1 for q in qs if image_figure(q))))
    en_vol = set()
    for info in (json.loads(p.read_text(encoding="utf-8")) for p in lots.glob("*.json")) if lots.exists() else []:
        if not info.get("recupere"):
            en_vol |= {r["fichier"] for r in info["requetes"].values()}
    a_faire = [q for q in questions if not fichier(q).exists() and fichier(q).name not in en_vol]
    if not a_faire:
        print("rien à envoyer : tout est en cache ou déjà dans un lot en cours")
        return
    prevu = estimer(a_faire)
    print(f"{len(a_faire)} question(s) à traiter, coût estimé {prevu:.2f} $ (budget {budget:.2f} $)")
    if prevu > budget:
        sys.exit("estimation au-dessus du budget : rien n'est envoyé (--budget pour l'augmenter)")

    client = client or Claude(modele).client
    lots.mkdir(parents=True, exist_ok=True)
    paquet: list[tuple[str, dict, dict]] = []
    taille = 0

    def envoyer() -> None:
        nonlocal paquet, taille
        if not paquet:
            return
        lot = client.messages.batches.create(requests=[
            Request(custom_id=cid, params=MessageCreateParamsNonStreaming(**params)) for cid, params, _ in paquet])
        info = {"lot": lot.id, "date": datetime.now(timezone.utc).isoformat(), "modele": modele,
                "requetes": {cid: meta for cid, _, meta in paquet}}
        (lots / f"{lot.id}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"lot {lot.id} : {len(paquet)} requête(s) envoyée(s)")
        paquet, taille = [], 0

    for n, q in enumerate(a_faire):
        params = params_de(q)
        poids = len(json.dumps(params))
        if taille + poids > TAILLE_MAX_LOT:
            envoyer()
        paquet.append((f"{prefixe}{n:05d}", params, {"cle": q["id"], "fichier": fichier(q).name,
                                                    "figure": bool(image_figure(q))}))
        taille += poids
    envoyer()


def recuperer(*, modele: str | None = None, lots: Path | None = None, cache: Path | None = None,
              etape: str = "solution", lire=None, client=None) -> None:
    from fournisseur_claude import Claude

    modele = modele or MODELE
    lots = lots or LOTS
    cache = cache or CACHE
    lire = lire or lire_json_souple
    f = Claude(modele, client=client)
    cache.mkdir(parents=True, exist_ok=True)
    for chemin in sorted(lots.glob("*.json")) if lots.exists() else []:
        info = json.loads(chemin.read_text(encoding="utf-8"))
        if info.get("recupere"):
            continue
        etat = f.etat_lot(info["lot"])
        if etat.processing_status != "ended":
            c = etat.request_counts
            print(f"lot {info['lot']} : en cours ({c.processing} en traitement, {c.succeeded} terminées)")
            continue
        ranges = rates = 0
        depense = 0.0
        with (TRAVAIL / "journal.jsonl").open("a", encoding="utf-8") as journal:
            for cid, appel, erreur in f.resultats_lot(info["lot"]):
                req = info["requetes"].get(cid)
                if req is None:
                    continue
                if appel is None:
                    print(f"  {req['cle']} : {erreur}")
                    rates += 1
                    continue
                depense += appel.cout or 0
                journal.write(json.dumps({
                    "date": datetime.now(timezone.utc).isoformat(), "tache": req["cle"], "etape": etape,
                    "fournisseur": "claude", "modele": appel.modele_reel or info.get("modele") or modele,
                    "images": int(req.get("figure", False)), "jetons_entree": appel.jetons_entree,
                    "jetons_sortie": appel.jetons_sortie, "cache_lu": appel.cache_lu,
                    "cache_ecrit": appel.cache_ecrit, "cout_usd": round(appel.cout or 0, 5),
                    "duree_s": 0.0, "lot": info["lot"],
                }) + "\n")
                if appel.tronque:
                    print(f"  {req['cle']} : réponse tronquée")
                    rates += 1
                    continue
                try:
                    resultat = lire(appel.texte)
                except ValueError:
                    print(f"  {req['cle']} : JSON illisible")
                    rates += 1
                    continue
                resultat["_jetons_sortie"] = appel.jetons_sortie
                (cache / req["fichier"]).write_text(json.dumps(resultat, ensure_ascii=False, indent=1),
                                                    encoding="utf-8")
                ranges += 1
        info.update(recupere=True, cout_usd=round(depense, 4), ranges=ranges, rates=rates)
        chemin.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"lot {info['lot']} : {ranges} réponse(s) en cache, {rates} ratée(s), coût réel {depense:.2f} $")


def reparer(*, modele: str | None = None, lots: Path | None = None, cache: Path | None = None,
            lire=None, client=None) -> None:
    """Relit les résultats des lots déjà récupérés pour les réponses restées illisibles (sans nouvel appel)."""
    from fournisseur_claude import Claude

    lots = lots or LOTS
    cache = cache or CACHE
    lire = lire or lire_json_souple
    f = Claude(modele or MODELE, client=client)
    for chemin in sorted(lots.glob("*.json")) if lots.exists() else []:
        info = json.loads(chemin.read_text(encoding="utf-8"))
        manquantes = {cid for cid, r in info["requetes"].items() if not (cache / r["fichier"]).exists()}
        if not info.get("recupere") or not manquantes:
            continue
        reparees = 0
        for cid, appel, _ in f.resultats_lot(info["lot"]):
            if cid not in manquantes or appel is None or appel.tronque:
                continue
            try:
                resultat = lire(appel.texte)
            except ValueError:
                print(f"  {info['requetes'][cid]['cle']} : toujours illisible")
                continue
            resultat["_jetons_sortie"] = appel.jetons_sortie
            (cache / info["requetes"][cid]["fichier"]).write_text(json.dumps(resultat, ensure_ascii=False, indent=1),
                                                                  encoding="utf-8")
            reparees += 1
        print(f"lot {info['lot']} : {reparees} réponse(s) réparée(s) sur {len(manquantes)} manquante(s)")


# ================================================================= juge d'équivalence
# Réponses courtes que le calcul formel ne sait pas comparer (intervalles, ensembles, phrases) :
# un petit modèle dit seulement si les deux réponses finales disent la même chose. Il ne
# résout rien et ne voit pas la correction ; son verdict est noté comme tel.
JUGE = "claude-haiku-5-5"
CACHE_JUGE = TRAVAIL / "cache_juge"
CONSIGNE_JUGE = """On te donne l'énoncé d'une question de concours et deux réponses finales \
(LaTeX). Dis seulement si elles expriment le même résultat mathématique ou physique \
(mêmes valeurs, même ensemble, même expression à une écriture près ; une réponse peut \
contenir une justification en plus). Ne résous pas la question.
Réponds uniquement par un objet JSON : {"verdict": "equivalentes" | "differentes" | "indecidable"}"""
NON_COMPARABLE = "réponse non comparable automatiquement"


def demande_juge(q: dict, trouvee: str) -> str:
    return f"Énoncé :\n{q['enonce']}\n\nRéponse A :\n{q.get('reponse') or ''}\n\nRéponse B :\n{trouvee}"


def fichier_juge(q: dict, trouvee: str) -> Path:
    h = hashlib.sha256("\n".join([JUGE, CONSIGNE_JUGE, demande_juge(q, trouvee)]).encode("utf-8"))
    return CACHE_JUGE / f"{q['id']}-{h.hexdigest()[:12]}.json"


def juger(questions: list[dict], budget: float) -> None:
    """Appels synchrones à Haiku (quelques dixièmes de centime chacun), en cache."""
    import anthropic

    from fournisseur_claude import cout

    client = anthropic.Anthropic()
    CACHE_JUGE.mkdir(parents=True, exist_ok=True)
    depense, faits = 0.0, 0
    with (TRAVAIL / "journal.jsonl").open("a", encoding="utf-8") as journal:
        for q in questions:
            chemin = fichier_cache(q)
            if q.get("type") != "reponse_courte" or not chemin.exists():
                continue
            r = json.loads(chemin.read_text(encoding="utf-8"))
            if comparer_reponse_courte(q, r)[1] != NON_COMPARABLE or not r.get("reponse"):
                continue
            cible = fichier_juge(q, r["reponse"])
            if cible.exists():
                continue
            if depense >= budget:
                print(f"budget atteint ({depense:.3f} $)")
                break
            m = client.messages.create(
                model=JUGE, max_tokens=200, thinking={"type": "disabled"},
                system=[{"type": "text", "text": CONSIGNE_JUGE, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": demande_juge(q, r["reponse"])}])
            texte = "".join(b.text for b in m.content if b.type == "text")
            montant = cout(m.model, m.usage)
            depense += montant
            journal.write(json.dumps({
                "date": datetime.now(timezone.utc).isoformat(), "tache": q["id"], "etape": "juge_equivalence",
                "fournisseur": "claude", "modele": m.model, "images": 0, "jetons_entree": m.usage.input_tokens,
                "jetons_sortie": m.usage.output_tokens, "cout_usd": round(montant, 6), "duree_s": 0.0, "lot": None,
            }) + "\n")
            try:
                verdict = lire_json(texte).get("verdict", "indecidable")
            except ValueError:
                verdict = "indecidable"
            cible.write_text(json.dumps({"verdict": verdict}), encoding="utf-8")
            faits += 1
    print(f"{faits} jugement(s), {depense:.3f} $")


# ================================================================= comparaison
def comparer(q: dict, r: dict) -> tuple[str, str, str]:
    """(verification, raison, réponse trouvée en clair)."""
    confiance = r.get("confiance")
    confiance = float(confiance) if isinstance(confiance, (int, float)) else 0.0
    if q.get("type") == "qcm":
        option = r.get("option")
        options = q.get("options") or []
        if not isinstance(option, int) or not 0 <= option < len(options):
            return "incertain", "aucune option retenue", r.get("reponse") or ""
        trouvee = f"option {chr(65 + option)} : {options[option]}"
        if option != q.get("bonne_reponse"):
            return "desaccord", f"option {chr(65 + option)} au lieu de {chr(65 + (q.get('bonne_reponse') or 0))}", trouvee
        if confiance < CONFIANCE_MIN:
            return "incertain", f"même option, confiance {confiance:.2f}", trouvee
        return "accord", "même option", trouvee

    trouvee = r.get("reponse") or ""
    verdict, raison = comparer_reponse_courte(q, r)
    if verdict is None and raison == NON_COMPARABLE and trouvee and fichier_juge(q, trouvee).exists():
        juge = json.loads(fichier_juge(q, trouvee).read_text(encoding="utf-8")).get("verdict")
        if juge == "equivalentes":
            verdict, raison = True, f"même réponse (jugée équivalente par {JUGE})"
        elif juge == "differentes":
            # Signal faible : sur un échantillon relu, les verdicts « différentes » étaient des
            # expressions équivalentes après développement. On ne crée pas de désaccord.
            raison = f"jugée différente par {JUGE}, à relire"
    if verdict is None:
        return "incertain", raison, trouvee
    if not verdict:
        return "desaccord", raison, trouvee
    if confiance < CONFIANCE_MIN:
        return "incertain", f"même valeur, confiance {confiance:.2f}", trouvee
    return "accord", raison, trouvee


def comparer_reponse_courte(q: dict, r: dict) -> tuple[bool | None, str]:
    import verifier_cas as cas

    if r.get("reponse"):
        try:
            texte = str(r["reponse"]).strip()
            texte = texte if "$" in texte else f"${texte}$"  # les réponses stockées sont entre $…$
            valeur = cas.serialiser_sure(cas.valeur_texte(texte))
            res = cas.comparer_a_la_question(q, valeur, None)
            if res["statut"] == "verifie":
                return True, "même valeur (calcul formel)"
            if res["statut"] == "desaccord":
                return False, f"autre valeur ({res.get('raison')})"
        except Exception:  # noqa: BLE001 — réponse non analysable : on tente la valeur numérique
            pass
    v, attendue = r.get("valeur_numerique"), q.get("reponse_numerique")
    if isinstance(v, (int, float)) and isinstance(attendue, (int, float)) and math.isfinite(v):
        tol = cas.tolerance(q)
        if abs(v - attendue) <= max(tol * abs(attendue), 1e-12):
            return True, "même valeur numérique"
        return False, f"valeur numérique {v:g} au lieu de {attendue:g}"
    return None, "réponse non comparable automatiquement"


def bilan(questions: list[dict]) -> None:
    resultats, compte, jetons = {}, Counter(), []
    for q in questions:
        chemin = fichier_cache(q)
        if not chemin.exists():
            continue
        r = json.loads(chemin.read_text(encoding="utf-8"))
        verification, raison, trouvee = comparer(q, r)
        compte[(q["matiere"], q.get("type") or "qcm", verification)] += 1
        jetons.append(r.get("_jetons_sortie") or 0)
        resultats[q["id"]] = {"solution": r.get("solution") or "", "reponse_trouvee": trouvee,
                              "verification": verification, "raison": raison,
                              "confiance": r.get("confiance"), "modele": MODELE}
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    totaux = Counter(v["verification"] for v in resultats.values())
    SORTIE.write_text(json.dumps({
        "modele": MODELE, "date": datetime.now(timezone.utc).isoformat(),
        "bilan": {"questions": len(resultats), **totaux,
                  "jetons_sortie_moyens": round(sum(jetons) / max(len(jetons), 1))},
        "solutions": resultats,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(resultats)} solution(s) sur {len(questions)} questions : {dict(totaux)}")
    print(f"jetons de sortie moyens : {sum(jetons) / max(len(jetons), 1):.0f}")
    for (matiere, type_, verif), n in sorted(compte.items()):
        print(f"  {matiere:14} {type_:15} {verif:10} {n}")
    print(f"écrit dans {SORTIE.relative_to(ROOT)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--lot", choices=["soumettre", "recuperer"])
    ap.add_argument("--bilan", action="store_true")
    ap.add_argument("--reparer", action="store_true", help="relire les réponses illisibles des lots récupérés")
    ap.add_argument("--juger", action="store_true",
                    help="réponses courtes non comparables : verdict d'équivalence par Claude Haiku")
    ap.add_argument("--pilote", type=int, help="ne traiter qu'un échantillon stratifié de N questions")
    ap.add_argument("--budget", type=float, default=5.0, help="plafond en dollars pour cet envoi")
    args = ap.parse_args()
    charger_env()

    questions = charger_questions()
    if args.pilote:
        questions = pilote(questions, args.pilote)
    if args.plan or not (args.lot or args.bilan):
        figures = sum(1 for q in questions if image_figure(q))
        faites = sum(1 for q in questions if fichier_cache(q).exists())
        print(f"{len(questions)} question(s) (dont {figures} avec figure), {faites} déjà en cache")
        print(f"coût estimé du reste en lot : {estimation(len(questions) - faites, figures):.2f} $")
    if args.lot == "soumettre":
        soumettre(questions, args.budget)
    elif args.lot == "recuperer":
        recuperer()
    if args.reparer:
        reparer()
    if args.juger:
        juger(questions, args.budget)
    if args.bilan:
        bilan(questions)


if __name__ == "__main__":
    main()
