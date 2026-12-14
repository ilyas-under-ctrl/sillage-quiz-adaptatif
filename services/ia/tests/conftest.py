"""Isolation des tests de l'API du microservice IA.

Les chemins de la base SQLite et de l'index de plongements sont lus à l'import
de app.stockage et app.similarite : on les fait pointer vers un dossier
temporaire AVANT tout import de « app », pour que ni la base de développement
(services/ia/ia.sqlite3) ni data/embeddings/questions.npz ne soient touchés.

Garde-fou : pendant chaque test, toute ouverture SQLite de la vraie base
échoue, et stockage.CHEMIN ne doit jamais la désigner. Un test qui oublierait la
fixture « base » (ou un futur import qui lirait IA_DB_PATH trop tôt) échoue au
lieu d'écrire des décisions dans le journal réel.
"""

import atexit
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="ia-tests-"))
atexit.register(shutil.rmtree, _TMP, ignore_errors=True)
os.environ["IA_DB_PATH"] = str(_TMP / "ia-import.sqlite3")
os.environ["IA_EMBEDDINGS"] = str(_TMP / "absent.npz")
os.environ["IA_CLASSIFIEUR"] = str(_TMP / "classifieur-absent.npz")  # data/modeles/chapitres jamais lu

VRAIE_BASE = (Path(__file__).resolve().parents[1] / "ia.sqlite3").resolve()


def _designe_la_vraie_base(chemin) -> bool:
    try:
        return Path(str(chemin).removeprefix("file:").split("?")[0]).resolve() == VRAIE_BASE
    except (OSError, ValueError):
        return False


@pytest.fixture(autouse=True)
def base_reelle_interdite(monkeypatch):
    connecter = sqlite3.connect

    def connexion_surveillee(database, *args, **kwargs):
        if _designe_la_vraie_base(database):
            raise AssertionError(f"un test a tenté d'ouvrir la vraie base du service IA : {database}")
        return connecter(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", connexion_surveillee)
    stockage = sys.modules.get("app.stockage")
    if stockage is not None:
        assert not _designe_la_vraie_base(stockage.CHEMIN), "stockage.CHEMIN désigne la vraie base"
    yield
    stockage = sys.modules.get("app.stockage")
    if stockage is not None:
        assert not _designe_la_vraie_base(stockage.CHEMIN), "stockage.CHEMIN désigne la vraie base"
