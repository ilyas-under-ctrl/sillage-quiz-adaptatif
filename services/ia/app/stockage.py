"""Base de données dédiée du microservice : banque synchronisée et journal des décisions.

Les directives du projet imposent que chaque modèle soit packagé avec sa propre
base, pour collecter automatiquement ses décisions et ses erreurs. On utilise
SQLite par défaut (fichier monté en volume dans Docker) ; IA_DB_PATH le déplace.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

CHEMIN = Path(os.environ.get("IA_DB_PATH", Path(__file__).resolve().parents[1] / "ia.sqlite3"))
_verrou = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    cle TEXT PRIMARY KEY,
    matiere TEXT NOT NULL,
    chapitre TEXT NOT NULL,
    a REAL NOT NULL,
    b REAL NOT NULL,
    c REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    session_ref TEXT,
    politique TEXT NOT NULL,
    cle TEXT,
    theta REAL,
    se REAL,
    confiance REAL,
    nb_candidats INTEGER,
    details TEXT
);
CREATE INDEX IF NOT EXISTS decisions_session ON decisions(session_ref);
"""


@contextmanager
def connexion() -> Iterator[sqlite3.Connection]:
    with _verrou:
        CHEMIN.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(CHEMIN)
        try:
            conn.executescript(SCHEMA)
            yield conn
            conn.commit()
        finally:
            conn.close()


def remplacer_items(items: list[dict]) -> None:
    with connexion() as conn:
        conn.execute("DELETE FROM items")
        conn.executemany(
            "INSERT INTO items (cle, matiere, chapitre, a, b, c) VALUES (:cle, :matiere, :chapitre, :a, :b, :c)",
            items,
        )


def charger_items() -> list[dict]:
    with connexion() as conn:
        lignes = conn.execute("SELECT cle, matiere, chapitre, a, b, c FROM items").fetchall()
    return [dict(zip(("cle", "matiere", "chapitre", "a", "b", "c"), ligne)) for ligne in lignes]


def journaliser(politique: str, session_ref: str | None, cle: str | None, theta: float, se: float,
                confiance: float, nb_candidats: int, details: dict) -> int:
    with connexion() as conn:
        cur = conn.execute(
            "INSERT INTO decisions (date, session_ref, politique, cle, theta, se, confiance, nb_candidats, details)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc).isoformat(), session_ref, politique, cle, theta, se, confiance,
             nb_candidats, json.dumps(details, ensure_ascii=False)),
        )
        return int(cur.lastrowid)


def decisions(limite: int = 100, session_ref: str | None = None) -> list[dict]:
    requete = "SELECT id, date, session_ref, politique, cle, theta, se, confiance, nb_candidats, details FROM decisions"
    params: tuple = ()
    if session_ref:
        requete += " WHERE session_ref = ?"
        params = (session_ref,)
    requete += " ORDER BY id DESC LIMIT ?"
    with connexion() as conn:
        lignes = conn.execute(requete, (*params, limite)).fetchall()
    noms = ("id", "date", "session_ref", "politique", "cle", "theta", "se", "confiance", "nb_candidats", "details")
    return [{**dict(zip(noms, l)), "details": json.loads(l[-1] or "{}")} for l in lignes]
