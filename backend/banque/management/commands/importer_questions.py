"""Importe le référentiel et les fichiers JSON de la banque dans la base.

Usage : python manage.py importer_questions [--dossier ../data/questions]

L'import est idempotent : une question existante (même clé) est mise à jour,
sauf ses champs déjà validés par un humain (statut « valide » ou « rejete ») qui
ne sont jamais écrasés par un nouveau passage du pipeline. Les suggestions de
chapitre et les doublons calculés par pipeline/plongements.py sont repris s'ils
existent.
"""

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from banque import difficultes_depart
from banque.models import Chapitre, Matiere, Question

MATIERES = {"mathematiques": "Mathématiques", "physique": "Physique", "chimie": "Chimie",
            "physique-chimie": "Physique-chimie"}
DIFFICULTE_VERS_B = difficultes_depart.NOTE_VERS_B


class Command(BaseCommand):
    help = "Importe data/referentiel/chapitres.json et data/questions/**/*.json"

    def add_arguments(self, parser):
        parser.add_argument("--dossier", default=str(settings.DATA_DIR / "questions"))

    @transaction.atomic
    def handle(self, *args, dossier, **opts):
        for code, nom in MATIERES.items():
            Matiere.objects.update_or_create(code=code, defaults={"nom": nom})
        ref = json.loads((settings.DATA_DIR / "referentiel" / "chapitres.json").read_text(encoding="utf-8"))
        for matiere, chapitres in ref["matieres"].items():
            for c in chapitres:
                Chapitre.objects.update_or_create(code=c["id"], defaults={
                    "nom": c["nom"], "matiere_id": matiere, "ajout": bool(c.get("ajout"))})

        analyse_chemin = settings.DATA_DIR / "embeddings" / "analyse.json"
        analyse = json.loads(analyse_chemin.read_text(encoding="utf-8")) if analyse_chemin.exists() else {}
        # Chapitre suggéré : classifieur entraîné (ml.chapitres.exporter_service), prédiction HORS PLI pour
        # les questions qu'il a apprises ; à défaut (question extraite depuis le dernier export), l'ancien
        # vote des 7 voisins de pipeline/plongements.py.
        classifieur_chemin = settings.DATA_DIR / "modeles" / "chapitres" / "suggestions.json"
        suggestions = dict(analyse.get("suggestions", {}))
        if classifieur_chemin.exists():
            suggestions.update(json.loads(classifieur_chemin.read_text(encoding="utf-8")).get("suggestions", {}))
        doublons = {d["b"]: d["a"] for d in analyse.get("doublons", [])}

        crees = maj = proteges = 0
        for fichier in sorted(Path(dossier).rglob("*.json")):
            for q in json.loads(fichier.read_text(encoding="utf-8")).get("questions", []):
                existante = Question.objects.filter(cle=q["id"]).first()
                if existante and existante.statut in {Question.Statut.VALIDE, Question.Statut.REJETE}:
                    proteges += 1
                    continue
                nb_options = len(q.get("options") or [])
                type_ = q.get("type", "qcm")
                fig = q.get("figure") or {}
                sug = suggestions.get(q["id"], {})
                valeurs = {
                    "concours": q["concours"], "matiere_id": q["matiere"], "chapitre_id": q["chapitre"],
                    "annee": q.get("annee"), "filiere": q.get("filiere") or "", "origine": q.get("origine", "annale"),
                    "type": type_, "source_fichier": (q.get("source") or {}).get("fichier", ""),
                    "source_page": (q.get("source") or {}).get("page"),
                    "question_originale": (q.get("source") or {}).get("question_originale", ""),
                    "groupe": q.get("groupe") or "", "contexte": q.get("contexte") or "",
                    "depend_de": q.get("depend_de") or "", "enonce": q["enonce"], "options": q.get("options") or [],
                    "bonne_reponse": q.get("bonne_reponse"), "reponse": q.get("reponse") or "",
                    "reponse_numerique": q.get("reponse_numerique"), "tolerance": q.get("tolerance") or 0.01,
                    "unite": q.get("unite") or "", "reponse_corrige": q.get("reponse_corrige") or "",
                    "provenance_reponse": q.get("provenance_reponse") or "", "explication": q.get("explication") or "",
                    "figure": fig.get("fichier") or "", "figure_page": fig.get("page") or "",
                    "figure_bbox": fig.get("bbox"), "figure_description": fig.get("description") or "",
                    "difficulte_estimee": q.get("difficulte_estimee", 3),
                    "c": (1.0 / nb_options) if type_ == "qcm" and nb_options else 0.0,
                    "confiance_extraction": q.get("confiance_extraction"),
                    "chapitre_suggere_id": sug.get("chapitre"), "confiance_classement": sug.get("confiance"),
                    "doublon_de": doublons.get(q["id"], ""),
                    "forme": q.get("forme") or "", "statut": q.get("statut", "a_valider"),
                    "annotateur": q.get("annotateur", ""), "notes": q.get("notes") or "",
                }
                if existante and existante.forme:
                    valeurs.pop("forme")  # les formes sont décidées dans la base (creer_formes)
                _, cree = Question.objects.update_or_create(cle=q["id"], defaults=valeurs)
                crees += cree
                maj += not cree
        self.stdout.write(self.style.SUCCESS(
            f"{crees} question(s) créée(s), {maj} mise(s) à jour, {proteges} déjà validée(s) laissée(s) telles quelles"))
        # Difficultés de départ (a, b) des questions jamais mesurées, selon IRT_DIFFICULTES.
        n = difficultes_depart.appliquer()
        self.stdout.write(f"difficultés de départ ({difficultes_depart.mode()}) : {n} question(s) mise(s) à jour")

        # Corrections détaillées (pipeline/rediger_solutions.py) : signal machine, appliqué
        # aussi aux questions déjà validées, car il ne remplace aucun champ relu par un humain.
        solutions_chemin = settings.DATA_DIR / "solutions" / "solutions.json"
        if solutions_chemin.exists():
            solutions = json.loads(solutions_chemin.read_text(encoding="utf-8")).get("solutions", {})
            appliquees = 0
            for cle, s in solutions.items():
                appliquees += Question.objects.filter(cle=cle).update(
                    solution=s.get("solution") or "", solution_reponse=s.get("reponse_trouvee") or "",
                    verification_solution=s.get("verification") or "")
            self.stdout.write(self.style.SUCCESS(f"{appliquees} correction(s) détaillée(s) appliquée(s)"))

        # Diagnostic des mauvaises options (pipeline/diagnostiquer_distracteurs.py) : même statut.
        distracteurs_chemin = settings.DATA_DIR / "distracteurs" / "distracteurs.json"
        if distracteurs_chemin.exists():
            donnees = json.loads(distracteurs_chemin.read_text(encoding="utf-8"))
            donnees = donnees.get("distracteurs", donnees)
            appliques = 0
            for cle, d in donnees.items():
                if isinstance(d, dict) and isinstance(d.get("options"), dict):
                    appliques += Question.objects.filter(cle=cle).update(diagnostics_options=d["options"])
            self.stdout.write(self.style.SUCCESS(f"{appliques} diagnostic(s) de distracteurs appliqué(s)"))
