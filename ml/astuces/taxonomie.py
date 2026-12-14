"""Tâche A — induction d'une taxonomie d'astuces à partir des noms libres (étiquettes argent).

1. Les 5 012 mentions d'astuces (data/astuces/astuces.json) sont regroupées par nom normalisé
   (casse, accents, ponctuation) au sein d'une famille de matière (maths / physique-chimie) :
   ce sont les « unités » que l'on regroupe ensuite.
2. Représentations comparées d'une unité : TF-IDF mots et caractères, sur le nom seul et sur
   nom + description ; plongements multilingual-e5-base et multilingual-e5-large, sur le nom et
   sur nom + description (moyenne des mentions, puis renormalisation).
3. Regroupements comparés, toujours à l'intérieur d'une famille : agglomératif (cosinus, lien
   moyen, balayage du seuil de distance), HDBSCAN (distances précalculées), k-means (balayage de k).
4. Évaluation : métriques internes (nombre de groupes, astuces couvrant >= 3 questions,
   couverture des mentions, silhouette dans l'espace propre et dans un espace de référence commun)
   et, quand l'étalon existe, précision / rappel / F1 par paires « même astuce » contre des paires
   étiquetées par des annotateurs indépendants (estimateur pondéré par strate de tirage).

Les paires à étiqueter sont tirées SANS regarder aucun regroupement : strates de similarité
calculées sur trois représentations indépendantes (TF-IDF caractères, e5-base, e5-large), une paire
étant « haute » si l'une d'elles la classe très haut.

Usage (depuis la racine) :
  python -m ml.astuces.taxonomie                    # balayage + paires + taxonomie provisoire
  python -m ml.astuces.taxonomie --gold chemin.json # + F1 par paires, choix, export final
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy import sparse

from ml.astuces import commun as C

PAIRES = C.ROOT / "ml" / "astuces" / "paires_a_etiqueter.json"
PAIRES_META = C.ROOT / "ml" / "astuces" / "paires_meta.json"
TAXONOMIE = C.ROOT / "data" / "astuces" / "taxonomie.json"
ETIQUETTES = C.ROOT / "data" / "astuces" / "etiquettes.json"
TAXO_PROVISOIRE = C.RESULTATS / "taxonomie_provisoire.json"
ETIQ_PROVISOIRES = C.RESULTATS / "etiquettes_provisoires.json"

MIN_QUESTIONS = 3          # une astuce de la taxonomie couvre au moins 3 questions
GRANULARITE = (80, 250)    # nombre d'astuces visé (>= 3 questions chacune)
STRATES = {"haute": 0.9995, "moyenne": 0.995}  # rangs centiles (max sur les représentations)
TAILLES_STRATES = {"haute": 140, "moyenne": 100, "aleatoire": 60}
REP_STRATES = ("tfidf_car_nomdesc", "e5b_nomdesc", "e5l_nomdesc")
REP_REFERENCE = "e5l_nomdesc"  # espace commun pour comparer les silhouettes entre représentations

MOTS_VIDES = ("a au aux avec d de des du en et l la le les par pour sur un une dans ou on se sa son "
              "ses qui que est").split()


# ---------------------------------------------------------------- unités


@dataclass
class Unite:
    cle: str                     # famille|nom normalisé
    famille: str
    norme: str
    noms: Counter = field(default_factory=Counter)
    mentions: list[dict] = field(default_factory=list)

    @property
    def nom(self) -> str:
        return self.noms.most_common(1)[0][0]

    @property
    def questions(self) -> set[str]:
        return {m["cle"] for m in self.mentions}

    @property
    def description(self) -> str:
        """Description de la première mention portant le nom le plus fréquent (rôle clé d'abord)."""
        candidats = [m for m in self.mentions if m["nom"] == self.nom]
        candidats.sort(key=lambda m: m["role"] != "cle")
        return candidats[0]["description"]


def construire_unites(astuces: dict, questions: dict) -> list[Unite]:
    unites: dict[str, Unite] = {}
    for cle_q, fiche in astuces.items():
        q = questions.get(cle_q)
        if q is None:
            continue
        fam = C.famille(q["matiere"])
        for a in fiche.get("astuces", []):
            norme = C.normaliser(a.get("nom", ""))
            if not norme:
                continue
            k = f"{fam}|{norme}"
            u = unites.setdefault(k, Unite(k, fam, norme))
            u.noms[a["nom"].strip()] += 1
            u.mentions.append({"cle": cle_q, "nom": a["nom"].strip(), "description": a.get("description") or "",
                               "role": a.get("role") or "routine", "chapitre": q["chapitre"],
                               "matiere": q["matiere"]})
    return sorted(unites.values(), key=lambda u: u.cle)


# ---------------------------------------------------------------- représentations


def _matrice_agregation(unites: list[Unite]) -> tuple[sparse.csr_matrix, list[tuple[int, dict]]]:
    """Matrice unités × mentions (moyenne) pour passer des vecteurs de mentions aux unités."""
    lignes, colonnes, mentions = [], [], []
    for i, u in enumerate(unites):
        for m in u.mentions:
            lignes.append(i)
            colonnes.append(len(mentions))
            mentions.append((i, m))
    A = sparse.csr_matrix((np.ones(len(lignes)), (lignes, colonnes)), shape=(len(unites), len(mentions)))
    return A, mentions


def _normer(X):
    from sklearn.preprocessing import normalize
    return normalize(X, norm="l2")


def representations(unites: list[Unite], avec_e5l: bool = True) -> dict[str, object]:
    """Chaque représentation : une matrice (unités × d), lignes de norme 1, creuse ou dense."""
    A, mentions = _matrice_agregation(unites)
    noms = [u.nom for u in unites]
    textes_mentions = [f"{m['nom']} : {m['description']}" for _, m in mentions]
    reps: dict[str, object] = {}

    # e5 d'abord : sous Windows, lancer torch (OpenMP) après scikit-learn/scipy a planté
    # (segmentation fault) ; dans cet ordre, rien. Préfixe « query: » des deux côtés : tâche
    # symétrique (similarité entre deux noms).
    for cle_modele in ("e5b", "e5l") if avec_e5l else ("e5b",):
        reps[f"{cle_modele}_nom"] = C.encoder(noms, cle_modele, "query: ", max_len=64, lot=16,
                                              etiquette="noms_astuces")
        Em = C.encoder(textes_mentions, cle_modele, "query: ", max_len=160, lot=8, etiquette="mentions_astuces")
        reps[f"{cle_modele}_nomdesc"] = np.asarray(A @ Em)

    from sklearn.feature_extraction.text import TfidfVectorizer

    mots = dict(analyzer="word", ngram_range=(1, 2), strip_accents="unicode", lowercase=True,
                sublinear_tf=True, stop_words=MOTS_VIDES, token_pattern=r"(?u)\b\w+\b")
    cars = dict(analyzer="char_wb", ngram_range=(3, 5), strip_accents="unicode", lowercase=True,
                sublinear_tf=True, min_df=2)
    for nom_rep, params in (("tfidf_mot", mots), ("tfidf_car", cars)):
        reps[f"{nom_rep}_nom"] = _normer(TfidfVectorizer(**params).fit_transform(noms))
        Xm = _normer(TfidfVectorizer(**params).fit_transform(textes_mentions))
        reps[f"{nom_rep}_nomdesc"] = _normer(A @ Xm).tocsr()
    for cle_modele in ("e5b", "e5l") if avec_e5l else ("e5b",):
        reps[f"{cle_modele}_nomdesc"] = _normer(reps[f"{cle_modele}_nomdesc"]).astype(np.float32)
    return {k: reps[k] for k in sorted(reps)}


def similarites(X, idx: np.ndarray) -> np.ndarray:
    Xf = X[idx]
    S = Xf @ Xf.T
    S = S.toarray() if sparse.issparse(S) else np.asarray(S)
    return np.clip(S.astype(np.float64), -1.0, 1.0)


# ---------------------------------------------------------------- regroupements


def _distances(S: np.ndarray) -> np.ndarray:
    D = np.clip(1.0 - S, 0.0, 2.0)
    np.fill_diagonal(D, 0.0)
    return (D + D.T) / 2


def seuils_agglo(D: np.ndarray, n: int = 14) -> np.ndarray:
    """Grille géométrique entre des quantiles de la distance au plus proche voisin."""
    Dn = D + np.eye(len(D)) * 9
    pp = Dn.min(1)
    bas = max(np.quantile(pp, 0.05), 1e-3)
    haut = min(max(np.quantile(pp, 0.98) * 1.6, bas * 4), 1.5)
    return np.geomspace(bas, haut, n)


def agglomeratif(D: np.ndarray, seuils) -> dict[float, np.ndarray]:
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform
    Z = linkage(squareform(D, checks=False), method="average")
    return {float(t): fcluster(Z, t, criterion="distance") - 1 for t in seuils}


def hdbscan(D: np.ndarray, min_taille: int) -> np.ndarray:
    from sklearn.cluster import HDBSCAN
    lab = HDBSCAN(metric="precomputed", min_cluster_size=min_taille, min_samples=1,
                  copy=True).fit_predict(D.astype(np.float64))
    return bruit_en_singletons(lab)


def kmeans(X, k: int) -> np.ndarray:
    from sklearn.cluster import KMeans
    return KMeans(n_clusters=k, n_init=3, random_state=0).fit_predict(X)


def bruit_en_singletons(lab: np.ndarray) -> np.ndarray:
    """Le bruit HDBSCAN (-1) devient autant de groupes singletons : jamais « même astuce »."""
    lab = np.asarray(lab).copy()
    bruit = lab < 0
    lab[bruit] = lab.max(initial=-1) + 1 + np.arange(bruit.sum())
    return lab


# ---------------------------------------------------------------- métriques


def metriques_internes(unites: list[Unite], lab: np.ndarray) -> dict:
    """Granularité et couverture mesurées en questions (pas en unités)."""
    questions_par_groupe: dict[int, set] = defaultdict(set)
    mentions_par_groupe: Counter = Counter()
    cles_par_groupe: Counter = Counter()
    for u, g in zip(unites, lab):
        questions_par_groupe[g] |= u.questions
        mentions_par_groupe[g] += len(u.mentions)
        cles_par_groupe[g] += sum(m["role"] == "cle" for m in u.mentions)
    retenus = {g for g, qs in questions_par_groupe.items() if len(qs) >= MIN_QUESTIONS}
    n_m = sum(mentions_par_groupe.values())
    n_c = sum(cles_par_groupe.values())
    return {"groupes": len(questions_par_groupe), "astuces_3q": len(retenus),
            "couverture_mentions": sum(mentions_par_groupe[g] for g in retenus) / max(n_m, 1),
            "couverture_cles": sum(cles_par_groupe[g] for g in retenus) / max(n_c, 1)}


def silhouette(D: np.ndarray, lab: np.ndarray) -> float:
    from sklearn.metrics import silhouette_score
    k = len(np.unique(lab))
    if k < 2 or k >= len(lab):
        return float("nan")
    return float(silhouette_score(D, lab, metric="precomputed"))


def metriques_paires(lab_par_unite: dict[str, int], gold: list[dict]) -> dict:
    """Précision / rappel / F1 de « même groupe » contre l'étalon. Chaque paire porte le poids de
    sa strate (population / échantillon) : l'estimation vaut pour toutes les paires de la famille,
    pas seulement pour l'échantillon, qui sur-représente les paires très similaires.
    Une unité absente du regroupement compte comme singleton."""
    res = {}
    for pondere in (False, True):
        vp = fp = fn = 0.0
        for p in gold:
            w = p.get("poids", 1.0) if pondere else 1.0
            la, lb = lab_par_unite.get(p["a"]), lab_par_unite.get(p["b"])
            predit = la is not None and la == lb
            if predit and p["meme"]:
                vp += w
            elif predit:
                fp += w
            elif p["meme"]:
                fn += w
        prec = vp / (vp + fp) if vp + fp else 0.0
        rap = vp / (vp + fn) if vp + fn else 0.0
        f1 = 2 * prec * rap / (prec + rap) if prec + rap else 0.0
        suf = "_pond" if pondere else ""
        res |= {f"precision{suf}": prec, f"rappel{suf}": rap, f"f1{suf}": f1}
    res["n_paires"] = len(gold)
    return res


# ---------------------------------------------------------------- paires à étiqueter


def _rang_centile(v: np.ndarray) -> np.ndarray:
    r = np.empty(len(v))
    r[np.argsort(v, kind="stable")] = np.arange(len(v))
    return r / max(len(v) - 1, 1)


def echantillonner_paires(unites: list[Unite], reps: dict, graine: int = 0,
                          tailles: dict[str, int] | None = None) -> tuple[list[dict], dict]:
    """Paires d'unités distinctes d'une même famille, stratifiées par similarité. Le score d'une
    paire est le MAX des rangs centiles sur plusieurs représentations : une paire qu'une seule
    représentation juge proche est quand même candidate (moins de biais vers une représentation).
    Retourne (paires pour les annotateurs, méta : strate, poids, similarités)."""
    tailles = tailles or TAILLES_STRATES
    rng = np.random.default_rng(graine)
    noms_reps = [r for r in REP_STRATES if r in reps]
    fams = sorted({u.famille for u in unites})
    idx_fam = {f: np.array([i for i, u in enumerate(unites) if u.famille == f]) for f in fams}
    n_paires = {f: len(idx_fam[f]) * (len(idx_fam[f]) - 1) // 2 for f in fams}
    total = sum(n_paires.values())
    tirage, meta = [], {}
    for f in fams:
        idx = idx_fam[f]
        iu, ju = np.triu_indices(len(idx), 1)
        sims = {r: similarites(reps[r], idx)[iu, ju].astype(np.float32) for r in noms_reps}
        score = np.max([_rang_centile(s) for s in sims.values()], axis=0)
        strate = np.where(score >= STRATES["haute"], "haute",
                          np.where(score >= STRATES["moyenne"], "moyenne", "aleatoire"))
        for nom_s, taille in tailles.items():
            pop = np.flatnonzero(strate == nom_s)
            n = min(len(pop), max(1, round(taille * n_paires[f] / total)))
            choix = rng.choice(pop, size=n, replace=False)
            for c in choix:
                a, b = unites[idx[iu[c]]], unites[idx[ju[c]]]
                tirage.append((f, nom_s, len(pop) / n, a, b, {r: round(float(s[c]), 4) for r, s in sims.items()}))
        del sims, score, strate
    ordre = rng.permutation(len(tirage))  # mélangées : l'annotateur ne voit pas la strate
    paires = []
    for k, t in enumerate(ordre):
        f, nom_s, poids, a, b, s = tirage[t]
        pid = f"p{k + 1:03d}"

        def fiche(u: Unite) -> dict:
            return {"cle": u.cle, "nom": u.nom, "description": u.description,
                    "matiere": Counter(m["matiere"] for m in u.mentions).most_common(1)[0][0],
                    "chapitres": sorted({m["chapitre"] for m in u.mentions}),
                    "autres_noms": [n for n, _ in u.noms.most_common(4) if n != u.nom][:3]}

        paires.append({"id": pid, "famille": f, "a": fiche(a), "b": fiche(b), "etiquette": None})
        meta[pid] = {"strate": nom_s, "poids": round(poids, 3), "similarites": s, "a": a.cle, "b": b.cle}
    return paires, meta


def lire_gold(chemin: Path, meta: dict) -> tuple[list[dict], dict]:
    """Accepte le fichier de paires rempli : « etiquette » = "meme"/"differente" (ou booléen),
    ou une liste d'étiquettes (une par annotateur) -> vote majoritaire, égalités écartées."""
    brut = json.loads(Path(chemin).read_text(encoding="utf-8"))
    vrai = {"meme", "même", "same", "oui", "1", "true"}

    def b(x) -> bool | None:
        if x is None:
            return None
        return x if isinstance(x, bool) else str(x).strip().lower() in vrai

    gold, accords = [], []
    for p in brut:
        e = p.get("etiquette", p.get("etiquettes"))
        if isinstance(e, list):
            votes = [b(x) for x in e if b(x) is not None]
            if len(votes) >= 2:
                accords.append(votes[:2])
            if not votes or votes.count(True) * 2 == len(votes):
                continue
            meme = votes.count(True) * 2 > len(votes)
        else:
            meme = b(e)
            if meme is None:
                continue
        m = meta.get(p["id"], {})
        gold.append({"id": p["id"], "a": m.get("a", p["a"]["cle"]), "b": m.get("b", p["b"]["cle"]),
                     "meme": meme, "poids": m.get("poids", 1.0), "strate": m.get("strate")})
    info = {"paires": len(gold), "meme": sum(g["meme"] for g in gold)}
    if accords:
        a = np.array(accords, dtype=float)
        po = float(np.mean(a[:, 0] == a[:, 1]))
        pe = float(a[:, 0].mean() * a[:, 1].mean() + (1 - a[:, 0].mean()) * (1 - a[:, 1].mean()))
        info |= {"accord_brut": po, "kappa_cohen": (po - pe) / (1 - pe) if pe < 1 else float("nan")}
    return gold, info


# ---------------------------------------------------------------- balayage


def balayer(unites: list[Unite], reps: dict, gold: list[dict] | None = None) -> tuple[list[dict], dict]:
    """Toutes les combinaisons représentation × méthode × paramètre, familles regroupées.
    Retourne les lignes de résultats et les étiquettes de chaque configuration."""
    fams = sorted({u.famille for u in unites})
    idx_fam = {f: np.array([i for i, u in enumerate(unites) if u.famille == f]) for f in fams}
    D_ref = {f: _distances(similarites(reps[REP_REFERENCE], idx_fam[f])) for f in fams} \
        if REP_REFERENCE in reps else None
    lignes, etiquettes = [], {}
    for nom_rep, X in reps.items():
        t0 = time.time()
        configs: dict[tuple[str, str], dict[str, np.ndarray]] = defaultdict(dict)
        D_f = {}
        for f in fams:
            idx = idx_fam[f]
            D = _distances(similarites(X, idx))
            D_f[f] = D
            # La grille de seuils dépend de la famille (distances calibrées sur chacune) : les
            # configurations sont appariées par rang dans la grille, seuils réels dans le libellé.
            for r, (t, lab) in enumerate(agglomeratif(D, seuils_agglo(D)).items()):
                configs[("agglomeratif", f"rang={r:02d}")][f] = lab
                configs[("agglomeratif", f"rang={r:02d}")][f"seuil_{f}"] = t
            for m in (2, 3, 5, 8):
                configs[("hdbscan", f"min_taille={m}")][f] = hdbscan(D, m)
            for frac in (0.05, 0.1, 0.15, 0.25, 0.35, 0.5):
                configs[("kmeans", f"k={frac:.2f}n")][f] = kmeans(X[idx], max(2, int(frac * len(idx))))
        for (methode, libelle), labs in configs.items():
            if methode == "agglomeratif":
                libelle += " (" + ",".join(f"{f}:{labs[f'seuil_{f}']:.3f}" for f in fams) + ")"
            lab_global = np.zeros(len(unites), int)
            decalage, sil, sil_ref, poids = 0, [], [], []
            for f in fams:
                lab = labs[f]
                lab_global[idx_fam[f]] = lab + decalage
                decalage += int(lab.max()) + 1
                sil.append(silhouette(D_f[f], lab))
                sil_ref.append(silhouette(D_ref[f], lab) if D_ref else float("nan"))
                poids.append(len(lab))
            ligne = {"representation": nom_rep, "methode": methode, "parametre": libelle,
                     **metriques_internes(unites, lab_global),
                     "silhouette": float(np.average(sil, weights=poids)),
                     "silhouette_ref": float(np.average(sil_ref, weights=poids))}
            ligne["dans_granularite"] = GRANULARITE[0] <= ligne["astuces_3q"] <= GRANULARITE[1]
            if gold:
                ligne |= metriques_paires({u.cle: int(g) for u, g in zip(unites, lab_global)}, gold)
            lignes.append(ligne)
            etiquettes[(nom_rep, methode, libelle)] = lab_global
        print(f"  {nom_rep}: {len(configs)} configurations en {time.time() - t0:.0f} s", flush=True)
    return lignes, etiquettes


def choisir(lignes: list[dict], critere: str) -> dict:
    """Meilleure configuration selon `critere` parmi celles dans la fenêtre de granularité."""
    candidates = [l for l in lignes if l["dans_granularite"]] or lignes
    return max(candidates, key=lambda l: (np.nan_to_num(l[critere], nan=-1), l["couverture_mentions"]))


# ---------------------------------------------------------------- export


def exporter(unites: list[Unite], lab: np.ndarray, X, chemin_taxo: Path, chemin_etiq: Path, config: dict) -> dict:
    """Astuces (>= 3 questions) avec nom canonique = nom brut le plus fréquent (égalité : médoïde),
    et correspondance question -> identifiants (rôle clé d'abord, longue traîne en « autre »)."""
    groupes: dict[int, list[int]] = defaultdict(list)
    for i, g in enumerate(lab):
        groupes[int(g)].append(i)
    astuces, id_de_groupe = [], {}
    retenus = []
    for g, membres in groupes.items():
        qs = set().union(*(unites[i].questions for i in membres))
        if len(qs) >= MIN_QUESTIONS:
            retenus.append((g, membres, qs))
    compteur = Counter()
    retenus.sort(key=lambda t: (unites[t[1][0]].famille, -len(t[2]), unites[t[1][0]].cle))
    for g, membres, qs in retenus:
        fam = unites[membres[0]].famille
        compteur[fam] += 1
        ident = f"{fam}-{compteur[fam]:03d}"
        id_de_groupe[g] = ident
        Xg = X[membres]
        S = Xg @ Xg.T
        S = S.toarray() if sparse.issparse(S) else np.asarray(S)
        centralite = S.mean(1)
        noms = Counter()
        for i in membres:
            noms.update(unites[i].noms)
        meilleur = max(range(len(membres)),
                       key=lambda k: (sum(unites[membres[k]].noms.values()), centralite[k]))
        canon = unites[membres[meilleur]]
        chapitres = Counter(m["chapitre"] for i in membres for m in unites[i].mentions)
        astuces.append({"id": ident, "nom": canon.nom, "description": canon.description, "famille": fam,
                        "effectif": len(qs), "mentions": sum(len(unites[i].mentions) for i in membres),
                        "noms_bruts": [n for n, _ in noms.most_common(8)],
                        "chapitres": dict(chapitres.most_common())})
    etiquettes: dict[str, list[dict]] = defaultdict(list)
    for i, u in enumerate(unites):
        ident = id_de_groupe.get(int(lab[i]))
        for m in u.mentions:
            etiquettes[m["cle"]].append({"id": ident or "autre", "role": m["role"], "nom": m["nom"]})
    propres = {}
    for cle, liste in etiquettes.items():
        liste.sort(key=lambda e: e["role"] != "cle")
        vus, garde = set(), []
        for e in liste:
            if e["id"] != "autre" and e["id"] in vus:
                continue
            vus.add(e["id"])
            garde.append(e if e["id"] == "autre" else {"id": e["id"], "role": e["role"]})
        propres[cle] = garde
    C.ecrire_json(chemin_taxo, {"configuration": config, "min_questions": MIN_QUESTIONS, "astuces": astuces})
    C.ecrire_json(chemin_etiq, dict(sorted(propres.items())))
    n_autre = sum(e["id"] == "autre" for l in propres.values() for e in l)
    n_tot = sum(len(l) for l in propres.values())
    return {"astuces": len(astuces), "questions": len(propres), "etiquettes_autre": n_autre, "etiquettes": n_tot}


# ---------------------------------------------------------------- programme


def ecrire_csv(chemin: Path, lignes: list[dict]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    cles = list(dict.fromkeys(k for l in lignes for k in l))
    with chemin.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cles)
        w.writeheader()
        for l in lignes:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in l.items()})


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--gold", type=Path, help="paires étiquetées par les annotateurs")
    p.add_argument("--sans-e5l", action="store_true", help="ne pas utiliser multilingual-e5-large")
    p.add_argument("--regenerer-paires", action="store_true",
                   help="réécrire les paires (à ne pas faire une fois envoyées aux annotateurs)")
    args = p.parse_args()
    t0 = time.time()

    unites = construire_unites(C.charger_astuces(), C.charger_questions())
    n_mentions = sum(len(u.mentions) for u in unites)
    n_bruts = len({(u.famille, n) for u in unites for n in u.noms})
    print(f"{n_mentions} mentions, {n_bruts} noms bruts distincts -> {len(unites)} noms normalisés "
          f"({Counter(u.famille for u in unites)})", flush=True)
    reps = representations(unites, avec_e5l=not args.sans_e5l)
    print(f"représentations prêtes ({time.time() - t0:.0f} s)", flush=True)

    if args.regenerer_paires or not PAIRES.exists():
        paires, meta = echantillonner_paires(unites, reps)
        C.ecrire_json(PAIRES, paires)
        C.ecrire_json(PAIRES_META, meta)
        print(f"{len(paires)} paires à étiqueter -> {PAIRES.relative_to(C.ROOT)} "
              f"({Counter(m['strate'] for m in meta.values())})", flush=True)
    meta = json.loads(PAIRES_META.read_text(encoding="utf-8"))

    gold, info_gold = (lire_gold(args.gold, meta) if args.gold else (None, {}))
    if gold:
        print(f"étalon : {info_gold}", flush=True)
    lignes, etiquettes = balayer(unites, reps, gold)
    ecrire_csv(C.RESULTATS / "balayage_taxonomie.csv", lignes)

    if gold:
        choix = choisir(lignes, "f1_pond")
        cible = (TAXONOMIE, ETIQUETTES)
    else:
        # Provisoire, faute d'étalon : agglomératif sur la représentation de référence, la
        # configuration dans la fenêtre de granularité qui a la meilleure silhouette de référence.
        cands = [l for l in lignes if l["representation"] == REP_REFERENCE and l["methode"] == "agglomeratif"] \
            or [l for l in lignes if l["methode"] == "agglomeratif"]
        choix = choisir(cands, "silhouette_ref")
        cible = (TAXO_PROVISOIRE, ETIQ_PROVISOIRES)
    lab = etiquettes[(choix["representation"], choix["methode"], choix["parametre"])]
    bilan = exporter(unites, lab, reps[choix["representation"]], *cible,
                     config={k: choix[k] for k in ("representation", "methode", "parametre")}
                     | {"provisoire": not gold, "gold": info_gold})
    print(f"configuration retenue : {choix}")
    print(f"export : {bilan} -> {cible[0].relative_to(C.ROOT)}")
    print(f"durée totale : {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
