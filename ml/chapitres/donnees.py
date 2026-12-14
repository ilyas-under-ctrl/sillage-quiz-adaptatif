"""Données du classifieur de chapitre : questions, variantes de texte, groupes et plis.

Chaque question de data/questions porte un chapitre (M01..M16, P01..P14, C01..C07) choisi par le
modèle d'extraction : étiquette « argent », pas encore relue par un humain.

Plis : validation croisée à 5 plis GROUPÉS et STRATIFIÉS (StratifiedGroupKFold). Un groupe réunit
  - les doublons de data/embeddings/analyse.json (similarité >= 0,98 sur l'énoncé seul, par
    exemple la même question dans les épreuves SM et SE) ;
  - les questions d'un même exercice (même `groupe` dans le même sujet) : elles partagent un
    contexte, donc la variante « + contexte » fuirait d'un pli à l'autre sans ce regroupement.
Un groupe entier tombe toujours dans un seul pli.

Usage : python -m ml.chapitres.donnees   (affiche la distribution des étiquettes et les plis)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("HF_HOME", str(ROOT / "ml" / "cache_hf"))  # jamais ~/.cache/huggingface

from ml.astuces import commun as C  # noqa: E402  (union-find des groupes, réutilisé tel quel)

QUESTIONS = ROOT / "data" / "questions"
REFERENTIEL = ROOT / "data" / "referentiel" / "chapitres.json"
ANALYSE = ROOT / "data" / "embeddings" / "analyse.json"
NPZ_E5 = ROOT / "data" / "embeddings" / "questions.npz"
CACHE = ROOT / "ml" / "sorties" / "cache" / "chapitres"
RESULTATS = ROOT / "ml" / "sorties" / "resultats"
MODELES = ROOT / "ml" / "sorties" / "modeles" / "chapitres"
CORRECTIONS = ROOT / "data" / "registre" / "corrections.jsonl"

N_PLIS = 5
PETIT = 5  # chapitres à moins de 5 questions : évalués, mais signalés
VARIANTES = ("enonce", "enonce_options", "complet")
PREFIXE_MATIERE = {"mathematiques": "M", "physique": "P", "chimie": "C"}


# ---------------------------------------------------------------- référentiel


def chapitres_referentiel() -> list[str]:
    """Les 37 codes du programme, dans l'ordre du référentiel (même ceux sans question, comme C01 :
    une correction humaine peut y envoyer une question)."""
    d = json.loads(REFERENTIEL.read_text(encoding="utf-8"))
    return [c["id"] for chap in d["matieres"].values() for c in chap]


def noms_chapitres() -> dict[str, str]:
    d = json.loads(REFERENTIEL.read_text(encoding="utf-8"))
    return {c["id"]: c["nom"] for chap in d["matieres"].values() for c in chap}


def matiere_du_chapitre(code: str) -> str:
    return {v: k for k, v in PREFIXE_MATIERE.items()}[code[0]]


# ---------------------------------------------------------------- questions et textes


def charger_questions() -> list[dict]:
    """Toutes les questions non rejetées, triées par clé."""
    questions = []
    for f in sorted(QUESTIONS.rglob("*.json")):
        questions.extend(q for q in json.loads(f.read_text(encoding="utf-8")).get("questions", [])
                         if q.get("statut") != "rejete")
    return sorted(questions, key=lambda q: q["id"])


def _propre(t: str) -> str:
    return re.sub(r"\s+", " ", t.replace("\\dfrac", "\\frac")).strip()


def texte(q: dict, variante: str = "complet") -> str:
    """enonce : énoncé seul ; enonce_options : + propositions ; complet : contexte + énoncé +
    propositions (l'ordre de pipeline/plongements.py) ; enonce_dabord : énoncé + propositions +
    contexte (pour l'encodeur affiné : une troncature coupe le contexte, pas la question)."""
    enonce = q.get("enonce") or ""
    options = " ; ".join(q.get("options") or [])
    contexte = q.get("contexte") or ""
    morceaux = {
        "enonce": [enonce],
        "enonce_options": [enonce, options],
        "complet": [contexte, enonce, options],
        "enonce_dabord": [enonce, options, contexte],
    }[variante]
    return _propre(" ".join(m for m in morceaux if m))


def sujet(cle: str) -> str:
    return cle.rsplit("-q", 1)[0]


# ---------------------------------------------------------------- groupes et plis


def doublons() -> list[tuple[str, str]]:
    return [(x["a"], x["b"]) for x in json.loads(ANALYSE.read_text(encoding="utf-8"))["doublons"]]


def groupes(questions: list[dict], paires: list[tuple[str, str]] | None = None) -> np.ndarray:
    """Composantes connexes : doublons + questions d'un même exercice (le `groupe` n'est unique
    qu'à l'intérieur d'un sujet : on le préfixe par le sujet)."""
    cles = [q["id"] for q in questions]
    exercice = {q["id"]: f"{sujet(q['id'])}/{q['groupe']}" for q in questions if q.get("groupe")}
    return C.groupes_questions(cles, doublons() if paires is None else paires, exercice)


def plis(y: np.ndarray, grp: np.ndarray, n_plis: int = N_PLIS, graine: int = 0) -> np.ndarray:
    """Numéro de pli de chaque question (StratifiedGroupKFold). Les classes à un seul exemple
    déclenchent un avertissement de scikit-learn, sans conséquence : elles sont évaluées une fois."""
    import warnings

    from sklearn.model_selection import StratifiedGroupKFold

    pli = np.full(len(y), -1)
    skf = StratifiedGroupKFold(n_splits=n_plis, shuffle=True, random_state=graine)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        for p, (_, te) in enumerate(skf.split(np.zeros(len(y)), y, grp)):
            pli[te] = p
    return pli


def separation_interne(idx: np.ndarray, y: np.ndarray, grp: np.ndarray, graine: int = 17) -> tuple[np.ndarray, np.ndarray]:
    """Validation interne (1/5 des groupes) tirée des seuls indices d'entraînement : choix des
    hyperparamètres et arrêt précoce, sans jamais regarder le pli de test."""
    p = plis(y[idx], grp[idx], N_PLIS, graine)
    return idx[p != 0], idx[p == 0]


# ---------------------------------------------------------------- jeu de données


class Jeu:
    """Questions, étiquettes (indices dans les 37 codes), matières, groupes et plis."""

    def __init__(self, questions: list[dict] | None = None, etiquettes: dict[str, str] | None = None):
        self.questions = questions if questions is not None else charger_questions()
        self.codes = chapitres_referentiel()
        self.cles = [q["id"] for q in self.questions]
        chap = [(etiquettes or {}).get(q["id"], q["chapitre"]) for q in self.questions]
        self.y = np.array([self.codes.index(c) for c in chap])
        self.matieres = np.array([q["matiere"] for q in self.questions])
        # matière de chaque colonne : sert au masque « dans la matière connue »
        self.matiere_col = np.array([matiere_du_chapitre(c) for c in self.codes])
        self._groupes = None
        self._plis = None

    def __len__(self) -> int:
        return len(self.cles)

    @property
    def groupes(self) -> np.ndarray:
        if self._groupes is None:
            self._groupes = groupes(self.questions)
        return self._groupes

    @property
    def plis(self) -> np.ndarray:
        if self._plis is None:
            self._plis = plis(self.y, self.groupes)
        return self._plis

    def textes(self, variante: str = "complet") -> list[str]:
        return [texte(q, variante) for q in self.questions]

    def masque_matiere(self) -> np.ndarray:
        """(n, 37) booléen : colonnes autorisées quand la matière de la question est connue."""
        return self.matieres[:, None] == self.matiere_col[None, :]

    def distribution(self) -> list[dict]:
        compte = Counter(self.codes[i] for i in self.y)
        noms = noms_chapitres()
        return [{"chapitre": c, "nom": noms[c], "matiere": matiere_du_chapitre(c), "questions": compte.get(c, 0),
                 "part": round(compte.get(c, 0) / len(self), 4), "petit": compte.get(c, 0) < PETIT}
                for c in self.codes]


# ---------------------------------------------------------------- plongements e5 gelés


def plongements_pipeline(cles: list[str]) -> np.ndarray:
    """Plongements multilingual-e5-base de pipeline/plongements.py (contexte + énoncé + options,
    préfixe « passage: », dollars retirés), dans l'ordre de `cles`."""
    d = np.load(NPZ_E5, allow_pickle=False)
    meta = json.loads(str(d["meta"]))
    index = {c: i for i, c in enumerate(meta["cles"])}
    manque = [c for c in cles if c not in index]
    if manque:
        raise SystemExit(f"{len(manque)} questions absentes de questions.npz : relancer pipeline/plongements.py")
    return d["vecteurs"][[index[c] for c in cles]].astype(np.float32)


def encoder_cpu(textes: list[str], nom_modele: str = "intfloat/multilingual-e5-base", prefixe: str = "passage: ",
                max_len: int = 512, lot: int = 8, etiquette: str = "textes", cache: bool = True) -> np.ndarray:
    """Plongements e5 (moyenne masquée, normalisés), TOUJOURS sur CPU (le GPU local est pris),
    mis en cache par contenu dans ml/sorties/cache/chapitres."""
    CACHE.mkdir(parents=True, exist_ok=True)
    empreinte = hashlib.sha1(json.dumps([nom_modele, prefixe, max_len, textes], ensure_ascii=False)
                             .encode("utf-8")).hexdigest()[:16]
    fichier = CACHE / f"{etiquette}_{nom_modele.split('/')[-1]}_{empreinte}.npy"
    if cache and fichier.exists():
        return np.load(fichier)
    import torch
    from transformers import AutoModel, AutoTokenizer

    torch.set_num_threads(4)
    tok = AutoTokenizer.from_pretrained(nom_modele)
    modele = AutoModel.from_pretrained(nom_modele).to("cpu").eval()
    ordre = np.argsort([len(t) for t in textes])
    sortie = np.zeros((len(textes), modele.config.hidden_size), np.float32)
    with torch.inference_mode():
        for i in range(0, len(textes), lot):
            idx = ordre[i:i + lot]
            e = tok([prefixe + textes[j] for j in idx], padding=True, truncation=True, max_length=max_len,
                    return_tensors="pt")
            h = modele(**e).last_hidden_state
            m = e["attention_mask"].unsqueeze(-1).float()
            sortie[idx] = torch.nn.functional.normalize((h * m).sum(1) / m.sum(1), dim=-1).numpy()
    del modele
    if cache:
        np.save(fichier, sortie)
    return sortie


def ecrire_json(chemin: Path, objet) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(objet, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    jeu = Jeu()
    g = jeu.groupes
    tailles = Counter(g)
    print(f"{len(jeu)} questions, {len(set(g))} groupes (plus gros : {max(tailles.values())} questions), "
          f"{len(set(jeu.y))} chapitres présents sur {len(jeu.codes)}")
    for d in jeu.distribution():
        print(f"  {d['chapitre']} {d['questions']:4d} {'(petit)' if d['petit'] else '':8s} {d['nom']}")
    p = jeu.plis
    print("questions par pli :", np.bincount(p).tolist())
    # contrôle : aucun groupe à cheval sur deux plis
    assert all(len(set(p[g == k])) == 1 for k in set(g))


if __name__ == "__main__":
    main()
