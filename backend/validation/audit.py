"""Audit de la banque : échantillon aléatoire stratifié, relecture à l'aveugle, taux d'erreur.

Protocole (docs/audit_banque.md) :
- l'échantillon est tiré au hasard, stratifié par matière et par statut de la
  résolution indépendante ; seul un tirage aléatoire permet d'énoncer un taux
  d'erreur pour toute la banque ;
- le validateur répond lui-même avant de voir la réponse stockée (sinon il
  tend à l'approuver) ; rien de la réponse n'est envoyé avant ;
- une partie de l'échantillon est relue par les deux validateurs (kappa de Cohen).
"""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict

from django.db.models import Q

from banque.models import Question
from quiz.correction import SaisieInvalide, corriger

from .models import Audit, ElementAudit, RevueAudit

Z95 = 1.959963984540054
ASPECTS = {"enonce": "enonce_fidele", "reponse": "reponse_correcte", "chapitre": "chapitre_correct"}

# Valeurs jugées, figées au tirage : les deux relecteurs d'un élément double jugent la même chose.
CHAMPS_INSTANTANE = [
    "type", "enonce", "contexte", "options", "unite", "bonne_reponse", "reponse", "reponse_numerique",
    "tolerance", "explication", "solution", "solution_reponse", "verification_solution", "chapitre_id",
]
# Champs montrés avant la réponse à l'aveugle (liste blanche : tout le reste est caché).
CHAMPS_AVEUGLES = ["type", "enonce", "contexte", "options", "unite"]
CHAMPS_REVELES = ["bonne_reponse", "reponse", "reponse_numerique", "explication", "solution", "solution_reponse",
                  "verification_solution"]


# ------------------------------------------------------------------ tirage
def strate_de(q: Question) -> str:
    return f"{q.matiere_id}/{q.verification_solution or 'vide'}"


def eligibles():
    """Banque auditée : ni doublons ni questions rejetées."""
    return Question.objects.exclude(statut=Question.Statut.REJETE).filter(doublon_de="").order_by("cle")


def repartir(total: int, effectifs: dict[str, int], minimums: dict[str, int] | None = None) -> dict[str, int]:
    """Allocation proportionnelle (plus forts restes), avec minimums et plafonds (effectif de la strate).

    Déterministe : les égalités de reste sont départagées par la clé.
    """
    minimums = minimums or {}
    cles = sorted(k for k, n in effectifs.items() if n > 0)
    total = min(total, sum(effectifs[k] for k in cles))
    fixes: dict[str, int] = {}
    while True:
        libres = [k for k in cles if k not in fixes]
        reste = total - sum(fixes.values())
        base = sum(effectifs[k] for k in libres)
        if not libres:
            return fixes
        quotas = {k: reste * effectifs[k] / base for k in libres}
        alloc = {k: math.floor(quotas[k]) for k in libres}
        for k in sorted(libres, key=lambda k: (-(quotas[k] - alloc[k]), k))[: reste - sum(alloc.values())]:
            alloc[k] += 1
        a_fixer = {}
        for k in libres:
            plancher = min(minimums.get(k, 0), effectifs[k])
            if alloc[k] < plancher:
                a_fixer[k] = plancher
            elif alloc[k] > effectifs[k]:
                a_fixer[k] = effectifs[k]
        if not a_fixer:
            return {**fixes, **alloc}
        fixes.update(a_fixer)


def plan_echantillon(n: int, min_chimie: int = 10) -> tuple[dict[str, int], dict[str, int]]:
    """(population par strate, taille d'échantillon par strate)."""
    population = Counter(strate_de(q) for q in eligibles().only("matiere_id", "verification_solution"))
    par_matiere: dict[str, int] = defaultdict(int)
    for strate, effectif in population.items():
        par_matiere[strate.split("/")[0]] += effectif
    alloc_matiere = repartir(n, par_matiere, {"chimie": min_chimie})
    tailles: dict[str, int] = {}
    for matiere, taille in alloc_matiere.items():
        strates = {s: e for s, e in population.items() if s.startswith(f"{matiere}/")}
        # Au moins une question par strate non vide, si la matière en a assez.
        minimum = 1 if taille >= len(strates) else 0
        tailles.update(repartir(taille, strates, {s: minimum for s in strates}))
    return dict(population), tailles


def instantane(q: Question) -> dict:
    data = {champ: getattr(q, champ) for champ in CHAMPS_INSTANTANE}
    data["chapitre"] = data.pop("chapitre_id")
    data["chapitre_nom"] = q.chapitre.nom
    return data


def creer_audit(nom: str, n: int, graine: int, double: int = 0, min_chimie: int = 10) -> Audit:
    population, tailles = plan_echantillon(n, min_chimie)
    rng = random.Random(graine)
    par_strate: dict[str, list[Question]] = defaultdict(list)
    for q in eligibles().select_related("chapitre"):
        par_strate[strate_de(q)].append(q)
    tirees: list[tuple[str, Question]] = []
    for strate in sorted(tailles):
        tirees += [(strate, q) for q in rng.sample(par_strate[strate], tailles[strate])]
    rng.shuffle(tirees)  # ordre de passage mélangé : les strates ne se suivent pas
    doubles = set(rng.sample(range(len(tirees)), min(double, len(tirees))))
    Audit.objects.filter(actif=True).update(actif=False)
    audit = Audit.objects.create(nom=nom, graine=graine, population=population)
    ElementAudit.objects.bulk_create([
        ElementAudit(audit=audit, question=q, strate=strate, ordre=i + 1, double=i in doubles, instantane=instantane(q))
        for i, (strate, q) in enumerate(tirees)
    ])
    return audit


# ------------------------------------------------------------------ attribution
def audit_actif() -> Audit | None:
    return Audit.objects.filter(actif=True).first()


def disponibles(audit: Audit, utilisateur):
    """Éléments que ce validateur peut encore prendre : pas déjà relus par lui, et
    soit doubles, soit pas encore pris par l'autre validateur."""
    return (audit.elements.exclude(revues__validateur=utilisateur)
            .filter(Q(double=True) | Q(revues__isnull=True)).distinct().order_by("ordre"))


def revue_en_cours(audit: Audit, utilisateur) -> RevueAudit | None:
    return (RevueAudit.objects.filter(element__audit=audit, validateur=utilisateur, termine_le__isnull=True)
            .select_related("element__question", "element__question__chapitre").order_by("element__ordre").first())


# ------------------------------------------------------------------ réponses de l'API
def _page_url(q: Question) -> str | None:
    from banque.serializers import QuestionValidationSerializer

    return QuestionValidationSerializer().get_page_url(q)


def charge_element(revue: RevueAudit) -> dict:
    """Ce que voit le validateur. Avant la réponse à l'aveugle : aucune trace de la réponse
    stockée, de l'explication, de la solution, du chapitre ni de la strate."""
    e, q, inst = revue.element, revue.element.question, revue.element.instantane
    data = {
        "id": e.id, "ordre": e.ordre, "double": e.double, "cle": q.cle, "concours": q.concours, "annee": q.annee,
        "filiere": q.filiere, "matiere": q.matiere_id, "groupe": q.groupe,
        "source_fichier": q.source_fichier, "source_page": q.source_page, "question_originale": q.question_originale,
        "figure_url": f"/media/figures/{q.figure}" if q.figure else None,
        "figure_description": q.figure_description, "figure_bbox": q.figure_bbox, "page_url": _page_url(q),
        **{champ: inst.get(champ) for champ in CHAMPS_AVEUGLES},
        "etape": "verdict" if revue.aveugle_le else "aveugle",
        "revelation": None,
    }
    if revue.aveugle_le:
        data["revelation"] = {
            **{champ: inst.get(champ) for champ in CHAMPS_REVELES},
            "chapitre": inst.get("chapitre"), "chapitre_nom": inst.get("chapitre_nom"), "strate": e.strate,
            "ma_reponse": {"option": revue.reponse_option, "texte": revue.reponse_texte, "ne_sait_pas": revue.ne_sait_pas},
            "concorde_auto": revue.concorde_auto,
        }
    return data


def concordance_auto(instantane_: dict, option: int | None, texte: str) -> bool | None:
    """La réponse à l'aveugle coïncide-t-elle avec la réponse stockée ? None = à juger par le validateur."""
    q = Question(type=instantane_["type"], options=instantane_.get("options") or [],
                 bonne_reponse=instantane_.get("bonne_reponse"), reponse=instantane_.get("reponse") or "",
                 reponse_numerique=instantane_.get("reponse_numerique"), tolerance=instantane_.get("tolerance") or 0.01)
    saisie = str(option) if q.type == Question.Type.QCM else texte
    try:
        return corriger(q, saisie).correcte
    except SaisieInvalide:
        return None


# ------------------------------------------------------------------ statistiques
def wilson(erreurs: float, n: float, z: float = Z95) -> tuple[float, float] | None:
    """Intervalle de Wilson d'une proportion erreurs / n (n peut être un effectif efficace)."""
    if n <= 0:
        return None
    p = erreurs / n
    z2 = z * z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    demi = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    bas = 0.0 if erreurs <= 0 else max(0.0, centre - demi)
    haut = 1.0 if erreurs >= n else min(1.0, centre + demi)
    return bas, haut


def kappa_cohen(paires: list[tuple[str, str]]) -> float | None:
    """Kappa de Cohen entre deux juges ; None si l'accord attendu vaut 1 (une seule catégorie)."""
    if not paires:
        return None
    n = len(paires)
    po = sum(a == b for a, b in paires) / n
    ga, gb = Counter(a for a, _ in paires), Counter(b for _, b in paires)
    pe = sum(ga[c] * gb[c] for c in set(ga) | set(gb)) / (n * n)
    if pe >= 1:
        return None
    return (po - pe) / (1 - pe)


def _arrondi(x: float | None, chiffres: int = 4) -> float | None:
    return None if x is None else round(x, chiffres)


def _taux(erreurs: int, n: int) -> dict:
    ic = wilson(erreurs, n)
    return {"n": n, "erreurs": erreurs, "taux": _arrondi(erreurs / n) if n else None,
            "ic95": [_arrondi(ic[0]), _arrondi(ic[1])] if ic else None}


def _pondere(comptes: dict[str, tuple[int, int]], population: dict[str, int]) -> dict:
    """Taux repondéré aux poids des strates dans la banque ; IC de Wilson sur l'effectif efficace.

    comptes : {strate: (erreurs, n)}. Les strates sans question jugée sont exclues et
    `couverture` dit quelle part de la banque reste représentée.
    """
    couvertes = {s: c for s, c in comptes.items() if c[1] > 0 and population.get(s)}
    total = sum(population.get(s, 0) for s in comptes)
    base = sum(population[s] for s in couvertes)
    if not base:
        return {"taux": None, "ic95": None, "n_efficace": None, "couverture": 0.0}
    poids = {s: population[s] / base for s in couvertes}
    p = sum(poids[s] * e / n for s, (e, n) in couvertes.items())
    n_eff = 1 / sum(poids[s] ** 2 / n for s, (_, n) in couvertes.items())
    ic = wilson(p * n_eff, n_eff)
    return {"taux": _arrondi(p), "ic95": [_arrondi(ic[0]), _arrondi(ic[1])], "n_efficace": _arrondi(n_eff, 1),
            "couverture": _arrondi(base / total if total else 0.0)}


def resultats(audit: Audit) -> dict:
    elements = list(audit.elements.prefetch_related("revues__validateur").select_related("question"))
    population = audit.population
    terminees = {e.id: sorted([r for r in e.revues.all() if r.termine_le], key=lambda r: (r.termine_le, r.id))
                 for e in elements}
    # Une question compte une fois : la première relecture terminée fait foi pour les taux.
    principales = [(e, terminees[e.id][0]) for e in elements if terminees[e.id]]

    aspects = {}
    for aspect, champ in ASPECTS.items():
        par_strate: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])  # erreurs, jugés, incertains
        for e, r in principales:
            v = getattr(r, champ)
            c = par_strate[e.strate]
            if v == "incertain":
                c[2] += 1
            elif v in ("oui", "non"):
                c[1] += 1
                c[0] += v == "non"
        for s in population:
            par_strate[s]  # noqa: B018 : chaque strate de la banque figure dans le tableau
        erreurs = sum(c[0] for c in par_strate.values())
        n = sum(c[1] for c in par_strate.values())
        matieres = sorted({s.split("/")[0] for s in par_strate})
        aspects[aspect] = {
            "brut": _taux(erreurs, n),
            "pondere": _pondere({s: (c[0], c[1]) for s, c in par_strate.items()}, population),
            "incertains": sum(c[2] for c in par_strate.values()),
            "par_matiere": {
                m: {**_taux(sum(c[0] for s, c in par_strate.items() if s.startswith(f"{m}/")),
                            sum(c[1] for s, c in par_strate.items() if s.startswith(f"{m}/"))),
                    "pondere": _pondere({s: (c[0], c[1]) for s, c in par_strate.items() if s.startswith(f"{m}/")},
                                        population)}
                for m in matieres
            },
            "par_strate": {s: {**_taux(c[0], c[1]), "incertains": c[2], "population": population.get(s, 0)}
                           for s, c in sorted(par_strate.items())},
        }

    accord = {}
    # Juge A / juge B fixés par validateur (et non par ordre de fin), pour des marges cohérentes.
    doubles = [sorted(terminees[e.id][:2], key=lambda r: r.validateur_id)
               for e in elements if e.double and len(terminees[e.id]) >= 2]
    for aspect, champ in ASPECTS.items():
        paires = [(getattr(a, champ), getattr(b, champ)) for a, b in doubles]
        accord[aspect] = {"n": len(paires),
                          "accord": _arrondi(sum(x == y for x, y in paires) / len(paires)) if paires else None,
                          "kappa": _arrondi(kappa_cohen(paires))}

    toutes = [r for rs in terminees.values() for r in rs]
    jugees = [r for r in toutes if not r.ne_sait_pas and r.concorde is not None]
    par_type = {}
    for type_ in (Question.Type.QCM, Question.Type.REPONSE_COURTE):
        sous = [r for r in jugees if r.element.instantane.get("type") == type_]
        par_type[type_] = _taux(sum(r.concorde for r in sous), len(sous))
    aveugle = {**_taux(sum(r.concorde for r in jugees), len(jugees)),
               "ne_sait_pas": sum(r.ne_sait_pas for r in toutes), "par_type": par_type}
    aveugle["concordances"] = aveugle.pop("erreurs")

    durees = sorted(r.duree_secondes for r in toutes if r.duree_secondes)
    return {
        "audit": resume_audit(audit),
        "elements": len(elements), "elements_relus": len(principales), "revues_terminees": len(toutes),
        "doubles_complets": len(doubles),
        "duree_mediane_secondes": durees[len(durees) // 2] if durees else None,
        "aspects": aspects, "accord_inter_juges": accord, "reponse_aveugle": aveugle,
    }


def resume_audit(audit: Audit) -> dict:
    return {"id": audit.id, "nom": audit.nom, "graine": audit.graine, "cree_le": audit.cree_le.isoformat()}


def progression(audit: Audit, utilisateur) -> dict:
    elements = audit.elements.all()
    total, doubles = elements.count(), elements.filter(double=True).count()
    revues = RevueAudit.objects.filter(element__audit=audit, termine_le__isnull=False)
    miennes = revues.filter(validateur=utilisateur)
    en_cours = revue_en_cours(audit, utilisateur)
    return {
        "audit": resume_audit(audit),
        "elements": total, "doubles": doubles,
        "revues_attendues": total + doubles, "revues_terminees": revues.count(),
        "mes_revues": miennes.count(),
        "mon_temps_secondes": sum(miennes.values_list("duree_secondes", flat=True).exclude(duree_secondes=None)),
        "restant_pour_moi": disponibles(audit, utilisateur).count() + (1 if en_cours else 0),
    }
