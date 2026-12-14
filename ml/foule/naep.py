"""Items NAEP (mathématiques, QCM) avec leur taux de réussite réel : jeu de contrôle de la foule.

Référence : Acquaye et al. (2026), « Take Out Your Calculators: Estimating the Real Difficulty
of Question Items with LLM Student Simulations », arXiv 2601.09953. Leur dépôt ne publie que
les identifiants des 631 items (grades 4, 8 et 12) ; l'énoncé, la clé et le pourcentage de
réussite national se lisent sur le NAEP Questions Tool (données publiques du NCES).

Une requête à la fois, avec une pause, et tout est mis en cache sur disque : relancer ne
redemande rien au site. Les données restent dans data/externes/ (hors dépôt).

    python -m ml.foule.naep --grade 12          # télécharge puis écrit items_g12.json
    python -m ml.foule.naep --grade 12 --bilan  # relit le cache seulement
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import time
from collections import Counter
from pathlib import Path

import requests
from bs4 import BeautifulSoup, NavigableString, Tag

RACINE = Path(__file__).resolve().parents[2]
DOSSIER = RACINE / "data" / "externes" / "naep"
IDS = DOSSIER / "ids_acquaye2026.csv"
CACHE = DOSSIER / "cache"
API = "https://www.nationsreportcard.gov/nqt/api"
PAUSE = 0.5  # secondes entre deux requêtes
ENTETES = {"User-Agent": "research-script/1.0", "Accept": "application/json"}


def identifiants(grade: int) -> list[tuple[int, str]]:
    """(itemTableID, questionID) des items du grade demandé, d'après la liste de l'article."""
    lignes = csv.DictReader(IDS.open(encoding="utf-8-sig", newline=""))
    motif = re.compile(rf"^\d{{4}}-{grade}M\d+")
    return [(int(l["itemTableID"]), l["questionID"]) for l in lignes if motif.match(l["questionID"])]


def _lire(nom: str, table_id: int, appel) -> dict | str:
    """Réponse du site pour un item, depuis le cache si elle y est."""
    chemin = CACHE / f"{table_id}_{nom}.json"
    if chemin.exists():
        return json.loads(chemin.read_text(encoding="utf-8"))
    reponse = appel()
    reponse.raise_for_status()
    reponse.encoding = "utf-8"
    try:
        donnees = reponse.json()
    except ValueError:
        donnees = reponse.text
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees, ensure_ascii=False), encoding="utf-8")
    time.sleep(PAUSE)
    return donnees


def telecharger(table_id: int, session: requests.Session) -> dict:
    item = _lire("item", table_id, lambda: session.get(
        f"{API}/queryresults/GetItem", params={"tableID": table_id}, headers=ENTETES, timeout=30))
    cle = _lire("cle", table_id, lambda: session.get(
        f"{API}/queryresults/GetItemScoreGuide", params={"tableID": table_id}, headers=ENTETES, timeout=30))
    perf = _lire("perf", table_id, lambda: session.post(
        f"{API}/queryresults/GetItemPerformanceData", headers=ENTETES, timeout=30,
        json={"itemTableID": table_id, "ndeSystemId": "1", "subjectCode": "MAT", "jurisdictionsSelected": "NT",
              "output": 0, "showStandardError": False, "statistics": ["MN", "RP"], "variablesSelected": "TOTAL"}))
    return {"item": item, "cle": cle, "perf": perf}


# --------------------------------------------------------------------------
# MathML et HTML -> texte lisible par un modèle de langue
# --------------------------------------------------------------------------
def _enfants(noeud: Tag) -> list[Tag]:
    return [c for c in noeud.children if isinstance(c, Tag)]


def mathml(noeud: Tag | NavigableString) -> str:
    """Rend un fragment MathML en texte linéaire : fractions (a)/(b), puissances a^(b), racines sqrt(a)."""
    if isinstance(noeud, NavigableString):
        return str(noeud).strip()
    nom = noeud.name.split(":")[-1].lower()
    e = _enfants(noeud)

    def groupe(x: Tag) -> str:
        t = mathml(x)
        return t if re.fullmatch(r"[\w.,]+", t) else f"({t})"

    if nom == "mfrac" and len(e) == 2:
        return f"{groupe(e[0])}/{groupe(e[1])}"
    if nom == "msup" and len(e) == 2:
        return f"{groupe(e[0])}^{groupe(e[1])}"
    if nom == "msub" and len(e) == 2:
        return f"{mathml(e[0])}_{groupe(e[1])}"
    if nom == "msubsup" and len(e) == 3:
        return f"{mathml(e[0])}_{groupe(e[1])}^{groupe(e[2])}"
    if nom == "msqrt":
        return "sqrt(" + " ".join(mathml(c) for c in noeud.children).strip() + ")"
    if nom == "mroot" and len(e) == 2:
        return f"root[{mathml(e[1])}]({mathml(e[0])})"
    if nom == "mfenced":
        ouvre, ferme = noeud.get("open", "("), noeud.get("close", ")")
        return ouvre + ", ".join(mathml(c) for c in e) + ferme
    if nom == "mtr":
        return " | ".join(mathml(c) for c in e)
    if nom == "mtable":
        return "[" + " ; ".join(mathml(c) for c in e) + "]"
    if nom in ("mn", "mi", "mo", "mtext", "ms"):
        return noeud.get_text().strip()
    morceaux = [mathml(c) for c in noeud.children]
    return " ".join(m for m in morceaux if m)


def texte(noeud: Tag | NavigableString) -> str:
    """Texte d'un fragment HTML, les formules MathML étant linéarisées."""
    if isinstance(noeud, NavigableString):
        return str(noeud)
    nom = noeud.name.lower()
    if nom == "math":
        return " " + mathml(noeud) + " "
    if nom in ("img", "object", "svg"):
        return " [IMAGE] "
    if nom == "br":
        return "\n"
    interieur = "".join(texte(c) for c in noeud.children)
    if nom in ("p", "div", "li", "tr"):
        return interieur + "\n"
    if nom in ("td", "th"):
        return interieur + " | "
    return interieur


def propre(t: str) -> str:
    t = re.sub(r"[ \t\xa0]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    return re.sub(r"\n{2,}", "\n", t).strip()


LETTRES = "ABCDEFGH"


def analyser(table_id: int, question_id: str, brut: dict) -> dict:
    """Item au format commun de ml.foule, avec le taux de réussite national et les raisons d'exclusion."""
    item = brut["item"]
    html = item.get("itemHTML") or ""
    soupe = BeautifulSoup(html, "lxml")
    exclusions = []
    if soupe.find(["img", "object", "svg"]) or "<img" in html.lower():
        exclusions.append("image")

    bloc_options = soupe.find(class_="distractors")
    options = []
    if bloc_options is not None:
        for div in bloc_options.find_all("div", recursive=False):
            t = propre(texte(div))
            m = re.match(r"^([A-H])\.\s*(.*)$", t, flags=re.S)
            if m:
                options.append((m.group(1), m.group(2).strip()))
        bloc_options.extract()
    enonce = propre(texte(soupe.find(class_="question") or soupe))
    if len(options) < 2:
        exclusions.append("options illisibles")
    if any(not o for _, o in options):
        exclusions.append("option vide")

    m = re.search(r"correct answer is:\s*<div>\s*([A-H])\.", brut["cle"] if isinstance(brut["cle"], str) else "", re.I)
    bonne = m.group(1) if m else None

    repartition, taux = {}, None
    resultat = (brut["perf"] or {}).get("result") or {} if isinstance(brut["perf"], dict) else {}
    for serie in resultat.get("series") or []:
        for point in serie.get("dataPoints") or []:
            etiquette = str(point.get("AxisLabel", "")).strip()
            valeur = (point.get("YValues") or [None])[0]
            if valeur is None:
                continue
            if etiquette.endswith("*"):
                lettre = etiquette.rstrip("* ").strip()
                taux = float(valeur) / 100
                bonne = bonne or lettre
                repartition[lettre] = float(valeur) / 100
            else:
                repartition[etiquette] = float(valeur) / 100
    if taux is None:
        exclusions.append("pas de taux de réussite")
    if bonne is None or bonne not in [l for l, _ in options]:
        exclusions.append("clé introuvable")

    titre2 = item.get("titleLine2") or ""
    titre1 = item.get("titleLine1") or ""
    champ = lambda motif, t: (re.search(motif, t) or [None, ""])[1].strip()
    return {
        "banque": "naep", "id": str(table_id), "question_id": question_id, "langue": "en", "format": "qcm",
        "grade": int(champ(r"Grade:\s*(\d+)", titre1) or 0), "annee": int(champ(r"Year:\s*(\d+)", titre1) or 0),
        "domaine": champ(r"Content Classifications:\s*([^,]+)", titre2),
        "difficulte_naep": champ(r"Difficulty:\s*(\w+)", titre2),
        "calculatrice": champ(r"Calculator:\s*(\w+)", titre2),
        "enonce": enonce, "contexte": "", "options": [o for _, o in options],
        "bonne_option": [l for l, _ in options].index(bonne) if bonne in [l for l, _ in options] else None,
        "chance": 1 / len(options) if options else None,
        "taux_reel": taux, "repartition_reelle": repartition, "exclusions": exclusions,
    }


def construire(grade: int, telechargement: bool = True) -> list[dict]:
    session = requests.Session()
    items = []
    ids = identifiants(grade)
    for n, (table_id, question_id) in enumerate(ids, start=1):
        complet = all((CACHE / f"{table_id}_{nom}.json").exists() for nom in ("item", "cle", "perf"))
        if not complet and not telechargement:
            continue
        try:
            brut = telecharger(table_id, session)
        except requests.RequestException as exc:
            print(f"  {question_id} : échec ({exc})")
            continue
        items.append(analyser(table_id, question_id, brut))
        if n % 20 == 0:
            print(f"  {n}/{len(ids)}")
    return items


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--grade", type=int, default=12, choices=(4, 8, 12))
    p.add_argument("--bilan", action="store_true", help="ne rien télécharger, relire le cache")
    a = p.parse_args()
    items = construire(a.grade, telechargement=not a.bilan)
    sortie = DOSSIER / f"items_g{a.grade}.json"
    sortie.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    utilisables = [it for it in items if not it["exclusions"]]
    raisons = Counter(r for it in items for r in it["exclusions"])
    print(f"grade {a.grade} : {len(items)} items lus, {len(utilisables)} utilisables (texte seul, clé et taux connus)")
    print("  exclusions :", dict(raisons))
    if utilisables:
        taux = sorted(it["taux_reel"] for it in utilisables)
        print(f"  taux de réussite réel : min {taux[0]:.2f}, médiane {taux[len(taux) // 2]:.2f}, max {taux[-1]:.2f}")
        print("  difficulté NAEP :", dict(Counter(it["difficulte_naep"] for it in utilisables)))
    print("→", sortie)


if __name__ == "__main__":
    main()
