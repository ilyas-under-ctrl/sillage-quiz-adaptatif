"""Exporte le registre d'erreurs pour le réentraînement : data/registre/corrections.jsonl.

Une ligne JSON par correction qui a changé une valeur :
{"cle", "champ", "avant", "apres", "date" (ISO 8601), "validateur"}.

    python manage.py exporter_corrections [--champ chapitre]
"""

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from validation.models import CorrectionValidation


def lignes_corrections(champ: str | None = None) -> list[dict]:
    qs = (CorrectionValidation.objects.filter(decision="corrige").exclude(champ="")
          .select_related("question", "validateur").order_by("date", "id"))
    if champ:
        qs = qs.filter(champ=champ)
    return [{"cle": c.question.cle, "champ": c.champ, "avant": c.valeur_proposee, "apres": c.valeur_corrigee,
             "date": c.date.isoformat(), "validateur": c.validateur.username}
            for c in qs if c.valeur_proposee != c.valeur_corrigee]


class Command(BaseCommand):
    help = "Écrit data/registre/corrections.jsonl à partir du registre d'erreurs."

    def add_arguments(self, parser):
        parser.add_argument("--champ", default=None, help="Ne garder qu'un champ (ex. chapitre)")
        parser.add_argument("--sortie", default=None, help="Chemin du fichier (défaut : DATA_DIR/registre/corrections.jsonl)")

    def handle(self, *args, **o):
        sortie = Path(o["sortie"]) if o["sortie"] else Path(settings.DATA_DIR) / "registre" / "corrections.jsonl"
        sortie.parent.mkdir(parents=True, exist_ok=True)
        lignes = lignes_corrections(o["champ"])
        with sortie.open("w", encoding="utf-8", newline="\n") as f:
            for ligne in lignes:
                f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
        self.stdout.write(f"{len(lignes)} corrections écrites dans {sortie}")
