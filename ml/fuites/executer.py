"""Protocole complet, en deux phases séparées.

Phase DEV (``--phase dev``) : entraîne sur l'argent, choisit tout sur DEV (or) — longueur minimale
de la règle, jeu d'entraînement (v1 seul ou v1+v2) de chaque modèle d'après la précision moyenne
DEV, seuil de décision (F1 max sur DEV), seuil « précision ≥ 0,8 » sur DEV, graine retenue du
cross-encodeur (meilleure AP de VALIDATION argent, règle fixée d'avance) — et gèle ces choix dans
ml/sorties/resultats/fuites_config_gelee.json. Le meilleur cross-encodeur est écrit dans
ml/sorties/modeles/fuites/ (non versionné). TEST n'est pas lu.

Phase TEST (``--phase test``) : relit la configuration gelée, ne choisit plus rien, et évalue une
seule fois sur TEST : précision, rappel, F1, kappa avec IC bootstrap 95 % par question, à côté des
deux juges LLM ; écart apparié de F1 avec le juge Sonnet ; accord classifieur–juge ; compromis
précision/rappel ; analyse d'erreurs.

    .venv-ml\\Scripts\\python.exe -m ml.fuites.executer --phase dev
    .venv-ml\\Scripts\\python.exe -m ml.fuites.executer --phase test
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np

from . import donnees as D
from . import metriques as M
from . import regle as R
from .donnees import ROOT, ecrire_json

RESULTATS = ROOT / "ml" / "sorties" / "resultats"
MODELES = ROOT / "ml" / "sorties" / "modeles" / "fuites"
CONFIG = RESULTATS / "fuites_config_gelee.json"
SCORES_DEV = RESULTATS / "fuites_scores_dev.csv"
GRAINES = (0, 1, 2)
# Cross-encodeur : choix faits sur val/DEV (ml/sorties/logs/fuites_essai_tetes.log) — camembert-base
# entièrement affiné avec une tête sur la moyenne des états ; e5-base (plongements de mots gelés, faute
# de mémoire) plafonnait plus bas sur DEV.
BASE_CE = "almanach/camembert-base"
TETE_CE = "moyenne"
HYPER_CE = {"epoques": 12, "patience": 4, "lr": 3e-5, "lot": 8, "accumulation": 2, "geler": False}
HYPER_F = {"epoques": 4, "lr": 2e-5, "lot": 8, "accumulation": 1, "plis": 5}
ESSAI = False  # --essai : tout en miniature, sorties hors du dépôt, DEV à la place de TEST


def charger_decoupes(phase: str) -> D.Decoupes:
    d = D.charger()
    if ESSAI:
        d.train, d.val = d.train[:240], d.val[:80]
        if phase == "test":
            d.test = d.dev  # l'essai ne lit jamais l'étalon TEST
    return d


def journal(*a):
    print(*a, flush=True)


def filtrer(ex, jeu):
    return ex if jeu == "v1+v2" else [x for x in ex if x.source == "v1"]


def resume_dev(y, s, seuil=None) -> dict:
    seuil = M.seuil_f1(y, s) if seuil is None else seuil
    m = M.metriques(y, np.asarray(s) >= seuil)
    return {"ap": M.auc_pr(y, s), "seuil": seuil, **{k: m[k] for k in ("precision", "rappel", "f1", "kappa")}}


def seuil_precision(y, s, cible=0.8):
    c = M.compromis(y, s, cible)["rappel_max_a_precision_cible"]
    return None if c is None else c["seuil"]


# ================================================================= modèles (construction commune aux deux phases)


def classique(nom: str, d: D.Decoupes, jeu: str, avec_test: bool = False):
    from . import modeles as Mo

    tr, va = filtrer(d.train, jeu), filtrer(d.val, jeu)
    if nom == "tfidf_retour":
        return Mo.TfidfLR(False).ajuster(tr, va)
    if nom == "tfidf_retour_bonne":
        return Mo.TfidfLR(True).ajuster(tr, va)
    if nom == "e5_gele_lr":
        m = Mo.E5LR()
        m.preparer(d.train + d.val + d.dev + (d.test if avec_test else []))  # encodage seul, sans étiquette
        return m.ajuster(tr, va)
    raise ValueError(nom)


def cross_encodeur_neuf():
    from . import croise as X
    from .modeles import chemin_modele

    return X.charger(chemin_modele(BASE_CE), "cuda" if _cuda() else "cpu", TETE_CE)


def _cuda() -> bool:
    import torch
    return torch.cuda.is_available()


def liberer():
    import gc

    import torch
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def charger_checkpoint():
    from . import croise as X
    return X.charger(str(MODELES), "cuda" if _cuda() else "cpu")


def affiner_sur_or(train_or, graine=0):
    """(f) : le cross-encodeur retenu, affiné encore sur de l'or (époques fixes, sans validation)."""
    from . import croise as X

    tok, m = charger_checkpoint()
    appareil = next(m.parameters()).device.type
    X.entrainer(m, tok, train_or, None, appareil, graine=graine, epoques=HYPER_F["epoques"], lr=HYPER_F["lr"],
                lot=HYPER_F["lot"], accumulation=HYPER_F["accumulation"], geler=HYPER_CE["geler"], journal=journal)
    return tok, m


def plis_dev(d: D.Decoupes, n_plis: int):
    """Plis de DEV par groupes de questions (affectation gloutonne, plus gros groupes d'abord)."""
    g = np.array([d.groupe[x.cle] for x in d.dev])
    ids, tailles = np.unique(g, return_counts=True)
    rng = np.random.default_rng(0)
    ordre = rng.permutation(len(ids))
    ordre = ordre[np.argsort(-tailles[ordre], kind="stable")]
    rempli, pli = np.zeros(n_plis, int), {}
    for i in ordre:
        p = int(np.argmin(rempli))
        pli[ids[i]] = p
        rempli[p] += tailles[i]
    return np.array([pli[v] for v in g])


# ================================================================= phase DEV


def phase_dev():
    t0 = time.time()
    d = charger_decoupes("dev")
    dd = D.pipeline()
    ydev = np.array([x.fuite for x in d.dev])
    resume = d.resume()
    resume["bruit_argent_sur_dev"] = {}  # le juge (étiquettes argent) contre l'or, sur DEV
    for juge in (D.JUGE, D.JUGE_HAIKU):
        v = D.verdicts_juge(d.dev, juge, dd)
        paires = [(x.fuite, v[x.ident]) for x in d.dev if x.ident in v]
        m = M.metriques([a for a, _ in paires], [b for _, b in paires])
        resume["bruit_argent_sur_dev"][juge] = {k: m[k] for k in ("n", "precision", "rappel", "f1", "kappa")}
    ecrire_json(RESULTATS / "fuites_donnees.json", resume)
    journal(json.dumps({k: resume[k] for k in ("train", "val", "dev")}, ensure_ascii=False))

    config = {"modeles": {}, "graines": list(GRAINES), "base_ce": BASE_CE, "tete_ce": TETE_CE, "hyper_ce": HYPER_CE,
              "hyper_f": HYPER_F}
    scores_dev = {}

    # (a) références triviales
    config["modeles"]["majoritaire_sans_fuite"] = {"type": "constante", "valeur": False}
    config["modeles"]["toujours_fuite"] = {"type": "constante", "valeur": True}

    # (b) règle : longueur minimale choisie sur DEV
    essais = {}
    for n in (1, 2, 3, 4, 6, 8):
        p = R.predire(d.dev, n, dd.donne_la_reponse)
        essais[n] = M.metriques(ydev, p)["f1"]
    n_min = max(essais, key=lambda n: (essais[n], -n))
    config["modeles"]["regle_texte_bonne"] = {"type": "regle", "min_long": n_min,
                                              "f1_dev_par_min_long": essais}
    journal(f"règle : min_long={n_min} (F1 DEV {essais[n_min]:.3f})")

    # (c, d) TF-IDF et e5 gelé : jeu d'entraînement choisi sur l'AP DEV
    for nom in ("tfidf_retour", "tfidf_retour_bonne", "e5_gele_lr"):
        par_jeu = {}
        for jeu in ("v1", "v1+v2"):
            m = classique(nom, d, jeu)
            s = m.probas(d.dev)
            par_jeu[jeu] = {"dev": resume_dev(ydev, s), "info": m.info, "scores": s}
        jeu = max(par_jeu, key=lambda j: par_jeu[j]["dev"]["ap"])
        s = par_jeu[jeu]["scores"]
        scores_dev[nom] = s
        config["modeles"][nom] = {"type": "classique", "jeu": jeu, "seuil": par_jeu[jeu]["dev"]["seuil"],
                                  "seuil_p80": seuil_precision(ydev, s), "info": par_jeu[jeu]["info"],
                                  "dev_par_jeu": {j: v["dev"] for j, v in par_jeu.items()}}
        journal(f"{nom} : " + ", ".join(f"{j} AP {v['dev']['ap']:.3f} F1 {v['dev']['f1']:.3f}" for j, v in par_jeu.items()))

    # (e) cross-encodeur : jeu choisi sur DEV (graine 0), puis 3 graines, retenue = meilleure AP val
    from . import croise as X

    import shutil

    MODELES.mkdir(parents=True, exist_ok=True)
    runs = {}

    def lancer(jeu, graine, dossier):
        """Entraîne, score DEV, écrit le modèle (fp16) dans dossier, libère la mémoire."""
        journal(f"cross-encodeur {jeu} graine {graine}")
        tok, m = cross_encodeur_neuf()
        appareil = next(m.parameters()).device.type
        info = X.entrainer(m, tok, filtrer(d.train, jeu), filtrer(d.val, jeu), appareil, graine=graine,
                           journal=journal, **HYPER_CE)
        s = X.probas(m, tok, d.dev, appareil)
        r = {"jeu": jeu, "graine": graine, "ap_val": info["meilleure_ap_val"], "historique": info["historique"],
             "dev": resume_dev(ydev, s), "scores": s}
        journal(f"  AP val {r['ap_val']:.3f} ; DEV AP {r['dev']['ap']:.3f} F1 {r['dev']['f1']:.3f}")
        m.half().save_pretrained(dossier)
        tok.save_pretrained(dossier)
        ecrire_json(Path(dossier) / "fuites_info.json", {k: v for k, v in r.items() if k != "scores"})
        del m
        liberer()
        runs[(jeu, graine)] = r
        return r

    def installer(dossier):
        for f in Path(dossier).iterdir():
            shutil.copy2(f, MODELES / f.name)
        shutil.rmtree(dossier, ignore_errors=True)

    candidats = {jeu: MODELES / f"_candidat_{jeu.replace('+', '_')}" for jeu in ("v1", "v1+v2")}
    for jeu, dossier in candidats.items():
        lancer(jeu, 0, dossier)
    jeu_ce = max(candidats, key=lambda j: runs[(j, 0)]["dev"]["ap"])  # choix du jeu sur l'AP DEV
    installer(candidats[jeu_ce])
    shutil.rmtree(candidats["v1+v2" if jeu_ce == "v1" else "v1"], ignore_errors=True)
    for graine in GRAINES[1:]:
        dossier = MODELES / f"_candidat_graine{graine}"
        r = lancer(jeu_ce, graine, dossier)
        # graine retenue : meilleure AP de validation ARGENT (règle fixée d'avance, pas l'or)
        if r["ap_val"] > max(runs[(jeu_ce, g)]["ap_val"] for g in GRAINES if g < graine):
            installer(dossier)
        else:
            shutil.rmtree(dossier, ignore_errors=True)
    retenu = max((runs[(jeu_ce, g)] for g in GRAINES), key=lambda r: r["ap_val"])
    s = retenu["scores"]
    scores_dev["cross_encodeur"] = s
    config["modeles"]["cross_encodeur"] = {
        "type": "cross_encodeur", "jeu": jeu_ce, "graine": retenu["graine"], "seuil": retenu["dev"]["seuil"],
        "seuil_p80": seuil_precision(ydev, s), "ap_val": retenu["ap_val"],
        "dev_graine0_par_jeu": {j: runs[(j, 0)]["dev"] for j in ("v1", "v1+v2")},
        "dev_par_graine": {str(g): runs[(jeu_ce, g)]["dev"] | {"ap_val": runs[(jeu_ce, g)]["ap_val"]} for g in GRAINES},
        "historique_par_graine": {str(g): runs[(jeu_ce, g)]["historique"] for g in GRAINES}}
    journal(f"cross-encodeur retenu : {jeu_ce}, graine {retenu['graine']}")

    # (f) affinage supplémentaire sur l'or DEV : validation croisée par groupes de questions
    plis = plis_dev(d, HYPER_F["plis"])
    oof = np.zeros(len(d.dev), np.float32)
    for p in range(HYPER_F["plis"]):
        journal(f"(f) pli {p + 1}/{HYPER_F['plis']}")
        tr = [x for x, q in zip(d.dev, plis) if q != p]
        te_idx = np.flatnonzero(plis == p)
        tok, m = affiner_sur_or(tr)
        oof[te_idx] = X.probas(m, tok, [d.dev[i] for i in te_idx], next(m.parameters()).device.type)
        del m
        liberer()
    scores_dev["cross_encodeur_plus_or_dev"] = oof
    config["modeles"]["cross_encodeur_plus_or_dev"] = {
        "type": "cross_encodeur_or", "seuil": M.seuil_f1(ydev, oof), "seuil_p80": seuil_precision(ydev, oof),
        "dev_hors_pli": resume_dev(ydev, oof), "note": "utilise l'or DEV pour l'entraînement ; seuil lu sur les "
        "prédictions hors pli ; modèle final ré-affiné sur tout DEV en phase TEST"}

    for nom, mod in config["modeles"].items():
        if nom in scores_dev:
            mod["dev"] = resume_dev(ydev, scores_dev[nom], mod["seuil"])
    # modèle de référence de l'analyse d'erreurs (avec le cross-encodeur) : meilleure AP DEV, hors (f)
    config["meilleur_dev"] = max((n for n in scores_dev if n != "cross_encodeur_plus_or_dev"),
                                 key=lambda n: config["modeles"][n]["dev"]["ap"])
    config["duree_dev_s"] = round(time.time() - t0)
    ecrire_json(CONFIG, config)
    with SCORES_DEV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        noms = list(scores_dev)
        w.writerow(["cle_option", "etalon"] + noms)
        for i, x in enumerate(d.dev):
            w.writerow([x.ident, int(x.fuite)] + [f"{scores_dev[n][i]:.4f}" for n in noms])
    journal(f"configuration gelée : {CONFIG} ({config['duree_dev_s']} s)")


# ================================================================= phase TEST


def verifier_dev(nom: str, s_dev, d: D.Decoupes, tolerance: float = 0.02) -> None:
    """Garde-fou avant TEST : le modèle reconstruit (ou relu en fp16) doit redonner sur DEV les
    scores gelés en phase DEV, sinon les seuils gelés ne s'appliquent plus."""
    with SCORES_DEV.open(encoding="utf-8") as f:
        lignes = list(csv.DictReader(f))
    if [r["cle_option"] for r in lignes] != [x.ident for x in d.dev]:
        raise SystemExit("ordre de DEV différent de la phase DEV")
    ecart = float(np.max(np.abs(np.array([float(r[nom]) for r in lignes]) - np.asarray(s_dev))))
    journal(f"  contrôle DEV {nom} : écart max {ecart:.4f}")
    if ecart > tolerance:
        raise SystemExit(f"{nom} : scores DEV différents de la phase DEV (écart {ecart:.3f}) ; TEST non évalué")


def phase_test(n_boot: int = 2000):
    if not CONFIG.exists():
        raise SystemExit("pas de configuration gelée : lancer d'abord --phase dev")
    t0 = time.time()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    d = charger_decoupes("test")
    dd = D.pipeline()
    y = np.array([x.fuite for x in d.test])
    qs = [x.cle for x in d.test]

    scores, preds = {}, {}
    for nom, mod in config["modeles"].items():
        if mod["type"] == "constante":
            preds[nom] = np.full(len(y), mod["valeur"])
        elif mod["type"] == "regle":
            preds[nom] = np.array(R.predire(d.test, mod["min_long"], dd.donne_la_reponse))
        elif mod["type"] == "classique":
            modele = classique(nom, d, mod["jeu"], avec_test=True)
            verifier_dev(nom, modele.probas(d.dev), d)
            scores[nom] = modele.probas(d.test)
        elif mod["type"] == "cross_encodeur":
            from . import croise as X
            tok, m = charger_checkpoint()
            appareil = next(m.parameters()).device.type
            verifier_dev(nom, X.probas(m, tok, d.dev, appareil), d)
            scores[nom] = X.probas(m, tok, d.test, appareil)
            del m
            liberer()
        elif mod["type"] == "cross_encodeur_or":
            from . import croise as X
            journal("(f) ré-affinage sur tout DEV")
            tok, m = affiner_sur_or(d.dev)
            scores[nom] = X.probas(m, tok, d.test, next(m.parameters()).device.type)
            del m
            liberer()
        if nom in scores:
            preds[nom] = scores[nom] >= mod["seuil"]
    juges = {"juge_sonnet_v2": D.verdicts_juge(d.test, D.JUGE, dd), "juge_haiku_v2": D.verdicts_juge(d.test, D.JUGE_HAIKU, dd)}

    commun = np.array([x.ident in juges["juge_sonnet_v2"] for x in d.test])
    tir_tous = M.tirages_questions(qs, n_boot, graine=0)
    qs_c = [q for q, c in zip(qs, commun) if c]
    tir_c = M.tirages_questions(qs_c, n_boot, graine=0)
    sonnet_c = np.array([juges["juge_sonnet_v2"][x.ident] for x, c in zip(d.test, commun) if c])

    lignes, rapport = [], {"n_test": len(y), "n_commun_juge": int(commun.sum()), "modeles": {}}
    for nom, p in list(preds.items()) + [(j, None) for j in juges]:
        if p is None:
            v = juges[nom]
            garde = np.array([x.ident in v for x in d.test])
            yy = y[garde]
            pp = np.array([v[x.ident] for x in d.test if x.ident in v])
            qq = [q for q, g in zip(qs, garde) if g]
            ic = M.intervalles(yy, pp, M.tirages_questions(qq, n_boot, graine=0))
            ic_c = M.intervalles(y[commun], np.array([v.get(x.ident, False) for x, c in zip(d.test, commun) if c]), tir_c) \
                if garde.sum() != commun.sum() else ic
        else:
            ic = M.intervalles(y, p, tir_tous)
            ic_c = M.intervalles(y[commun], p[commun], tir_c)
        r = {"tous": ic, "commun_juge": ic_c}
        pc = p[commun] if p is not None else np.array([juges[nom].get(x.ident, False) for x, c in zip(d.test, commun) if c])
        r["accord_juge_sonnet"] = {"kappa": M.kappa(pc, sonnet_c), "accord": float(np.mean(pc == sonnet_c))}
        if nom != "juge_sonnet_v2":
            r["ecart_f1_vs_juge_sonnet"] = M.ecart_apparie(y[commun], pc, sonnet_c, tir_c)
        if nom in scores:
            s = scores[nom]
            mod = config["modeles"][nom]
            r["ap"] = M.auc_pr(y, s)
            r["compromis_test_descriptif"] = M.compromis(y, s, 0.8)
            if mod.get("seuil_p80") is not None:
                r["seuil_p80_dev_applique"] = {k: v for k, v in M.metriques(y, s >= mod["seuil_p80"]).items()
                                               if k in ("precision", "rappel", "f1", "kappa", "taux_predit")}
        rapport["modeles"][nom] = r
        c = ic_c
        lignes.append([nom, ic["n"], *(f"{ic[k]['valeur']:.3f}" for k in ("precision", "rappel", "f1", "kappa")),
                       *(f"[{ic[k]['bas']:.2f}, {ic[k]['haut']:.2f}]" for k in ("precision", "rappel", "f1", "kappa")),
                       c["n"], *(f"{c[k]['valeur']:.3f}" for k in ("precision", "rappel", "f1", "kappa")),
                       *(f"[{c[k]['bas']:.2f}, {c[k]['haut']:.2f}]" for k in ("precision", "rappel", "f1", "kappa")),
                       f"{r['accord_juge_sonnet']['kappa']:.3f}",
                       "" if "ecart_f1_vs_juge_sonnet" not in r else
                       f"{r['ecart_f1_vs_juge_sonnet']['ecart']:+.3f} [{r['ecart_f1_vs_juge_sonnet']['bas']:+.2f}, "
                       f"{r['ecart_f1_vs_juge_sonnet']['haut']:+.2f}]",
                       "" if "ap" not in r else f"{r['ap']:.3f}"])
    with (RESULTATS / "fuites_test.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["modele", "n", "precision", "rappel", "f1", "kappa", "ic_precision", "ic_rappel", "ic_f1", "ic_kappa",
                    "n_commun", "precision_c", "rappel_c", "f1_c", "kappa_c", "ic_precision_c", "ic_rappel_c", "ic_f1_c",
                    "ic_kappa_c", "kappa_vs_juge_sonnet", "ecart_f1_vs_juge_sonnet", "ap"])
        w.writerows(lignes)

    # analyse d'erreurs : les erreurs les plus confiantes du cross-encodeur (e) et du meilleur modèle DEV
    rapport["erreurs"] = {}
    for nom in dict.fromkeys(["cross_encodeur", config.get("meilleur_dev", "cross_encodeur")]):
        s, seuil = scores[nom], config["modeles"][nom]["seuil"]
        fn = [i for i in np.argsort(s) if y[i] and s[i] < seuil][:5]
        fp = [i for i in np.argsort(-s) if not y[i] and s[i] >= seuil][:5]
        erreurs = []
        for genre, idx in (("fuite_manquee", fn), ("fausse_alerte", fp)):
            for i in idx:
                x = d.test[i]
                erreurs.append({"genre": genre, "cle": x.ident, "score": round(float(s[i]), 3),
                                "juge_sonnet": juges["juge_sonnet_v2"].get(x.ident), "enonce": x.enonce[:300],
                                "bonne": x.options[x.bonne], "choisie": x.options[x.option], "retour": x.retour})
        rapport["erreurs"][nom] = erreurs
    rapport["duree_test_s"] = round(time.time() - t0)
    ecrire_json(RESULTATS / "fuites_test.json", rapport)
    for ligne in lignes:
        journal(f"{ligne[0]:32s} n={ligne[1]} P={ligne[2]} R={ligne[3]} F1={ligne[4]} k={ligne[5]}  "
                f"F1 IC {ligne[8]} | commun F1={ligne[13]} ecart={ligne[20]} kJ={ligne[19]}")
    journal(f"écrit : fuites_test.csv / fuites_test.json ({rapport['duree_test_s']} s)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--phase", choices=["dev", "test"], required=True)
    ap.add_argument("--essai", type=Path, metavar="DOSSIER",
                    help="essai miniature (1 époque, 240 exemples, DEV à la place de TEST), sorties dans DOSSIER")
    args = ap.parse_args()
    if args.essai:
        global ESSAI, RESULTATS, MODELES, CONFIG, SCORES_DEV, GRAINES
        ESSAI, RESULTATS, MODELES = True, args.essai, args.essai / "modele"
        CONFIG, SCORES_DEV, GRAINES = RESULTATS / "fuites_config_gelee.json", RESULTATS / "fuites_scores_dev.csv", (0, 1)
        HYPER_CE.update(epoques=1)
        HYPER_F.update(epoques=1, plis=2)
    phase_dev() if args.phase == "dev" else phase_test()


if __name__ == "__main__":
    main()
