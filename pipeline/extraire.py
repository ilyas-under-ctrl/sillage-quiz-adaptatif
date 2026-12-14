"""Étape 2 du pipeline : transcription automatique des annales par un modèle de vision.

Pour chaque tâche de data/manifest/taches_extraction.json :

1. transcription : les pages du sujet sont envoyées par lots (8 pages au plus)
   avec la consigne pipeline/consignes_extraction.md ; le modèle renvoie les
   questions au format de la banque ;
2. rapprochement : s'il existe un corrigé publié, ses pages et la liste des
   questions transcrites sont envoyées ensemble ; le modèle indique, question par
   question, si le corrigé la résout et avec quelle réponse ;
3. réparation : chaque question passe par le validateur de la banque
   (data/outils/valider_questions.py) ; les erreurs sont renvoyées au modèle
   (deux tours au plus) ; ce qui reste invalide part dans data/extraction/rejets ;
4. écriture : un fichier par épreuve, toutes les questions au statut « a_valider ».

Chaque appel est mis en cache (data/extraction/cache) et journalisé avec ses
jetons et sa durée (data/extraction/journal.jsonl) : relancer ne coûte rien.

Exemples, depuis la racine du dépôt :
    python pipeline/extraire.py --liste
    python pipeline/extraire.py --taches ensa-2021 --simulation
    python pipeline/extraire.py --fournisseur gemini --toutes --sauf ensa-2025,ensam-2013-maths
    python pipeline/extraire.py --fournisseur gemini --taches ensa-2025 --sortie data/extraction/evaluation
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from fournisseurs import creer, image_png

ROOT = Path(__file__).resolve().parents[1]
MANIFESTE = ROOT / "data" / "manifest" / "taches_extraction.json"
CONSIGNES = ROOT / "pipeline" / "consignes_extraction.md"
REFERENTIEL = ROOT / "data" / "referentiel" / "chapitres.json"
TRAVAIL = ROOT / "data" / "extraction"
PAGES_PAR_LOT = 4  # 4 pages par appel : marge sous la limite de sortie (pages denses)
TOURS_REPARATION = 2

_spec = importlib.util.spec_from_file_location("valider", ROOT / "data" / "outils" / "valider_questions.py")
valider = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(valider)


# --------------------------------------------------------------- consignes
def consigne_systeme() -> str:
    chapitres = json.loads(REFERENTIEL.read_text(encoding="utf-8"))["matieres"]
    liste = "\n".join(f"- {c['id']} ({m}) : {c['nom']}" for m, cs in chapitres.items() for c in cs)
    return (
        "Tu es un transcripteur d'annales de concours marocains (ENSA, ENSAM). Tu produis uniquement du JSON valide.\n\n"
        + CONSIGNES.read_text(encoding="utf-8")
        + "\n\n## Chapitres autorisés\n" + liste
    )


def demande_transcription(tache: dict, sources: list[dict], numero: int | str, total: int) -> str:
    return (
        f"Tâche « {tache['id']} » (concours {tache['concours']}, année {tache['annee']}), lot {numero}/{total}.\n"
        f"Notes de la session : {tache['notes']}\n"
        f"Fichiers de sortie possibles : {json.dumps(tache['sorties'], ensure_ascii=False)}\n"
        f"Images de ce lot (dans l'ordre) : {json.dumps(sources, ensure_ascii=False)}\n\n"
        "Transcris toutes les questions visibles dans ces images. Si une question commence sur une page d'un autre "
        "lot, transcris la partie visible et baisse confiance_extraction. Donne une réponse pour chaque question "
        "(provenance_reponse = \"modele\" ; le rapprochement avec le corrigé se fait ensuite).\n"
        'Réponds par un objet JSON : {"fichiers": [{"sortie": <chemin de sortie>, "sujet": {...}, "questions": [...]}]}'
    )


def demande_rapprochement(questions: list[dict]) -> str:
    resume = [{"id": q["id"], "enonce": q["enonce"][:300], "options": q.get("options", []),
               "type": q.get("type", "qcm"), "bonne_reponse": q.get("bonne_reponse"), "reponse": q.get("reponse")}
              for q in questions]
    return (
        "Les images ci-dessus sont le corrigé publié de ce sujet. Voici les questions transcrites :\n"
        + json.dumps(resume, ensure_ascii=False)
        + "\n\nPour chaque question que le corrigé résout effectivement, indique la réponse du corrigé. Si, après "
        "vérification, le corrigé est faux, garde la bonne réponse et recopie celle du corrigé dans reponse_corrige.\n"
        'Réponds par {"rapprochements": [{"id": ..., "resolue_par_corrige": true|false, "bonne_reponse": <indice ou null>, '
        '"reponse": <texte ou null>, "reponse_numerique": <nombre ou null>, "reponse_corrige": <texte ou null>, '
        '"explication": <texte ou null>, "notes": <texte>}]}'
    )


def demande_reparation(questions: list[dict], erreurs: dict[str, list[str]]) -> str:
    return (
        "Ces questions ne passent pas le validateur de la banque. Corrige-les (sans changer leur contenu "
        "mathématique) et renvoie-les complètes.\n"
        + json.dumps([{"question": q, "erreurs": erreurs[q.get("id", "?")]} for q in questions], ensure_ascii=False)
        + '\nRéponds par {"questions": [...]}'
    )


# --------------------------------------------------------------- appels
def cle_cache(*morceaux: object) -> str:
    h = hashlib.sha256()
    for m in morceaux:
        h.update(m if isinstance(m, bytes) else json.dumps(m, ensure_ascii=False, sort_keys=True).encode())
    return h.hexdigest()[:24]


class ReponseTronquee(RuntimeError):
    """Le modèle a atteint sa limite de sortie, ou son JSON est inutilisable."""


MARQUE_TRONQUE = {"_tronque": True}


def marquer_tronque(fichier: Path) -> None:
    """Mémorise qu'une requête dépasse la limite de sortie : elle ne sera plus envoyée telle quelle."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text(json.dumps(MARQUE_TRONQUE), encoding="utf-8")


def est_tronque(fichier: Path) -> bool:
    if not fichier.exists():
        return False
    try:
        return json.loads(fichier.read_text(encoding="utf-8")) == MARQUE_TRONQUE
    except ValueError:
        return False


def lire_json(texte: str) -> dict:
    texte = texte.strip()
    texte = re.sub(r"^```(?:json)?\s*|\s*```$", "", texte)
    try:
        return json.loads(texte)
    except json.JSONDecodeError:
        debut, fin = texte.find("{"), texte.rfind("}")
        return json.loads(texte[debut:fin + 1])


class Extracteur:
    def __init__(self, fournisseur, simulation: bool = False):
        self.f = fournisseur
        self.simulation = simulation
        self.consigne = consigne_systeme()
        (TRAVAIL / "cache").mkdir(parents=True, exist_ok=True)

    def fichier_cache(self, etape: str, tache_id: str, images: list[tuple[str, Path]], demande: str) -> Path:
        empreintes = [(str(c.relative_to(ROOT)), c.stat().st_size, c.stat().st_mtime_ns) for _, c in images]
        cle = cle_cache(self.f.nom, self.f.modele, etape, self.consigne, demande, empreintes)
        return TRAVAIL / "cache" / f"{tache_id}-{etape}-{cle}.json"

    def journaliser(self, tache_id: str, etape: str, nb_images: int, appel, lot: str | None = None) -> None:
        with (TRAVAIL / "journal.jsonl").open("a", encoding="utf-8") as j:
            j.write(json.dumps({
                "date": datetime.now(timezone.utc).isoformat(), "tache": tache_id, "etape": etape,
                "fournisseur": self.f.nom, "modele": appel.modele_reel or self.f.modele, "images": nb_images,
                "jetons_entree": appel.jetons_entree, "jetons_sortie": appel.jetons_sortie,
                "cache_lu": appel.cache_lu, "cache_ecrit": appel.cache_ecrit,
                "cout_usd": None if appel.cout is None else round(appel.cout, 5),
                "duree_s": round(appel.duree_s, 1), "lot": lot,
            }) + "\n")

    def requetes_transcription(self, tache: dict) -> list[tuple[str, list[tuple[str, Path]], str]]:
        """Les appels de transcription d'une tâche : (étape, images, demande), comme traiter() les fait.

        Un lot dont la réponse a été tronquée (marque en cache) est remplacé par ses deux
        moitiés, comme le fait transcrire() : on n'envoie jamais deux fois la même requête trop longue.
        """
        par_image = {s["image"]: s for s in tache["sources"]}
        lots = decouper(tache)
        requetes: list = []

        def feuilles(lot: list[str], etiquette: str) -> None:
            sources = [par_image[p] for p in lot]
            images = [(f"Image {s['image']} = {s['fichier']}, page {s['page']}", ROOT / s["image"]) for s in sources]
            demande = demande_transcription(tache, sources, etiquette, len(lots))
            if est_tronque(self.fichier_cache(f"transcription{etiquette}", tache["id"], images, demande)):
                if len(lot) > 1:
                    moitie = len(lot) // 2
                    feuilles(lot[:moitie], f"{etiquette}a")
                    feuilles(lot[moitie:], f"{etiquette}b")
                return
            requetes.append((f"transcription{etiquette}", images, demande))

        for n, lot in enumerate(lots, start=1):
            feuilles(lot, f"{n}")
        return requetes

    def appeler(self, etape: str, tache_id: str, images: list[tuple[str, Path]], demande: str) -> dict:
        fichier = self.fichier_cache(etape, tache_id, images, demande)
        if est_tronque(fichier):
            raise ReponseTronquee(f"{tache_id} {etape} : réponse déjà tronquée (en cache)")
        if fichier.exists():
            return json.loads(fichier.read_text(encoding="utf-8"))
        if self.simulation:
            print(f"    [simulation] {etape} : {len(images)} image(s), {len(demande)} caractères de demande")
            return {}
        octets = [(legende, image_png(chemin)) for legende, chemin in images]
        appel = self.f.generer(self.consigne, octets, demande)
        if appel.tronque:
            self.journaliser(tache_id, etape, len(octets), appel)
            marquer_tronque(fichier)
            raise ReponseTronquee(f"{tache_id} {etape} : réponse tronquée ({appel.jetons_sortie} jetons)")
        try:
            resultat = lire_json(appel.texte)
        except ValueError as exc:  # json.JSONDecodeError hérite de ValueError
            raise ReponseTronquee(f"{tache_id} {etape} : JSON illisible ({exc})") from exc
        fichier.write_text(json.dumps(resultat, ensure_ascii=False, indent=1), encoding="utf-8")
        self.journaliser(tache_id, etape, len(octets), appel)
        return resultat

    # ----------------------------------------------------------- une tâche
    def traiter(self, tache: dict, dossier_sortie: Path) -> dict:
        print(f"- {tache['id']} : {len(tache['pages'])} page(s) de sujet, {len(tache['corriges'])} de corrigé")
        fichiers, toutes = self.transcription_complete(tache)
        requete = self.requete_rapprochement(tache, toutes)
        if requete:
            res = self.appeler("rapprochement", tache["id"], *requete)
            appliquer_rapprochement(toutes, res.get("rapprochements", []))

        for q in toutes:
            completer(q, self.f)
        valides, rejets = self.reparer(tache["id"], toutes)

        bilan = {"tache": tache["id"], "questions": len(valides), "rejets": len(rejets), "fichiers": {}}
        for sortie, contenu in fichiers.items():
            ids = {q.get("id") for q in contenu["questions"]}
            questions = sorted((q for q in valides if q["id"] in ids), key=lambda q: q["id"])
            if not questions:
                continue
            sujet = {**contenu["sujet"], "tache": tache["id"], "annotateur": f"{self.f.nom}:{self.f.modele}",
                     "remarque": "Transcription automatique (pipeline/extraire.py), à valider."}
            chemin = chemin_sortie(dossier_sortie, sortie)
            chemin.parent.mkdir(parents=True, exist_ok=True)
            chemin.write_text(json.dumps({"sujet": sujet, "questions": questions}, ensure_ascii=False, indent=2),
                              encoding="utf-8")
            bilan["fichiers"][str(chemin.relative_to(ROOT) if chemin.is_relative_to(ROOT) else chemin)] = len(questions)
        if rejets:
            (TRAVAIL / "rejets").mkdir(parents=True, exist_ok=True)
            (TRAVAIL / "rejets" / f"{tache['id']}.json").write_text(
                json.dumps(rejets, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"    {len(valides)} question(s) valides, {len(rejets)} rejet(s)")
        return bilan

    def transcription_complete(self, tache: dict) -> tuple[dict[str, dict], list[dict]]:
        """Transcrit tous les lots (ou les relit dans le cache) ; renvoie (fichiers, questions)."""
        par_image = {s["image"]: s for s in tache["sources"]}
        fichiers: dict[str, dict] = {}
        lots = decouper(tache)
        for n, lot in enumerate(lots, start=1):
            for res in self.transcrire(tache, lot, f"{n}", len(lots), par_image):
                for bloc in res.get("fichiers", []):
                    sortie = sortie_autorisee(bloc.get("sortie"), tache["sorties"])
                    if sortie is None:
                        print(f"    sortie refusée (hors de la tâche) : {bloc.get('sortie')!r}")
                        continue
                    cible = fichiers.setdefault(sortie, {"sujet": bloc.get("sujet", {}), "questions": []})
                    cible["questions"].extend(bloc.get("questions", []))
        toutes = [q for f in fichiers.values() for q in f["questions"]]
        toutes = list({q.get("id"): q for q in toutes}.values())  # une question vue dans deux lots
        return fichiers, toutes

    def requete_rapprochement(self, tache: dict, toutes: list[dict]) -> tuple[list, str] | None:
        """(images du corrigé, demande) si la tâche a un corrigé à rapprocher, sinon None."""
        if not (tache["corriges"] and toutes and tache["pages"]):
            return None
        par_image = {s["image"]: s for s in tache["sources"]}
        images = [(f"Corrigé : {par_image[p]['fichier']}, page {par_image[p]['page']}", ROOT / p)
                  for p in tache["corriges"]]
        return images, demande_rapprochement(toutes)

    def transcription_en_cache(self, tache: dict) -> bool:
        return all(self.fichier_cache(e, tache["id"], i, d).exists() for e, i, d in self.requetes_transcription(tache))

    def transcrire(self, tache: dict, lot: list[str], etiquette: str, total: int, par_image: dict) -> list[dict]:
        """Transcrit un lot ; si la réponse est tronquée, recommence en deux moitiés."""
        sources = [par_image[p] for p in lot]
        images = [(f"Image {s['image']} = {s['fichier']}, page {s['page']}", ROOT / s["image"]) for s in sources]
        try:
            return [self.appeler(f"transcription{etiquette}", tache["id"], images,
                                 demande_transcription(tache, sources, etiquette, total))]
        except ReponseTronquee as exc:
            if len(lot) == 1:
                print(f"    {exc} : page abandonnée, à transcrire à la main")
                return []
            print(f"    {exc} : nouveau découpage du lot en deux")
            moitie = len(lot) // 2
            return (self.transcrire(tache, lot[:moitie], f"{etiquette}a", total, par_image)
                    + self.transcrire(tache, lot[moitie:], f"{etiquette}b", total, par_image))

    def reparer(self, tache_id: str, questions: list[dict]) -> tuple[list[dict], list[dict]]:
        chapitres = valider.charger_chapitres()
        for tour in range(TOURS_REPARATION + 1):
            erreurs = {q.get("id", "?"): valider.erreurs_question(q, chapitres) for q in questions}
            fautives = [q for q in questions if erreurs[q.get("id", "?")]]
            if not fautives or tour == TOURS_REPARATION or self.simulation:
                break
            res = self.appeler(f"reparation{tour + 1}", tache_id, [], demande_reparation(fautives, erreurs))
            corrigees = {q.get("id"): q for q in res.get("questions", [])}
            questions = [corrigees.get(q.get("id"), q) for q in questions]
            for q in questions:
                completer(q, self.f)
        valides = [q for q in questions if not erreurs[q.get("id", "?")]]
        rejets = [{"question": q, "erreurs": erreurs[q.get("id", "?")]} for q in fautives]
        return valides, rejets


def decouper(tache: dict) -> list[list[str]]:
    """Lots de pages à transcrire ensemble (8 au plus)."""
    pages = tache["pages"] or tache["corriges"]  # ENSAM 2024 : sujet connu seulement par son corrigé
    return [pages[i:i + PAGES_PAR_LOT] for i in range(0, len(pages), PAGES_PAR_LOT)]


def sortie_autorisee(sortie: str | None, sorties: list[str]) -> str | None:
    """Le chemin de sortie vient du modèle : on n'accepte qu'un des fichiers prévus par la tâche."""
    if not sorties:
        return None
    if sortie is None and len(sorties) == 1:
        return sorties[0]
    if sortie in sorties:
        return sortie
    noms = {Path(s).name: s for s in sorties}
    return noms.get(Path(str(sortie)).name)


def chemin_sortie(dossier: Path, sortie: str) -> Path:
    """data/questions/ensa/x.json est écrit dans <dossier>/ensa/x.json."""
    if sortie.startswith("data/questions/"):
        return dossier / Path(sortie).relative_to("data/questions")
    return dossier / Path(sortie).name


def appliquer_rapprochement(questions: list[dict], rapprochements: list[dict]) -> None:
    par_id = {q["id"]: q for q in questions if "id" in q}
    for r in rapprochements:
        q = par_id.get(r.get("id"))
        if not q or not r.get("resolue_par_corrige"):
            continue
        for champ in ("bonne_reponse", "reponse", "reponse_numerique", "explication"):
            if r.get(champ) is not None:
                q[champ] = r[champ]
        if r.get("reponse_corrige"):
            q["reponse_corrige"] = str(r["reponse_corrige"])
            q["provenance_reponse"] = "modele"
        else:
            q["provenance_reponse"] = "corrige"
        if r.get("notes"):
            q["notes"] = (q.get("notes", "") + " " + r["notes"]).strip()


def completer(q: dict, fournisseur) -> None:
    """Valeurs fixées par la consigne, que le modèle n'a pas à deviner."""
    q.setdefault("type", "qcm")
    q.setdefault("figure", None)
    q.setdefault("langue", "fr")
    for champ in ("groupe", "contexte", "depend_de", "forme", "filiere"):
        q.setdefault(champ, None)
    q.setdefault("notes", "")
    q["origine"] = "annale"
    q["statut"] = "a_valider"
    q["annotateur"] = f"{fournisseur.nom}:{fournisseur.modele}"
    if q.get("type") == "reponse_courte":
        q["options"] = []
        q["bonne_reponse"] = None
        q.setdefault("tolerance", 0.01)
        q.setdefault("unite", None)
        q.setdefault("reponse_numerique", None)
    for champ in ("enonce", "contexte", "explication"):
        if isinstance(q.get(champ), str):
            q[champ] = q[champ].replace("<br>", "\n").replace("<br/>", "\n")
    if isinstance(q.get("options"), list):
        q["options"] = [str(o).replace("<br>", "\n") for o in q["options"]]


TAILLE_MAX_LOT = 80 * 1024 * 1024  # octets d'images (base64 compris) par lot ; l'API accepte 256 Mo


def soumettre_lot(extracteur: "Extracteur", taches: list[dict]) -> None:
    """Envoie en lots (-50 %) tout ce qui peut l'être et n'est pas en cache.

    Transcriptions d'abord ; pour une tâche déjà transcrite, le rapprochement avec le
    corrigé. Relancer la commande après --lot recuperer envoie donc l'étape suivante.
    """
    preparees = []  # (custom_id, correspondance, images, demande)
    for t in taches:
        if extracteur.transcription_en_cache(t):
            _, toutes = extracteur.transcription_complete(t)
            requete = extracteur.requete_rapprochement(t, toutes)
            etapes = [("rapprochement", *requete)] if requete else []
        else:
            etapes = extracteur.requetes_transcription(t)
        for etape, images, demande in etapes:
            fichier = extracteur.fichier_cache(etape, t["id"], images, demande)
            if fichier.exists():
                continue
            cid = fichier.stem[-24:] + f"-{len(preparees)}"
            preparees.append((cid, {"fichier": fichier.name, "tache": t["id"], "etape": etape, "images": len(images)},
                              images, demande))
    if not preparees:
        print("rien à envoyer : tout est déjà en cache (lancer la commande sans --lot pour finir)")
        return
    from fournisseur_claude import estimation

    prevu = sum(estimation(extracteur.f.modele, c["images"], lot=True) for _, c, _, _ in preparees)
    print(f"{len(preparees)} requête(s), coût estimé {prevu:.2f} $ (plafond {extracteur.f.budget.plafond:.2f} $)")
    extracteur.f.budget.autoriser(prevu)

    paquet, taille = [], 0
    for element in preparees + [None]:
        if element is not None:
            octets = [(legende, image_png(chemin)) for legende, chemin in element[2]]
            poids = sum(len(o) for _, o in octets) * 4 // 3 + len(element[3]) + 10_000
        if paquet and (element is None or taille + poids > TAILLE_MAX_LOT):
            envoyer_paquet(extracteur, paquet)
            paquet, taille = [], 0
        if element is not None:
            paquet.append((element[0], element[1], octets, element[3]))
            taille += poids


def envoyer_paquet(extracteur: "Extracteur", paquet: list) -> None:
    from fournisseur_claude import estimation

    requetes = [(cid, extracteur.consigne, octets, demande) for cid, _, octets, demande in paquet]
    correspondance = {cid: info for cid, info, _, _ in paquet}
    prevu = sum(estimation(extracteur.f.modele, c["images"], lot=True) for c in correspondance.values())
    lot_id = extracteur.f.soumettre_lot(requetes)
    dossier = TRAVAIL / "lots"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / f"{lot_id}.json").write_text(json.dumps({
        "lot": lot_id, "modele": extracteur.f.modele, "effort": extracteur.f.effort,
        "date": datetime.now(timezone.utc).isoformat(), "estimation_usd": round(prevu, 2),
        "requetes": correspondance, "recupere": False,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"lot {lot_id} envoyé : {len(requetes)} requête(s), ~{prevu:.2f} $")


def recuperer_lots(extracteur: "Extracteur") -> None:
    """Range les résultats des lots terminés dans le cache ; la suite se fait en mode normal."""
    dossier = TRAVAIL / "lots"
    for chemin in sorted(dossier.glob("*.json")) if dossier.exists() else []:
        info = json.loads(chemin.read_text(encoding="utf-8"))
        if info.get("recupere"):
            continue
        etat = extracteur.f.etat_lot(info["lot"])
        if etat.processing_status != "ended":
            c = etat.request_counts
            print(f"lot {info['lot']} : en cours ({c.processing} en traitement, {c.succeeded} terminées)")
            continue
        ranges = rates = 0
        depense = 0.0
        for cid, appel, erreur in extracteur.f.resultats_lot(info["lot"]):
            req = info["requetes"].get(cid)
            if req is None:
                continue
            if appel is None:
                print(f"  {req['tache']} {req['etape']} : {erreur} (sera refait en mode normal)")
                rates += 1
                continue
            depense += appel.cout or 0
            extracteur.journaliser(req["tache"], req["etape"], req["images"], appel, lot=info["lot"])
            if appel.tronque:
                marquer_tronque(TRAVAIL / "cache" / req["fichier"])  # la suite enverra ses deux moitiés
                rates += 1
                continue
            try:
                resultat = lire_json(appel.texte)
            except ValueError:
                rates += 1
                continue
            (TRAVAIL / "cache" / req["fichier"]).write_text(json.dumps(resultat, ensure_ascii=False, indent=1),
                                                          encoding="utf-8")
            ranges += 1
        info.update(recupere=True, cout_usd=round(depense, 4), ranges=ranges, rates=rates)
        chemin.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"lot {info['lot']} : {ranges} transcription(s) en cache, {rates} à refaire, coût réel {depense:.2f} $")


def bilan_couts() -> str:
    journal = TRAVAIL / "journal.jsonl"
    if not journal.exists():
        return "aucun appel facturé"
    lignes = [json.loads(l) for l in journal.read_text(encoding="utf-8").splitlines() if l.strip()]
    total = sum(l.get("cout_usd") or 0 for l in lignes)
    return f"{len(lignes)} appel(s) facturé(s) depuis le début, {total:.2f} $ au total (data/extraction/journal.jsonl)"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Transcription automatique des annales")
    p.add_argument("--fournisseur", default="claude",
                   help="claude (SDK officiel), gemini, ou openai (compatible : OpenRouter, Ollama…)")
    p.add_argument("--modele", default=None, help="ex. claude-opus-5-5, claude-sonnet-5-5, claude-haiku-5-5")
    p.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"],
                   help="Claude : profondeur de réflexion (plus haut = plus cher)")
    p.add_argument("--budget", type=float, default=20.0,
                   help="Claude : plafond de dépense de cette exécution, en dollars (défaut 20)")
    p.add_argument("--lot", choices=["soumettre", "recuperer"],
                   help="Claude : transcription en lot à -50 %% ; « recuperer » range les résultats dans le cache")
    p.add_argument("--taches", default="", help="identifiants séparés par des virgules")
    p.add_argument("--toutes", action="store_true")
    p.add_argument("--sauf", default="", help="tâches à exclure (ex. celles du jeu de référence)")
    p.add_argument("--sortie", default="data/questions", help="dossier de sortie")
    p.add_argument("--simulation", action="store_true", help="n'appelle aucun modèle, affiche le plan")
    p.add_argument("--ecraser", action="store_true",
                   help="autorise à remplacer des fichiers de questions existants (sinon la tâche est sautée)")
    p.add_argument("--liste", action="store_true")
    args = p.parse_args()

    taches = json.loads(MANIFESTE.read_text(encoding="utf-8"))["taches"]
    if args.liste:
        for t in taches:
            print(f"{t['id']:28} {len(t['pages']):3} p. sujet  {len(t['corriges']):3} p. corrigé  -> {len(t['sorties'])} fichier(s)")
        return

    options = {}
    if args.fournisseur in {"claude", "anthropic"}:
        from fournisseur_claude import Budget, BudgetDepasse, Refus

        options = {"effort": args.effort, "budget": Budget(plafond=args.budget)}
        if args.simulation:
            options["client"] = object()  # aucune clé nécessaire pour afficher le plan
    else:
        BudgetDepasse = Refus = ()  # noqa: N806
    extracteur = Extracteur(creer(args.fournisseur, args.modele, **options), simulation=args.simulation)

    if args.lot == "recuperer":
        recuperer_lots(extracteur)
        print(bilan_couts())
        return

    voulues = set(filter(None, args.taches.split(",")))
    exclues = set(filter(None, args.sauf.split(",")))
    choisies = [t for t in taches if (args.toutes or t["id"] in voulues) and t["id"] not in exclues]
    if not choisies:
        raise SystemExit("aucune tâche : utiliser --taches ou --toutes (--liste pour les voir)")
    dossier = ROOT / args.sortie
    if not args.ecraser:
        gardees = []
        for t in choisies:
            existants = [s for s in t["sorties"] if chemin_sortie(dossier, s).exists()]
            if existants:
                print(f"- {t['id']} sautée : {len(existants)} fichier(s) déjà présent(s) (--ecraser pour remplacer)")
            else:
                gardees.append(t)
        choisies = gardees

    if args.lot == "soumettre":
        if args.simulation:
            from fournisseur_claude import estimation

            n = sum(len(extracteur.requetes_transcription(t)) for t in choisies)
            prevu = sum(estimation(extracteur.f.modele, len(images), lot=True)
                        for t in choisies for _, images, _ in extracteur.requetes_transcription(t))
            print(f"[simulation] {n} requête(s) en lot, coût estimé {prevu:.2f} $ avec {extracteur.f.modele}")
            return
        soumettre_lot(extracteur, choisies)
        return

    debut = time.time()
    bilans = []
    for t in choisies:
        try:
            bilans.append(extracteur.traiter(t, dossier))
        except BudgetDepasse as exc:
            print(f"\narrêt : {exc}")
            break
        except Refus as exc:
            print(f"    {t['id']} : {exc} ; tâche à reprendre à la main")
    total = sum(b["questions"] for b in bilans)
    print(f"\n{total} questions extraites, {sum(b['rejets'] for b in bilans)} rejet(s), "
          f"{len(bilans)} tâche(s), {time.time() - debut:.0f} s")
    if hasattr(extracteur.f, "budget"):
        print(f"dépense de cette exécution : {extracteur.f.budget.depense:.2f} $ / {extracteur.f.budget.plafond:.2f} $")
    print(bilan_couts())


if __name__ == "__main__":
    main()
