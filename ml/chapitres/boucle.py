"""Boucle de réentraînement du classifieur de chapitre, de bout en bout (docs/classifieur_chapitres.md).

    1. registre d'erreurs -> corrections.jsonl   backend : manage.py exporter_corrections --champ chapitre
    2. réentraînement                            python -m ml.chapitres.reentrainer (version horodatée)
    3. export pour le service IA                 python -m ml.chapitres.exporter_service (poids + hors pli)
    4. rechargement à chaud                      POST <ia>/chapitres/recharger, puis GET <ia>/chapitres/modele
    5. (--importer) suggestions de la file       backend : manage.py importer_questions

Lancer avec l'interpréteur ml (.venv-ml) depuis la racine du dépôt :

    .venv-ml\\Scripts\\python.exe -m ml.chapitres.boucle --ia http://localhost:8200 --importer

Essai à blanc (rien de réel n'est écrit) : --base <copie de db.sqlite3>, --dossier <temporaire>
et, faute de corrections humaines, --corrections <fichier synthétique> (étape 1 sautée).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

from ml.chapitres import donnees as D
from ml.chapitres.exporter_service import SORTIE

PYTHON_BACKEND = D.ROOT / ".venv" / "Scripts" / "python.exe"


def etape(titre: str, commande: list[str], env: dict | None = None, cwd: Path = D.ROOT) -> None:
    print(f"\n== {titre}\n$ {' '.join(map(str, commande))}", flush=True)
    subprocess.run([str(c) for c in commande], cwd=cwd, env={**os.environ, **(env or {})}, check=True)


def appel(methode: str, url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, method=methode), timeout=30) as r:
        return json.loads(r.read())


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--corrections", type=Path, help="fichier de corrections déjà prêt : saute l'export du registre")
    ap.add_argument("--base", type=Path, help="base SQLite du backend à lire (défaut : celle des réglages Django)")
    ap.add_argument("--dossier", type=Path, help="dossier de sortie (point de contrôle, export, corrections) ; "
                                                   "défaut : ml/sorties/modeles/chapitres et data/modeles/chapitres")
    ap.add_argument("--ia", help="URL du service IA à recharger (ex. http://localhost:8200)")
    ap.add_argument("--importer", action="store_true", help="réimporter les suggestions dans la file de validation")
    ap.add_argument("--python-backend", type=Path, default=PYTHON_BACKEND)
    args = ap.parse_args()

    env_backend = {"DATABASE_URL": f"sqlite:///{args.base.resolve().as_posix()}"} if args.base else {}
    point_dossier = args.dossier or D.MODELES
    service_dossier = args.dossier or SORTIE
    corrections = args.corrections
    if corrections is None:
        corrections = (args.dossier / "corrections.jsonl") if args.dossier else D.CORRECTIONS
        etape("1. registre d'erreurs -> corrections", [args.python_backend, "manage.py", "exporter_corrections",
              "--champ", "chapitre", "--sortie", corrections.resolve()], env_backend, D.ROOT / "backend")
    else:
        print(f"\n== 1. export du registre sauté : corrections lues dans {corrections}")
    etape("2. réentraînement", [sys.executable, "-m", "ml.chapitres.reentrainer", "--corrections", corrections,
                                "--sortie", point_dossier])
    etape("3. export pour le service IA", [sys.executable, "-m", "ml.chapitres.exporter_service",
                                           "--point", Path(point_dossier) / "lr_e5.joblib", "--sortie", service_dossier])
    if args.ia:
        print("\n== 4. rechargement du service IA")
        r = appel("POST", args.ia.rstrip("/") + "/chapitres/recharger")
        print(f"   version avant : {r.get('version_avant_rechargement')}  ->  après : {r.get('version')}")
        print(json.dumps(appel("GET", args.ia.rstrip("/") + "/chapitres/modele"), ensure_ascii=False, indent=1))
    else:
        print("\n== 4. pas de --ia : recharger le service avec POST /chapitres/recharger")
    if args.importer and args.dossier:
        print("\n== 5. --importer ignoré avec --dossier : l'import lit data/modeles/chapitres/suggestions.json")
    elif args.importer:
        etape("5. suggestions de la file de validation", [args.python_backend, "manage.py", "importer_questions"],
              env_backend, D.ROOT / "backend")


if __name__ == "__main__":
    main()
