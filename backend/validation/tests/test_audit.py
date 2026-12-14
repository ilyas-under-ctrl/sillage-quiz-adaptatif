"""Audit à l'aveugle : tirage, ordre aveugle → révélation, registre, statistiques, export.

Ce qui est protégé :
- le tirage est reproductible pour une graine et respecte les strates (doublons et
  rejetées exclus, au moins 10 questions de chimie) ;
- aucune réponse de l'API ne contient la réponse stockée, l'explication ni la
  solution d'un élément tant que le validateur n'a pas répondu lui-même ;
- un verdict qui corrige un champ met à jour la question et le registre exactement
  comme la correction de la file ;
- intervalles de Wilson et kappa de Cohen sur des valeurs connues ;
- format du fichier lu par le réentraînement.
"""

import json
from datetime import datetime

import pytest
from django.core.management import call_command

from banque.models import Question
from validation import audit as A
from validation.models import Audit, CorrectionValidation, ElementAudit, RevueAudit

SECRETS = ["EXPLICATION-SECRETE", "SOLUTION-SECRETE", "SOLREP-SECRETE", "REPONSE-SECRETE", "CORRIGE-SECRET"]
CLES_CACHEES = {"bonne_reponse", "reponse", "reponse_numerique", "explication", "solution", "solution_reponse",
                "verification_solution", "reponse_corrige", "provenance_reponse", "chapitre", "chapitre_nom",
                "strate", "concorde_auto", "ma_reponse"}


def cles_visibles(objet) -> set[str]:
    """Clés présentes avec une valeur non nulle (« revelation: null » ne révèle rien)."""
    if isinstance(objet, dict):
        return {k for k, v in objet.items() if v is not None} | {c for v in objet.values() for c in cles_visibles(v)}
    if isinstance(objet, list):
        return {c for v in objet for c in cles_visibles(v)}
    return set()


@pytest.fixture
def banque_variee(creer_question):
    """112 questions éligibles réparties en 6 strates, plus un doublon et une rejetée."""
    for i in range(40):
        creer_question(f"m-acc-{i:02d}", verification_solution="accord")
    for i in range(10):
        creer_question(f"m-des-{i:02d}", verification_solution="desaccord")
    for i in range(10):
        creer_question(f"m-vide-{i:02d}")
    for i in range(30):
        creer_question(f"p-acc-{i:02d}", matiere_id="physique", chapitre_id="P01", verification_solution="accord")
    for i in range(10):
        creer_question(f"p-inc-{i:02d}", matiere_id="physique", chapitre_id="P01", verification_solution="incertain")
    for i in range(12):
        creer_question(f"c-acc-{i:02d}", matiere_id="chimie", chapitre_id="C01", verification_solution="accord")
    creer_question("doublon", doublon_de="m-acc-00", verification_solution="accord")
    creer_question("rejetee", statut=Question.Statut.REJETE, verification_solution="accord")


def tirage(audit: Audit) -> list[tuple[str, str, int, bool]]:
    return [(e.question.cle, e.strate, e.ordre, e.double) for e in audit.elements.select_related("question")]


# ------------------------------------------------------------------ tirage
def test_repartir_proportionnel_avec_minimums_et_plafonds():
    assert A.repartir(10, {"a": 50, "b": 30, "c": 20}) == {"a": 5, "b": 3, "c": 2}
    alloc = A.repartir(20, {"a": 90, "b": 8, "c": 2}, {"b": 10, "c": 1})
    assert alloc == {"a": 11, "b": 8, "c": 1}                  # plafond b = 8, minimum c = 1, total tenu
    assert sum(A.repartir(150, {"x": 688, "y": 876, "z": 38}, {"z": 10}).values()) == 150


def test_tirage_reproductible_stratifie_sans_doublons_ni_rejetees(banque_variee):
    a1 = A.creer_audit("a1", n=30, graine=7, double=5)
    a2 = A.creer_audit("a2", n=30, graine=7, double=5)
    a3 = A.creer_audit("a3", n=30, graine=8, double=5)
    assert tirage(a1) == tirage(a2)
    assert tirage(a1) != tirage(a3)
    assert list(Audit.objects.filter(actif=True)) == [a3]      # une seule campagne active

    cles = [c for c, *_ in tirage(a1)]
    assert len(cles) == len(set(cles)) == 30
    assert "doublon" not in cles and "rejetee" not in cles
    assert sum(d for *_, d in tirage(a1)) == 5

    population, tailles = A.plan_echantillon(30)
    assert a1.population == population == {"mathematiques/accord": 40, "mathematiques/desaccord": 10,
                                           "mathematiques/vide": 10, "physique/accord": 30,
                                           "physique/incertain": 10, "chimie/accord": 12}
    par_strate = {}
    for cle, strate, *_ in tirage(a1):
        q = Question.objects.get(cle=cle)
        assert A.strate_de(q) == strate                         # chaque question est dans sa strate
        par_strate[strate] = par_strate.get(strate, 0) + 1
    assert par_strate == tailles
    assert par_strate["chimie/accord"] == 10                    # minimum de chimie (proportionnel : 3)
    assert all(par_strate.get(s, 0) >= 1 for s in population)   # aucune strate vide


def test_commande_creer_audit_affiche_les_strates(banque_variee, capsys):
    call_command("creer_audit", n=30, graine=7, double=5)
    sortie = capsys.readouterr().out
    assert "chimie/accord" in sortie and "total" in sortie
    assert ElementAudit.objects.count() == 30


# ------------------------------------------------------------------ à l'aveugle d'abord
@pytest.fixture
def audit_secret(creer_question):
    creer_question("qcm-secret", bonne_reponse=2, explication="EXPLICATION-SECRETE", solution="SOLUTION-SECRETE",
                   solution_reponse="SOLREP-SECRETE", reponse_corrige="CORRIGE-SECRET",
                   verification_solution="desaccord", provenance_reponse="modele")
    creer_question("court-secret", type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None,
                   reponse="REPONSE-SECRETE", reponse_numerique=None, explication="EXPLICATION-SECRETE",
                   solution="SOLUTION-SECRETE", solution_reponse="SOLREP-SECRETE", verification_solution="accord")
    return A.creer_audit("secret", n=2, graine=1, double=2, min_chimie=0)


def assert_rien_de_revele(reponse):
    corps = reponse.content.decode()
    for secret in SECRETS:
        assert secret not in corps, secret
    fuite = cles_visibles(reponse.json()) & CLES_CACHEES
    assert not fuite, fuite


def test_rien_n_est_revele_avant_la_reponse_aveugle(api_validateur, audit_secret):
    for _ in range(2):
        r = api_validateur.get("/api/validation/audit/suivant/")
        assert r.status_code == 200
        assert r.json()["element"]["etape"] == "aveugle"
        assert_rien_de_revele(r)
        assert_rien_de_revele(api_validateur.get("/api/validation/audit/"))
        corps = api_validateur.get("/api/validation/audit/resultats/").content.decode()
        assert not any(secret in corps for secret in SECRETS)
        pk = r.json()["element"]["id"]
        # Verdict avant la réponse aveugle : refusé, rien n'est révélé ni écrit.
        v = api_validateur.post(f"/api/validation/audit/elements/{pk}/verdict/",
                                {"enonce_fidele": "oui", "reponse_correcte": "oui", "chapitre_correct": "oui"},
                                format="json")
        assert v.status_code == 409
        assert_rien_de_revele(v)
        # Réponse invalide : refusée sans révélation.
        mauvaise = api_validateur.post(f"/api/validation/audit/elements/{pk}/aveugle/", {"reponse_option": 9},
                                       format="json")
        assert mauvaise.status_code == 400
        assert_rien_de_revele(mauvaise)
        assert RevueAudit.objects.get(element_id=pk).aveugle_le is None

        # Témoin : après la réponse aveugle, la réponse et la solution sont révélées.
        r2 = api_validateur.post(f"/api/validation/audit/elements/{pk}/aveugle/", {"ne_sait_pas": True}, format="json")
        assert r2.status_code == 200
        rev = r2.json()["element"]["revelation"]
        assert rev["explication"] == "EXPLICATION-SECRETE" and rev["solution"] == "SOLUTION-SECRETE"
        assert (rev["bonne_reponse"], rev["reponse"]) in [(2, ""), (None, "REPONSE-SECRETE")]
        # La réponse aveugle ne se change plus.
        assert api_validateur.post(f"/api/validation/audit/elements/{pk}/aveugle/", {"reponse_option": 2},
                                   format="json").status_code == 409
        assert api_validateur.post(f"/api/validation/audit/elements/{pk}/verdict/", {
            "enonce_fidele": "oui", "reponse_correcte": "oui", "chapitre_correct": "oui"},
            format="json").status_code == 200


def test_un_autre_validateur_ne_voit_pas_la_revelation_du_premier(api_validateur, client_de, creer_utilisateur,
                                                                   audit_secret):
    pk = api_validateur.get("/api/validation/audit/suivant/").json()["element"]["id"]
    api_validateur.post(f"/api/validation/audit/elements/{pk}/aveugle/", {"reponse_option": 2}, format="json")
    autre = client_de(creer_utilisateur("validateur2", role="validateur"))
    r = autre.get("/api/validation/audit/suivant/")
    assert r.json()["element"]["id"] == pk                       # élément double : servi aux deux
    assert_rien_de_revele(r)


def test_candidat_refuse(api_candidat, audit_secret):
    for url in ["/api/validation/audit/", "/api/validation/audit/suivant/", "/api/validation/audit/resultats/"]:
        assert api_candidat.get(url).status_code == 403
    assert RevueAudit.objects.count() == 0


# ------------------------------------------------------------------ attribution
def test_un_element_simple_n_est_relu_que_par_un_validateur(api_validateur, client_de, creer_utilisateur,
                                                            creer_question):
    creer_question("s1")
    creer_question("s2")
    A.creer_audit("simple", n=2, graine=3, double=0, min_chimie=0)
    autre = client_de(creer_utilisateur("validateur2", role="validateur"))
    a = api_validateur.get("/api/validation/audit/suivant/").json()["element"]["cle"]
    b = autre.get("/api/validation/audit/suivant/").json()["element"]["cle"]
    assert {a, b} == {"s1", "s2"}
    assert api_validateur.get("/api/validation/audit/suivant/").json()["element"]["cle"] == a  # reprend le sien


# ------------------------------------------------------------------ verdicts et registre
def relire(client, aveugle: dict, verdict: dict):
    pk = client.get("/api/validation/audit/suivant/").json()["element"]["id"]
    assert client.post(f"/api/validation/audit/elements/{pk}/aveugle/", aveugle, format="json").status_code == 200
    return pk, client.post(f"/api/validation/audit/elements/{pk}/verdict/", verdict, format="json")


def test_verdict_corrige_comme_la_file(api_validateur, validateur, creer_question):
    q = creer_question("audit-q", confiance_extraction=0.9, confiance_classement=0.7)
    A.creer_audit("corr", n=1, graine=0, min_chimie=0)
    creer_question("temoin-q", confiance_extraction=0.9, confiance_classement=0.7)  # hors échantillon

    pk, r = relire(api_validateur, {"reponse_option": 3}, {
        "enonce_fidele": "oui", "reponse_correcte": "non", "chapitre_correct": "non", "chapitre_corrige": "M02",
        "corrections": {"bonne_reponse": 3}, "commentaire": "faux", "duree_secondes": 95})
    assert r.status_code == 200, r.content
    # Même correction par la file (PATCH) sur la question témoin.
    assert api_validateur.patch("/api/validation/questions/temoin-q/", {"bonne_reponse": 3, "chapitre": "M02",
                                "matiere": "mathematiques"}, format="json").status_code == 200

    def lignes(cle):
        return {c.champ: (c.decision, c.validateur_id, c.valeur_proposee, c.valeur_corrigee, c.confiance,
                          c.source_decision) for c in CorrectionValidation.objects.filter(question__cle=cle)}

    assert lignes("audit-q") == lignes("temoin-q")
    assert set(lignes("audit-q")) == {"bonne_reponse", "chapitre"}
    q.refresh_from_db()
    assert (q.bonne_reponse, q.chapitre_id, q.statut) == (3, "M02", "a_valider")
    revue = RevueAudit.objects.get(element_id=pk)
    assert (revue.reponse_correcte, revue.chapitre_corrige, revue.duree_secondes, revue.concorde) == (
        "non", "M02", 95, False)                                 # réponse aveugle 3 ≠ stockée 1
    assert api_validateur.post(f"/api/validation/audit/elements/{pk}/verdict/", {
        "enonce_fidele": "oui", "reponse_correcte": "oui", "chapitre_correct": "oui"},
        format="json").status_code == 409                       # verdict définitif


def test_verdict_incoherent_400_sans_rien_ecrire(api_validateur, creer_question):
    creer_question("q")
    A.creer_audit("x", n=1, graine=0, min_chimie=0)
    pk, r = relire(api_validateur, {"reponse_option": 1}, {
        "enonce_fidele": "non", "reponse_correcte": "non", "chapitre_correct": "oui",
        "corrections": {"enonce": "Nouvel énoncé", "bonne_reponse": 9}})
    assert r.status_code == 400
    assert CorrectionValidation.objects.count() == 0
    assert Question.objects.get(cle="q").enonce == "Énoncé q"
    assert RevueAudit.objects.get(element_id=pk).termine_le is None
    sans_chapitre = api_validateur.post(f"/api/validation/audit/elements/{pk}/verdict/", {
        "enonce_fidele": "oui", "reponse_correcte": "oui", "chapitre_correct": "non"}, format="json")
    assert sans_chapitre.status_code == 400


def test_reponse_courte_non_tranchee_demande_la_concordance(api_validateur, creer_question):
    creer_question("c", type=Question.Type.REPONSE_COURTE, options=[], bonne_reponse=None, reponse="x^2+1")
    A.creer_audit("x", n=1, graine=0, min_chimie=0)
    pk = api_validateur.get("/api/validation/audit/suivant/").json()["element"]["id"]
    r = api_validateur.post(f"/api/validation/audit/elements/{pk}/aveugle/", {"reponse_texte": "1+x^2"}, format="json")
    assert r.json()["element"]["revelation"]["concorde_auto"] is None
    verdict = {"enonce_fidele": "oui", "reponse_correcte": "oui", "chapitre_correct": "oui"}
    assert api_validateur.post(f"/api/validation/audit/elements/{pk}/verdict/", verdict,
                               format="json").status_code == 400
    assert api_validateur.post(f"/api/validation/audit/elements/{pk}/verdict/", {**verdict, "concorde": True},
                               format="json").status_code == 200
    assert RevueAudit.objects.get(element_id=pk).concorde is True


# ------------------------------------------------------------------ statistiques
def test_wilson_valeurs_connues():
    bas, haut = A.wilson(10, 100)
    assert (round(bas, 4), round(haut, 4)) == (0.0552, 0.1744)
    bas, haut = A.wilson(0, 150)
    assert bas == 0 and round(haut, 4) == 0.0250                # ≈ 3,84 / (n + 3,84)
    assert A.wilson(0, 0) is None


def test_kappa_valeurs_connues():
    paires = [("oui", "oui")] * 20 + [("oui", "non")] * 5 + [("non", "oui")] * 10 + [("non", "non")] * 15
    assert round(A.kappa_cohen(paires), 4) == 0.4
    assert A.kappa_cohen([("oui", "oui")] * 5) is None          # une seule catégorie : indéfini
    assert A.kappa_cohen([]) is None
    assert A.kappa_cohen([("oui", "oui"), ("non", "non")]) == 1.0


def test_pondere_repondere_aux_strates_de_la_banque():
    r = A._pondere({"a": (0, 10), "b": (5, 10)}, {"a": 90, "b": 10})
    assert r["taux"] == 0.05 and r["couverture"] == 1.0         # 0,9 × 0 + 0,1 × 0,5
    assert A._pondere({"a": (0, 0)}, {"a": 5})["taux"] is None


def test_resultats_taux_kappa_et_concordance(api_validateur, client_de, creer_utilisateur, creer_question):
    creer_question("d1")
    creer_question("d2")
    A.creer_audit("res", n=2, graine=0, double=2, min_chimie=0)
    autre = client_de(creer_utilisateur("validateur2", role="validateur"))
    ok = {"enonce_fidele": "oui", "reponse_correcte": "oui", "chapitre_correct": "oui"}
    for client, reponse_correcte in [(api_validateur, "oui"), (api_validateur, "non"), (autre, "oui"), (autre, "oui")]:
        _, r = relire(client, {"reponse_option": 1}, {**ok, "reponse_correcte": reponse_correcte})
        assert r.status_code == 200
    data = api_validateur.get("/api/validation/audit/resultats/").json()
    assert (data["elements"], data["elements_relus"], data["revues_terminees"], data["doubles_complets"]) == (2, 2, 4, 2)
    rep = data["aspects"]["reponse"]
    assert (rep["brut"]["n"], rep["brut"]["erreurs"]) == (2, 1)  # une relecture principale par question
    assert rep["pondere"]["taux"] == 0.5 and rep["brut"]["ic95"][0] > 0
    assert data["accord_inter_juges"]["reponse"]["accord"] == 0.5
    assert data["accord_inter_juges"]["enonce"]["kappa"] is None
    assert data["reponse_aveugle"]["concordances"] == 4 and data["reponse_aveugle"]["n"] == 4


def test_kappa_apparie_par_validateur_et_non_par_ordre_de_fin(api_validateur, client_de, creer_utilisateur,
                                                              creer_question):
    creer_question("d1")
    creer_question("d2")
    A.creer_audit("ordre", n=2, graine=0, double=2, min_chimie=0)
    autre = client_de(creer_utilisateur("validateur2", role="validateur"))
    ok = {"enonce_fidele": "oui", "chapitre_correct": "oui"}
    # A puis B sur le premier élément, B puis A sur le second ; A dit toujours oui, B toujours non.
    for client, verdict in [(api_validateur, "oui"), (autre, "non"), (autre, "non"), (api_validateur, "oui")]:
        assert relire(client, {"reponse_option": 1}, {**ok, "reponse_correcte": verdict})[1].status_code == 200
    accord = api_validateur.get("/api/validation/audit/resultats/").json()["accord_inter_juges"]["reponse"]
    assert (accord["n"], accord["accord"], accord["kappa"]) == (2, 0.0, 0.0)  # mal apparié : kappa = -1


# ------------------------------------------------------------------ export
def test_exporter_corrections_format(api_validateur, creer_question, settings):
    creer_question("q1")
    api_validateur.patch("/api/validation/questions/q1/", {"enonce": "Énoncé corrigé", "chapitre": "M02"},
                         format="json")
    api_validateur.post("/api/validation/questions/q1/decision/", {"decision": "confirme"}, format="json")
    call_command("exporter_corrections")
    chemin = settings.DATA_DIR / "registre" / "corrections.jsonl"
    lignes = [json.loads(ligne) for ligne in chemin.read_text(encoding="utf-8").splitlines()]
    assert len(lignes) == 2                                     # la confirmation n'est pas une correction
    for ligne in lignes:
        assert set(ligne) == {"cle", "champ", "avant", "apres", "date", "validateur"}
        datetime.fromisoformat(ligne["date"])
        assert ligne["cle"] == "q1" and ligne["validateur"] == "validateur1"
    assert {(ligne["champ"], ligne["avant"], ligne["apres"]) for ligne in lignes} == {
        ("enonce", "Énoncé q1", "Énoncé corrigé"), ("chapitre", "M01", "M02")}
    assert "Énoncé corrigé" in chemin.read_text(encoding="utf-8")  # UTF-8 lisible, pas d'échappement \u
    call_command("exporter_corrections", champ="chapitre")
    assert [json.loads(x)["champ"] for x in chemin.read_text(encoding="utf-8").splitlines()] == ["chapitre"]
