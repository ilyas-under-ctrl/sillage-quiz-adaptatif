"""Construit la liste des tâches d'extraction (data/manifest/taches_extraction.json).

Une tâche correspond à une session de concours : les pages du sujet, les pages
des corrigés publiés et les fichiers de questions attendus en sortie. Le
regroupement a été décidé à la main, à partir des noms de fichiers et d'une
planche de contact des premières pages (voir docs/pipeline.md).

Usage : python pipeline/construire_taches.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "data" / "pages"
SORTIE = ROOT / "data" / "manifest" / "taches_extraction.json"


def pages(*noms: str) -> list[str]:
    """Pages rendues des fichiers sources donnés, dans l'ordre."""
    out: list[str] = []
    for nom in noms:
        out += sorted(p.relative_to(ROOT).as_posix() for p in (PAGES / nom).glob("p*.png"))
    return out


def photos(prefixe: str) -> list[str]:
    """Noms des photos d'un sujet (ex. ensa-2021-image-*), triées."""
    return sorted(p.name for p in PAGES.glob(f"{prefixe}-image-*"))


TACHES: list[dict] = []


def fichier_source(nom: str) -> str:
    """Nom du fichier d'origine dans data/raw (le dossier de pages porte son nom sans extension)."""
    for dossier in (ROOT / "data" / "raw").iterdir():
        for candidat in dossier.glob(f"{nom}.*"):
            if candidat.suffix.lower() != ".csv":
                return candidat.name
    return nom


def tache(id_: str, concours: str, annee: int | None, sujets: list[str], corriges: list[str],
          sorties: list[str], notes: str) -> None:
    corriges = [c for c in corriges if (PAGES / c).exists()]
    liste = pages(*sujets) + pages(*corriges)
    TACHES.append({
        "id": id_, "concours": concours, "annee": annee,
        "pages": pages(*sujets), "corriges": pages(*corriges),
        "sources": [{"image": p, "fichier": fichier_source(p.split("/")[2]), "page": int(p[-6:-4])} for p in liste],
        "sorties": sorties, "notes": notes,
    })


def construire() -> None:
    q = "data/questions"
    for y in range(2015, 2020):
        corr = [f"ensa-maths-{y}-corrige-fayssalmaths"] if y >= 2018 else []
        tache(f"ensa-{y}-maths", "ENSA", y, [f"ensa-maths-{y}"], corr, [f"{q}/ensa/ensa-{y}-maths.json"],
              "Épreuve de mathématiques : 20 QCM à 4 choix."
              + ("" if corr else " Pas de corrigé : résoudre chaque question (provenance_reponse = \"modele\")."))
        tache(f"ensa-{y}-pc", "ENSA", y, [f"ensa-physique-chimie-{y}"], [], [f"{q}/ensa/ensa-{y}-pc.json"],
              "Épreuve de physique-chimie : 20 QCM (Q21 à Q40). Pas de corrigé : résoudre chaque question. "
              "matiere = \"physique\" ou \"chimie\" selon la question.")
    for y in (2021, 2022, 2023, 2024, 2025):
        notes = ("Photos du sujet complet : page de garde, puis maths (Q1 à Q20), puis physique-chimie "
                 "(Q21 à Q40). Le corrigé ne couvre que les maths.")
        if y == 2025:
            notes += (" data/questions/ensa/ensa-2025-maths.json contient déjà Q2 et Q3 saisies par l'équipe : "
                      "les garder telles quelles (mêmes id) et ajouter les autres.")
        if y == 2022:
            notes += " L'image 02 est la feuille de réponses (à ignorer) ; l'image 03 manque : lister les questions absentes."
        tache(f"ensa-{y}", "ENSA", y, photos(f"ensa-{y}"), [f"ensa-maths-{y}-corrige-fayssalmaths"],
              [f"{q}/ensa/ensa-{y}-maths.json", f"{q}/ensa/ensa-{y}-pc.json"], notes)

    def deux(y: int) -> list[str]:
        return [f"{q}/ensam/ensam-{y}-maths.json", f"{q}/ensam/ensam-{y}-physique.json"]

    tache("ensam-2017", "ENSAM", 2017, photos("ensam-2017"), [], deux(2017),
          "Photos : page de garde puis maths et physique, parfois en arabe. Transcrire en français. Pas de corrigé.")
    tache("ensam-2018", "ENSAM", 2018, ["ensam-maths-2018", "ensam-physique-2018"], [], deux(2018), "Scans. Pas de corrigé.")
    tache("ensam-2019", "ENSAM", 2019, ["ensam-maths-2019", "ensam-physique-2019"], [], deux(2019),
          "Scans ; le sujet de maths est photographié pivoté. Pas de corrigé.")
    tache("ensam-2021", "ENSAM", 2021, ["ensam-maths-2021", "ensam-physique-2021"],
          ["ensam-maths-2021-corrige-fayssalmaths"], deux(2021), "Corrigé pour les maths seulement.")
    tache("ensam-2022", "ENSAM", 2022,
          ["ensam-maths-2022", "ensam-physique-2022", *photos("ensam-2022"), "ensam-2022-feuille-reponses-maths",
           "ensam-2022-feuille-reponses-physique"],
          ["ensam-maths-2022-corrige-fayssalmaths"], deux(2022),
          "Les PDF ensam-maths-2022 et ensam-physique-2022 sont les versions les plus lisibles ; les photos 02 à 07 "
          "doublent ces sujets (avec une version arabe) et ne servent qu'à lever un doute de lecture. "
          "Transcrire la version française. "
          "Les feuilles de réponses servent seulement à connaître le format des réponses.")
    tache("ensam-2023", "ENSAM", 2023, ["ensam-maths-2023", "ensam-physique-2023"],
          ["ensam-maths-2023-corrige-fayssalmaths"], deux(2023), "Corrigé pour les maths seulement.")
    tache("ensam-2024", "ENSAM", 2024, [], ["ensam-maths-2024-corrige-fayssalmaths"], [f"{q}/ensam/ensam-2024-maths.json"],
          "Seul le corrigé de maths existe ; il reprend les énoncés. Extraire les questions depuis le corrigé.")
    tache("ensam-2025", "ENSAM", 2025, photos("ensam-2025"), ["ensam-maths-2025-corrige-fayssalmaths"], deux(2025),
          "Photos : garde, maths (02 à 05), physique (06-07). Corrigé pour les maths seulement.")

    for y in (2011, 2012, 2013, 2014, 2015, 2016):
        extra = {2015: ["ensam-2015-sm-maths-archive", "ensam-2015-exp-tech-maths-archive"],
                 2016: ["ensam-2016-sm-maths-physique", "ensam-2016-exp-tech-maths-physique"]}.get(y, [])
        notes = ("Deux épreuves : Sciences Mathématiques A et B (fichiers \"ab\" ou \"sm\", filiere \"SM\") et "
                 "sciences expérimentales et techniques (fichiers \"svt\" ou \"exp-tech\", filiere \"SE\"). "
                 "Surtout des questions à réponse précise (type \"reponse_courte\") ; les corrigés sont manuscrits.")
        if extra:
            notes += (" Les fichiers \"archive\" (2015) ou \"maths-physique\" (2016) peuvent doubler les autres : "
                      "transcrire chaque question une seule fois, depuis la version la plus lisible. "
                      "Si un fichier contient aussi de la physique, l'ignorer ici (une autre tâche la traite).")
        tache(f"ensam-{y}-maths", "ENSAM", y, [f"ensam-maths-ab-{y}", f"ensam-maths-svt-{y}", *extra],
              [f"ensam-maths-ab-{y}-corrige", f"ensam-maths-svt-{y}-corrige"],
              [f"{q}/ensam/ensam-{y}-maths-sm.json", f"{q}/ensam/ensam-{y}-maths-se.json"], notes)

    physique = {
        2007: (["ensam-physique-ab-2007"], []),
        2008: (["ensam-physique-ab-2008", "ensam-physique-svt-2008"], []),
        2010: (["ensam-physique-ab-2010"], []),
        2011: (["ensam-physique-ab-2011", "ensam-physique-svt-2011"], ["ensam-physique-svt-2011-corrige"]),
        2012: (["ensam-physique-ab-2012", "ensam-physique-svt-2012"], ["ensam-physique-ab-2012-corrige", "ensam-physique-svt-2012-corrige"]),
        2013: (["ensam-physique-ab-2013", "ensam-physique-svt-2013"], ["ensam-physique-ab-2013-corrige"]),
        2014: (["ensam-physique-ab-2014", "ensam-physique-svt-2014"], ["ensam-physique-ab-2014-corrige", "ensam-physique-svt-2014-corrige"]),
        2015: (["ensam-physique-ab-2015", "ensam-2015-sm-physique-archive", "ensam-2015-exp-tech-physique-archive"], ["ensam-physique-ab-2015-corrige"]),
        2016: (["ensam-physique-ab-2016", "ensam-physique-svt-2016", "ensam-2016-sm-maths-physique", "ensam-2016-exp-tech-maths-physique"],
               ["ensam-physique-ab-2016-corrige", "ensam-physique-svt-2016-corrige"]),
    }
    fermees = ("Ne garder que les questions à réponse fermée (QCM, ou valeur / expression unique vérifiable) ; "
               "une question \"montrer que\", \"établir\" ou \"justifier\" est ignorée et comptée dans \"ignorees\". "
               "Ne créer que les fichiers de sortie qui ont au moins une question.")
    for gid, annees in {"ensam-physique-2007-2010": (2007, 2008, 2010),
                        "ensam-physique-2011-2013": (2011, 2012, 2013),
                        "ensam-physique-2014-2016": (2014, 2015, 2016)}.items():
        sujets = [s for y in annees for s in physique[y][0]]
        corr = [c for y in annees for c in physique[y][1]]
        tache(gid, "ENSAM", None, sujets, corr,
              [f"{q}/ensam/ensam-{y}-physique-{f}.json" for y in annees for f in ("sm", "se")],
              "Anciens sujets de physique ENSAM, souvent en problèmes rédigés. Un fichier par année et par filière "
              "(SM = fichiers \"ab\"/\"sm\", SE = \"svt\"/\"exp-tech\"). Pour 2016, les fichiers \"maths-physique\" "
              "peuvent doubler les autres : transcrire chaque question une seule fois. " + fermees)
    tache("ensam-maths-2007-2010", "ENSAM", None,
          ["ensam-maths-ab-2007", "ensam-maths-svt-2007", "ensam-maths-ab-2008", "ensam-maths-svt-2008",
           "ensam-maths-ab-2010", "ensam-maths-ab-2010-monparcours"], [],
          [f"{q}/ensam/ensam-{y}-maths-{f}.json" for y in (2007, 2008, 2010) for f in ("sm", "se")],
          "Anciens sujets de maths ENSAM en problèmes rédigés. ensam-maths-ab-2010-monparcours double "
          "ensam-maths-ab-2010. " + fermees)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    construire()
    utilises = {p.split("/")[2] for t in TACHES for p in t["pages"] + t["corriges"]}
    tous = {p.name for p in PAGES.iterdir()}
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps({"taches": TACHES}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(TACHES)} tâches, {sum(len(t['pages']) + len(t['corriges']) for t in TACHES)} pages")
    print("fichiers non utilisés :", sorted(tous - utilises) or "aucun")


if __name__ == "__main__":
    main()
