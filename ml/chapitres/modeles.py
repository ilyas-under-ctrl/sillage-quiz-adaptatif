"""Modèles du classifieur de chapitre, du plus simple au plus riche. Tous renvoient une matrice de
probabilités (n, 37) dans l'ordre des codes du référentiel, pour être comparés avec les mêmes
métriques.

Entrées : un dict de tableaux alignés (`Entrees`), sous-indexable par une liste d'indices :
  texte    textes (variante choisie)
  matiere  matière de chaque question (le kNN ne vote qu'avec des voisins de la même matière)
  e5       plongements multilingual-e5-base gelés (pipeline/plongements.py)
  e5l      plongements multilingual-e5-large-instruct gelés (calculés sur Modal)

Le choix des hyperparamètres (C, poids de classe, k) se fait sur une validation interne GROUPÉE
tirée de l'entraînement seulement (donnees.separation_interne), sur l'exactitude dans la matière.
"""

from __future__ import annotations

import numpy as np
from scipy import sparse

from ml.chapitres.metriques import exactitude, masquer

N_CLASSES = 37


class Entrees(dict):
    def __getitem__(self, cle):
        if isinstance(cle, str):
            return dict.__getitem__(self, cle)
        return Entrees({k: v[cle] for k, v in self.items()})

    def __len__(self):
        return len(next(iter(self.values())))


def entrees(textes, matieres, **plongements) -> Entrees:
    e = Entrees(texte=np.array(textes, dtype=object), matiere=np.asarray(matieres))
    for k, v in plongements.items():
        if v is not None:
            e[k] = np.asarray(v, dtype=np.float32)
    return e


# ---------------------------------------------------------------- traits LaTeX


def traits_latex(textes) -> np.ndarray:
    """Comptes (log1p) de motifs LaTeX, d'unités et de mots-clés : \\int, \\lim, \\sum, vecteurs,
    complexes, ohm, farad, Hz, becquerel… Repris de ml/astuces/classifieur.py (50 traits)."""
    from ml.astuces.classifieur import traits_latex as t
    return np.stack([t(x) for x in textes]) if len(textes) else np.zeros((0, 50))


# ---------------------------------------------------------------- estimateurs


class Majoritaire:
    """Fréquence des chapitres à l'entraînement. Masquée par la matière, elle devient « le chapitre
    le plus fréquent de la matière »."""

    def __init__(self, **_):
        pass

    def fit(self, E: Entrees, y: np.ndarray):
        self.p = np.bincount(y, minlength=N_CLASSES) / len(y)
        return self

    def predict_proba(self, E: Entrees) -> np.ndarray:
        return np.tile(self.p, (len(E), 1))


class Regression:
    """Régression logistique multinomiale sur des blocs de traits concaténés :
    tfidf (mots 1-2 + caractères 2-5), latex (standardisés), e5 / e5l (plongements gelés)."""

    def __init__(self, blocs=("tfidf",), C=10.0, poids=None, tol=1e-4):
        self.blocs, self.C, self.poids, self.tol = tuple(blocs), C, poids, tol

    def _traits(self, E: Entrees, ajuster: bool):
        parties = []
        for b in self.blocs:
            if b == "tfidf":
                if ajuster:
                    from sklearn.feature_extraction.text import TfidfVectorizer
                    self.mots = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True, min_df=2,
                                                max_features=20000, token_pattern=r"(?u)\\?\b\w+\b",
                                                strip_accents="unicode", lowercase=True)
                    self.cars = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, min_df=2,
                                                max_features=30000)
                    a = self.mots.fit_transform(E["texte"]); c = self.cars.fit_transform(E["texte"])
                else:
                    a = self.mots.transform(E["texte"]); c = self.cars.transform(E["texte"])
                from sklearn.preprocessing import normalize
                parties.append(normalize(sparse.hstack([a, c]).tocsr()))
            elif b == "latex":
                L = traits_latex(E["texte"])
                if ajuster:
                    self.mu, self.sd = L.mean(0), L.std(0) + 1e-6
                # même échelle qu'un vecteur normé : chaque bloc pèse à peu près autant
                parties.append((L - self.mu) / self.sd / np.sqrt(L.shape[1]))
            else:
                parties.append(E[b])
        if len(parties) == 1:
            return parties[0]
        if any(sparse.issparse(p) for p in parties):
            return sparse.hstack([sparse.csr_matrix(p) for p in parties]).tocsr()
        return np.hstack(parties)

    def fit(self, E: Entrees, y: np.ndarray):
        from sklearn.linear_model import LogisticRegression
        self.clf = LogisticRegression(C=self.C, class_weight=self.poids, max_iter=3000, tol=self.tol)
        self.clf.fit(self._traits(E, True), y)
        return self

    def predict_proba(self, E: Entrees) -> np.ndarray:
        P = np.zeros((len(E), N_CLASSES))
        P[:, self.clf.classes_] = self.clf.predict_proba(self._traits(E, False))
        return P


class Voisins:
    """Vote des k plus proches voisins (cosinus sur des plongements normés), pondéré par la
    similarité, voisins de la même matière seulement : la recette de pipeline/plongements.py."""

    def __init__(self, k=7, cle="e5"):
        self.k, self.cle = k, cle

    def fit(self, E: Entrees, y: np.ndarray):
        self.X, self.y, self.mat = E[self.cle], y, E["matiere"]
        # fréquence des chapitres par matière : départage (1e-6) les chapitres sans vote, pour que
        # le top-3 complète avec les chapitres fréquents DE LA MATIÈRE et non par numéro de colonne
        self.freq = {m: np.bincount(y[self.mat == m], minlength=N_CLASSES) / max((self.mat == m).sum(), 1)
                     for m in set(self.mat)}
        return self

    def predict_proba(self, E: Entrees) -> np.ndarray:
        S = E[self.cle] @ self.X.T
        S[E["matiere"][:, None] != self.mat[None, :]] = -np.inf
        k = min(self.k, S.shape[1])
        vois = np.argpartition(-S, k - 1, axis=1)[:, :k]
        sims = np.take_along_axis(S, vois, 1)
        sims = np.where(np.isfinite(sims), np.maximum(sims, 0.0), 0.0)
        P = np.zeros((len(E), N_CLASSES))
        np.add.at(P, (np.repeat(np.arange(len(E)), k), self.y[vois].ravel()), sims.ravel())
        P = P / np.maximum(P.sum(1, keepdims=True), 1e-12)
        zero = np.zeros(N_CLASSES)
        return P + 1e-6 * np.stack([self.freq.get(m, zero) for m in E["matiere"]])


# ---------------------------------------------------------------- catalogue


def grille_lr(Cs=(1.0, 10.0, 100.0)):
    return [{"C": c, "poids": p} for c in Cs for p in (None, "balanced")]


CATALOGUE = {
    # nom : (classe, arguments fixes, grille d'hyperparamètres, variante de texte, plongements requis)
    "majoritaire": (Majoritaire, {}, [{}], "complet", ()),
    "tfidf_lr_enonce": (Regression, {"blocs": ("tfidf",)}, grille_lr(), "enonce", ()),
    "tfidf_lr_enonce_options": (Regression, {"blocs": ("tfidf",)}, grille_lr(), "enonce_options", ()),
    "tfidf_lr_complet": (Regression, {"blocs": ("tfidf",)}, grille_lr(), "complet", ()),
    "latex_lr": (Regression, {"blocs": ("latex",)}, grille_lr((0.1, 1.0, 10.0)), "complet", ()),
    "tfidf_latex_lr": (Regression, {"blocs": ("tfidf", "latex")}, grille_lr(), "complet", ()),
    "knn_e5_k7": (Voisins, {"cle": "e5", "k": 7}, [{}], "complet", ("e5",)),
    "knn_e5": (Voisins, {"cle": "e5"}, [{"k": k} for k in (3, 7, 15, 30)], "complet", ("e5",)),
    "lr_e5": (Regression, {"blocs": ("e5",)}, grille_lr(), "complet", ("e5",)),
    "lr_e5_latex": (Regression, {"blocs": ("e5", "latex")}, grille_lr(), "complet", ("e5",)),
    "knn_e5l": (Voisins, {"cle": "e5l"}, [{"k": k} for k in (3, 7, 15, 30)], "complet", ("e5l",)),
    "lr_e5l": (Regression, {"blocs": ("e5l",)}, grille_lr(), "complet", ("e5l",)),
}


def fabriquer(nom: str, **h):
    classe, fixes, _, _, _ = CATALOGUE[nom]
    return classe(**{**fixes, **h})


def choisir(nom: str, E: Entrees, y: np.ndarray, masque: np.ndarray, itr: np.ndarray, iva: np.ndarray) -> dict:
    """Hyperparamètres qui maximisent l'exactitude dans la matière sur la validation interne
    (égalité : log-perte la plus basse)."""
    grille = CATALOGUE[nom][2]
    if len(grille) == 1:
        return grille[0]
    meilleur, choix = None, grille[0]
    for h in grille:
        P = masquer(fabriquer(nom, **h).fit(E[itr], y[itr]).predict_proba(E[iva]), masque[iva])
        cle = (exactitude(y[iva], P), float(np.mean(np.log(np.maximum(P[np.arange(len(iva)), y[iva]], 1e-9)))))
        if meilleur is None or cle > meilleur:
            meilleur, choix = cle, h
    return choix
