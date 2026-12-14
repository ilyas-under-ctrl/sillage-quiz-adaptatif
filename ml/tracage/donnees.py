"""Chargement des jeux de données et préparation des séquences par élève.

Conventions (identiques pour les deux jeux) :
- une « séquence » est une suite d'interactions (question, compétences, réponse) ;
  l'historique d'un modèle ne remonte jamais au-delà du début de sa séquence ;
- l'entraînement et la validation utilisent des sous-séquences de 200 interactions
  au plus (comme pyKT) ; la première interaction d'une sous-séquence n'est jamais
  notée (pas d'historique) ;
- le test utilise les séquences complètes, évaluées par fenêtres glissantes :
  chaque interaction notée dispose d'un historique de 150 à 199 interactions
  (protocole « window » de pyKT, approché avec un pas de 50 au lieu de 1) ;
- dans les tenseurs, les identifiants sont décalés de +1 : 0 signifie « rembourrage ».

XES3G5M : plis officiels du fichier question_level (colonne fold), test officiel
test_quelevel.csv (séquences complètes). Une question peut porter plusieurs
compétences (« 166_170 ») : elles sont gardées ensemble sur une seule interaction,
sans dupliquer la réponse (pas de fuite d'étiquette entre compétences d'une même question).

ASSISTments 2009 (corrected, collapsed) : lignes sans compétence supprimées,
tri par order_id, élèves de moins de 3 interactions retirés, 20 % des élèves en test,
les 80 % restants répartis au hasard en 5 plis (procédure pyKT).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

RACINE = Path(__file__).resolve().parents[2]
DOSSIER_XES = RACINE / "data" / "externes" / "xes3g5m" / "XES3G5M"
FICHIER_ASSIST = RACINE / "data" / "externes" / "assistments09" / "skill_builder_data_corrected_collapsed.csv"
SORTIES = RACINE / "ml" / "sorties"
CACHE = SORTIES / "cache"  # ignoré par git : dérivé de données non redistribuables
LONGUEUR = 200
PAS_FENETRE = 50
N_PLIS = 5


@dataclass
class Seq:
    """Séquence brute d'un élève (identifiants à partir de 0, compétences -1 = vide)."""

    eleve: int
    q: np.ndarray  # int32 [n]
    c: np.ndarray  # int16 [n, K]
    r: np.ndarray  # int8 [n]
    pli: int = -1


@dataclass
class JeuKT:
    nom: str
    n_questions: int
    n_kc: int
    k_max: int
    entrainement: list[Seq]  # sous-séquences d'au plus 200, avec leur pli
    test: list[Seq]  # séquences complètes
    infos: dict = field(default_factory=dict)

    def plis(self, pli: int) -> tuple[list[Seq], list[Seq]]:
        """Pli `pli` en validation, les quatre autres en entraînement."""
        app = [s for s in self.entrainement if s.pli != pli]
        val = [s for s in self.entrainement if s.pli == pli]
        return app, val


@dataclass
class Tenseurs:
    """Séquences rembourrées à longueur fixe, prêtes pour le GPU."""

    q: np.ndarray  # int32 [N, T] (id + 1, 0 = rembourrage)
    c: np.ndarray  # int16 [N, T, K] (id + 1, 0 = vide)
    r: np.ndarray  # int8 [N, T] (-1 = rembourrage)
    evalue: np.ndarray  # bool [N, T] : positions notées
    eleve: np.ndarray  # int64 [N]

    def __len__(self) -> int:
        return len(self.q)


# ---------------------------------------------------------------- XES3G5M


def _kc_matrice(champs: list[str], k_max: int) -> np.ndarray:
    m = np.full((len(champs), k_max), -1, dtype=np.int16)
    for i, ch in enumerate(champs):
        ks = [int(x) for x in ch.split("_")]
        m[i, : len(ks)] = ks
    return m


def _lire_xes(fichier: Path, k_max: int) -> list[Seq]:
    seqs = []
    csv.field_size_limit(10**8)
    with open(fichier, encoding="utf-8", newline="") as f:
        lecteur = csv.DictReader(f)
        for ligne in lecteur:
            q = np.array(ligne["questions"].split(","), dtype=np.int32)
            r = np.array(ligne["responses"].split(","), dtype=np.int8)
            garde = r >= 0  # -1 = rembourrage dans le fichier d'entraînement
            concepts = [x for x, g in zip(ligne["concepts"].split(","), garde) if g]
            seqs.append(Seq(eleve=int(ligne["uid"]), q=q[garde], c=_kc_matrice(concepts, k_max), r=r[garde],
                            pli=int(ligne["fold"])))
    return seqs


def _sauver_cache(nom: str, jeu: JeuKT) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    tableaux = {}
    for partie in ("entrainement", "test"):
        seqs = getattr(jeu, partie)
        tableaux[f"{partie}_long"] = np.array([len(s.q) for s in seqs], dtype=np.int64)
        tableaux[f"{partie}_eleve"] = np.array([s.eleve for s in seqs], dtype=np.int64)
        tableaux[f"{partie}_pli"] = np.array([s.pli for s in seqs], dtype=np.int64)
        tableaux[f"{partie}_q"] = np.concatenate([s.q for s in seqs])
        tableaux[f"{partie}_c"] = np.concatenate([s.c for s in seqs])
        tableaux[f"{partie}_r"] = np.concatenate([s.r for s in seqs])
    meta = np.array([jeu.n_questions, jeu.n_kc, jeu.k_max], dtype=np.int64)
    np.savez(CACHE / f"{nom}.npz", meta=meta, **tableaux)


def _lire_cache(nom: str) -> JeuKT | None:
    chemin = CACHE / f"{nom}.npz"
    if not chemin.exists():
        return None
    z = np.load(chemin)
    parties = {}
    for partie in ("entrainement", "test"):
        bornes = np.concatenate([[0], np.cumsum(z[f"{partie}_long"])])
        q, c, r = z[f"{partie}_q"], z[f"{partie}_c"], z[f"{partie}_r"]
        parties[partie] = [Seq(eleve=int(e), q=q[a:b], c=c[a:b], r=r[a:b], pli=int(p))
                           for a, b, e, p in zip(bornes[:-1], bornes[1:], z[f"{partie}_eleve"], z[f"{partie}_pli"])]
    n_q, n_kc, k_max = (int(x) for x in z["meta"])
    return JeuKT(nom, n_q, n_kc, k_max, parties["entrainement"], parties["test"])


def charger_xes3g5m() -> JeuKT:
    jeu = _lire_cache("xes3g5m")
    if jeu is not None:
        return jeu
    dossier = DOSSIER_XES / "question_level"
    k_max = 6  # maximum observé de compétences par question
    app = _lire_xes(dossier / "train_valid_sequences_quelevel.csv", k_max)
    test = _lire_xes(dossier / "test_quelevel.csv", k_max)
    toutes = app + test
    n_q = int(max(s.q.max() for s in toutes)) + 1
    n_kc = int(max(s.c.max() for s in toutes)) + 1
    jeu = JeuKT("xes3g5m", n_q, n_kc, k_max, app, test)
    _sauver_cache("xes3g5m", jeu)
    return jeu


# ---------------------------------------------------------------- ASSISTments 2009


def charger_assist09(graine: int = 42) -> JeuKT:
    nom = f"assist09_g{graine}"
    jeu = _lire_cache(nom)
    if jeu is not None:
        return jeu
    import pandas as pd

    d = pd.read_csv(FICHIER_ASSIST, usecols=["order_id", "user_id", "problem_id", "skill_id", "correct"],
                    encoding="latin-1", low_memory=False)
    d = d.dropna(subset=["skill_id", "user_id", "problem_id", "correct"])
    d = d[d["correct"].isin([0, 1])]
    d["skill_id"] = d["skill_id"].astype(str).str.replace(r"\.0$", "", regex=True)
    d = d.sort_values(["user_id", "order_id"], kind="stable")
    taille = d.groupby("user_id")["order_id"].transform("size")
    d = d[taille >= 3]
    # identifiants contigus
    questions = {p: i for i, p in enumerate(sorted(d["problem_id"].unique()))}
    kcs_brutes = sorted({k for s in d["skill_id"].unique() for k in s.split("_")}, key=lambda x: int(x))
    kcs = {k: i for i, k in enumerate(kcs_brutes)}
    k_max = int(d["skill_id"].str.count("_").max()) + 1

    rng = np.random.default_rng(graine)
    eleves = np.array(sorted(d["user_id"].unique()))
    rng.shuffle(eleves)
    n_test = int(round(0.2 * len(eleves)))
    eleves_test = set(eleves[:n_test].tolist())
    reste = eleves[n_test:]
    pli_de = {u: i % N_PLIS for i, u in enumerate(reste)}

    app, test = [], []
    for u, g in d.groupby("user_id", sort=False):
        q = g["problem_id"].map(questions).to_numpy(np.int32)
        c = np.full((len(g), k_max), -1, dtype=np.int16)
        for i, s in enumerate(g["skill_id"].to_numpy()):
            ks = [kcs[k] for k in s.split("_")]
            c[i, : len(ks)] = ks
        r = g["correct"].to_numpy().astype(np.int8)
        if u in eleves_test:
            test.append(Seq(int(u), q, c, r, -1))
        else:
            for a in range(0, len(q), LONGUEUR):
                if len(q[a:a + LONGUEUR]) >= 3:
                    app.append(Seq(int(u), q[a:a + LONGUEUR], c[a:a + LONGUEUR], r[a:a + LONGUEUR], pli_de[u]))
    jeu = JeuKT(nom, len(questions), len(kcs), k_max, app, test)
    _sauver_cache(nom, jeu)
    return jeu


def charger(nom: str) -> JeuKT:
    if nom == "xes3g5m":
        return charger_xes3g5m()
    if nom == "assist09":
        return charger_assist09()
    raise ValueError(nom)


# ---------------------------------------------------------------- tenseurs


def vers_tenseurs(seqs: list[Seq], k_max: int, longueur: int = LONGUEUR) -> Tenseurs:
    """Sous-séquences d'entraînement/validation : position 0 non notée."""
    n = len(seqs)
    q = np.zeros((n, longueur), np.int32)
    c = np.zeros((n, longueur, k_max), np.int16)
    r = np.full((n, longueur), -1, np.int8)
    ev = np.zeros((n, longueur), bool)
    for i, s in enumerate(seqs):
        m = min(len(s.q), longueur)
        q[i, :m] = s.q[:m] + 1
        c[i, :m] = s.c[:m] + 1
        r[i, :m] = s.r[:m]
        ev[i, 1:m] = True
    return Tenseurs(q, c, r, ev, np.array([s.eleve for s in seqs], np.int64))


def fenetres(seqs: list[Seq], k_max: int, longueur: int = LONGUEUR, pas: int = PAS_FENETRE) -> Tenseurs:
    """Fenêtres de test : chaque interaction (sauf la toute première) est notée une seule fois.

    Première fenêtre [0, 200) : positions 1..199 notées. Fenêtres suivantes de 200
    interactions finissant `pas` plus loin : seules les `pas` dernières positions sont
    notées, avec donc 200 - pas à 199 interactions d'historique.
    """
    morceaux: list[tuple[Seq, int, int, int]] = []  # (seq, début, fin, première position notée)
    for s in seqs:
        n = len(s.q)
        fin = min(n, longueur)
        morceaux.append((s, 0, fin, 1))
        while fin < n:
            nouvelle = min(n, fin + pas)
            morceaux.append((s, nouvelle - longueur, nouvelle, fin))
            fin = nouvelle
    m = len(morceaux)
    q = np.zeros((m, longueur), np.int32)
    c = np.zeros((m, longueur, k_max), np.int16)
    r = np.full((m, longueur), -1, np.int8)
    ev = np.zeros((m, longueur), bool)
    el = np.zeros(m, np.int64)
    for i, (s, a, b, premiere) in enumerate(morceaux):
        L = b - a
        q[i, :L] = s.q[a:b] + 1
        c[i, :L] = s.c[a:b] + 1
        r[i, :L] = s.r[a:b]
        ev[i, premiere - a:L] = True
        el[i] = s.eleve
    return Tenseurs(q, c, r, ev, el)


# ---------------------------------------------------------------- démarrage à froid


def separer_questions(questions_vues: np.ndarray, graine: int,
                      parts: tuple[float, float] = (0.1, 0.2)) -> tuple[np.ndarray, np.ndarray]:
    """Tire au hasard des questions mises de côté : (validation froide, test froid).

    Le reste (≈ 70 %) est la banque « vue » : leurs interactions restent à l'entraînement.
    """
    rng = np.random.default_rng(graine)
    q = np.array(sorted(questions_vues))
    rng.shuffle(q)
    n_val, n_test = int(round(parts[0] * len(q))), int(round(parts[1] * len(q)))
    return np.sort(q[:n_val]), np.sort(q[n_val:n_val + n_test])


def retirer_questions(seqs: list[Seq], exclues: np.ndarray, min_long: int = 2) -> list[Seq]:
    """Supprime toutes les interactions dont la question est exclue (l'ordre est conservé)."""
    exclues = np.asarray(exclues)
    sortie = []
    for s in seqs:
        garde = ~np.isin(s.q, exclues)
        if garde.sum() >= min_long:
            sortie.append(Seq(s.eleve, s.q[garde], s.c[garde], s.r[garde], s.pli))
    return sortie


def restreindre_evaluation(t: Tenseurs, questions: np.ndarray, inclure: bool = True) -> Tenseurs:
    """Ne note que les positions dont la question cible est (ou n'est pas) dans `questions`."""
    dedans = np.isin(t.q - 1, np.asarray(questions)) & (t.q > 0)
    ev = t.evalue & (dedans if inclure else ~dedans)
    return Tenseurs(t.q, t.c, t.r, ev, t.eleve)
