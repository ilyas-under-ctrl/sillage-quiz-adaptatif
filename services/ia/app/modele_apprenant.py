"""État persistant de l'apprenant, calculé sur tout son historique horodaté.

Problème : /selection ne voit que la session en cours (chaque session repart de
N(0, 1)) et le niveau par chapitre de l'API principale (theta_eap, a priori
N(0, 1) par chapitre) ignore le niveau global et pèse une réponse vieille d'un
mois comme celle d'aujourd'hui.

Modèle (équations détaillées dans docs/modele_apprenant.md) :

- Niveau global G ~ N(moyenne0, sd0²) ; niveau ACTUEL du chapitre k :
  theta_k ~ N(G, tau²). Un chapitre sans réponse hérite donc du global.
- Les réponses passées renseignent le niveau actuel à travers une marche
  aléatoire : entre deux réponses du chapitre (et de la dernière réponse à
  « maintenant »), le niveau a pu bouger d'une variance
  q_jour × (jours écoulés) + q_reponse. Plus une réponse est ancienne, ou
  suivie de beaucoup de pratique, moins elle pèse ; si le chapitre n'est plus
  vu, son niveau revient vers le global.
- Observation 3PL : P(y = 1 | theta) = c + (1 - c) logistique(a (theta - b)) ;
  « je ne sais pas » (None) compte comme une erreur, comme dans l'API principale.

Calcul sur grille, sans approximation gaussienne : exact à la discrétisation
près (grille ±12, pas 0,1 ; contrôlé contre une intégration numérique directe
et contre une grille ±20 plus fine, tests/test_modele_apprenant.py) :
- lambda_k(theta) = vraisemblance des réponses du chapitre k en fonction du
  niveau actuel : filtre en avant parti d'un a priori plat, avec, entre deux
  réponses, une convolution par le noyau gaussien de la marche aléatoire ;
- m_k(G) = (lambda_k * N(0, tau²))(G) : ce que le chapitre k dit du global ;
- p(G | données sauf k) ∝ N(G ; moyenne0, sd0²) × prod_{j != k} m_j(G) ;
- p(theta_k | tout) ∝ lambda_k(theta) × (p(G | sauf k) * N(0, tau²))(theta).
Avec q_jour = q_reponse = 0, c'est le modèle hiérarchique statique.
Convolutions : une vraisemblance (lambda_k) est prolongée au-delà de la grille
par sa valeur au bord (une vraisemblance 3PL tend vers une constante) ; une
densité (p(G | ...)) est prolongée par 0, sans renormalisation.

Le module ne dépend que de NumPy et du moteur (irt_engine.probability), pour
être importé par l'API et par les simulations.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from functools import lru_cache
from typing import Iterable, Mapping, Sequence

import numpy as np

from irt_engine import probability

GRILLE = np.linspace(-12.0, 12.0, 241)
_PAS = float(GRILLE[1] - GRILLE[0])
_TINY = 1e-300
SECONDES_PAR_JOUR = 86_400.0


@dataclass(frozen=True)
class Reglages:
    """Hyperparamètres du modèle.

    Les valeurs par défaut viennent du réglage par simulation, sur une graine
    distincte de celle des résultats publiés (simulation/evaluer_modele_apprenant.py ;
    docs/modele_apprenant.md, section 3).

    Attributes:
        tau: écart-type du niveau d'un chapitre autour du global (resserrement).
        q_jour: variance de dérive du niveau d'un chapitre par jour. Option
            désactivée par défaut : la simulation n'a montré aucun gain, et 0,1
            effaçait presque l'historique d'un chapitre non revu depuis 30 jours.
        q_reponse: variance de dérive après chaque réponse du chapitre (la pratique).
        moyenne0, sd0: a priori du niveau global.
    """

    tau: float = 1.3
    q_jour: float = 0.0
    q_reponse: float = 0.64
    moyenne0: float = 0.0
    sd0: float = 1.0


REGLAGES = Reglages()


def en_jours(horodatage: datetime | float | int) -> float:
    """Convertit un horodatage en jours (flottant). Un datetime naïf est lu en UTC."""
    if isinstance(horodatage, datetime):
        if horodatage.tzinfo is None:
            horodatage = horodatage.replace(tzinfo=timezone.utc)
        return horodatage.timestamp() / SECONDES_PAR_JOUR
    return float(horodatage)


def lisser(f: np.ndarray, variance: float, bords: str = "densite") -> np.ndarray:
    """Convolution de f (sur GRILLE) par un noyau gaussien discret de variance donnée (somme 1).

    bords = "densite" : f vaut 0 hors de la grille (masse conservée, pas de
    renormalisation au point de sortie) ; bords = "vraisemblance" : f est
    prolongée par sa valeur au bord (une vraisemblance 3PL tend vers une
    constante quand theta tend vers ±infini).
    """
    if variance <= (0.25 * _PAS) ** 2:
        return f
    demi, noyau = _noyau(round(float(variance), 12))
    if bords == "vraisemblance":
        return np.convolve(np.pad(f, demi, mode="edge"), noyau, mode="valid")
    return np.convolve(f, noyau)[demi: demi + len(GRILLE)]


@lru_cache(maxsize=512)
def _noyau(variance: float) -> tuple[int, np.ndarray]:
    sd = np.sqrt(variance)
    demi = min(int(np.ceil(5.0 * sd / _PAS)), 2 * len(GRILLE))
    x = np.arange(-demi, demi + 1) * _PAS
    noyau = np.exp(-0.5 * (x / sd) ** 2)
    return demi, noyau / noyau.sum()


def _moments(poids: np.ndarray) -> tuple[float, float]:
    poids = poids / poids.sum()
    m = float(np.sum(poids * GRILLE))
    return m, float(np.sqrt(max(np.sum(poids * (GRILLE - m) ** 2), 0.0)))


class Apprenant:
    """État incrémental d'un apprenant ; etat() en est la version fonction pure.

    observer() doit recevoir les réponses dans l'ordre chronologique (un
    retour en arrière dans le temps compte comme un écart nul). predire() et
    niveau() ne modifient pas l'état.
    """

    def __init__(self, chapitres: Iterable[str] = (), reglages: Reglages = REGLAGES) -> None:
        self.reglages = reglages
        self.chapitres: list[str] = list(dict.fromkeys(chapitres))
        self._lambda: dict[str, np.ndarray] = {}  # vraisemblance au moment de la dernière réponse
        self.derniere: dict[str, float] = {}
        self.n: dict[str, int] = {}
        self._cache: dict[str, tuple[float, np.ndarray]] = {}  # chapitre -> (jour, log m_k)
        self._log_prior = -0.5 * ((GRILLE - reglages.moyenne0) / reglages.sd0) ** 2

    # -- vraisemblances
    def _derive(self, chapitre: str, jour: float) -> float:
        ecart = max(0.0, jour - self.derniere[chapitre])
        return self.reglages.q_jour * ecart + self.reglages.q_reponse

    def vraisemblance(self, chapitre: str, jour: float) -> np.ndarray | None:
        """lambda_k : vraisemblance des réponses du chapitre en fonction du niveau au jour donné."""
        if chapitre not in self._lambda:
            return None
        return lisser(self._lambda[chapitre], self._derive(chapitre, jour), "vraisemblance")

    def _log_m(self, chapitre: str, jour: float) -> np.ndarray:
        cache = self._cache.get(chapitre)
        if cache is not None and cache[0] == jour:
            return cache[1]
        m = lisser(self.vraisemblance(chapitre, jour), self.reglages.tau**2, "vraisemblance")
        log_m = np.log(np.maximum(m, _TINY))
        self._cache[chapitre] = (jour, log_m)
        return log_m

    # -- lois a posteriori
    def _global(self, jour: float, sauf: str | None = None) -> np.ndarray:
        """Poids de p(G | réponses de tous les chapitres sauf « sauf ») sur la grille."""
        log_p = self._log_prior.copy()
        for chapitre in self._lambda:
            if chapitre != sauf:
                log_p += self._log_m(chapitre, jour)
        w = np.exp(log_p - log_p.max())
        return w / w.sum()

    def _posterieur(self, chapitre: str, jour: float) -> np.ndarray:
        prior = lisser(self._global(jour, sauf=chapitre), self.reglages.tau**2, "densite")
        lam = self.vraisemblance(chapitre, jour)
        w = prior if lam is None else prior * lam
        return w / w.sum()

    def niveau(self, chapitre: str, jour: float) -> tuple[float, float]:
        """Moyenne et écart-type a posteriori du niveau du chapitre au jour donné."""
        return _moments(self._posterieur(chapitre, jour))

    def niveau_global(self, jour: float) -> tuple[float, float]:
        return _moments(self._global(jour))

    def predire(self, a: float, b: float, c: float, chapitre: str, jour: float) -> float:
        """Probabilité prédite de réussir la question au jour donné, avant d'y répondre."""
        return float(np.sum(self._posterieur(chapitre, jour) * probability(GRILLE, a, b, c)))

    # -- mise à jour
    def observer(self, a: float, b: float, c: float, chapitre: str, note: float | None, jour: float) -> None:
        """Intègre une réponse : 1 juste, 0 faux, None (« je ne sais pas ») compte comme faux."""
        y = 0.0 if note is None else float(note)
        if chapitre not in self.chapitres:
            self.chapitres.append(chapitre)
        lam = self.vraisemblance(chapitre, jour)
        if lam is None:
            lam = np.ones_like(GRILLE)
        p = probability(GRILLE, a, b, c)
        lam = lam * (p if y == 1.0 else (1.0 - p) if y == 0.0 else p**y * (1.0 - p) ** (1.0 - y))
        self._lambda[chapitre] = lam / lam.max()
        self.derniere[chapitre] = max(jour, self.derniere.get(chapitre, jour))
        self.n[chapitre] = self.n.get(chapitre, 0) + 1
        self._cache.pop(chapitre, None)

    def resume(self, jour: float | None) -> dict:
        """État au jour donné (None : jour de la dernière réponse)."""
        if jour is None:
            jour = max(self.derniere.values(), default=0.0)
        theta, sd = self.niveau_global(jour)
        chapitres = {}
        for chapitre in self.chapitres:
            m, s = self.niveau(chapitre, jour)
            chapitres[chapitre] = {"theta": m, "sd": s, "n": self.n.get(chapitre, 0),
                                   "derniere": self.derniere.get(chapitre)}
        return {"globale": {"theta": theta, "sd": sd, "n": sum(self.n.values())}, "chapitres": chapitres}


def etat(
    items: Mapping[str, tuple[float, float, float, str]],
    historique: Sequence[tuple[str, float | None, datetime | float]],
    maintenant: datetime | float | None = None,
    reglages: Reglages = REGLAGES,
    chapitres: Iterable[str] | None = None,
) -> dict:
    """État de l'apprenant à partir de tout son historique (fonction pure).

    Args:
        items: clé -> (a, b, c, chapitre) des questions connues.
        historique: (clé, note 1/0/None, horodatage datetime ou jours) ; trié ici
            par horodatage (tri stable). Les clés absentes de items sont
            ignorées et comptées.
        maintenant: date de l'état ; None : date de la dernière réponse.
        reglages: hyperparamètres.
        chapitres: chapitres à décrire en plus de ceux de l'historique (ceux
            sans réponse héritent du global) ; par défaut ceux de items.

    Returns:
        {"globale": {theta, sd, n}, "chapitres": {code: {theta, sd, n, derniere}},
         "ignorees": int, "reglages": {...}} ; « derniere » est en jours.
    """
    if chapitres is None:
        chapitres = sorted({it[3] for it in items.values()})
    apprenant = Apprenant(chapitres, reglages)
    lignes = sorted(((en_jours(h), cle, note) for cle, note, h in historique), key=lambda l: l[0])
    ignorees = 0
    for jour, cle, note in lignes:
        if cle not in items:
            ignorees += 1
            continue
        a, b, c, chapitre = items[cle]
        apprenant.observer(a, b, c, chapitre, note, jour)
    fin = en_jours(maintenant) if maintenant is not None else None
    return {**apprenant.resume(fin), "ignorees": ignorees, "reglages": asdict(reglages)}
