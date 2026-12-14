"""Diagnostic des distracteurs : seuls les QCM dont la correction est en accord sont traités,
la requête porte la bonne lettre et la correction vérifiée, et une réponse qui diagnostique la
bonne option, en oublie une mauvaise, sort de la taxonomie ou donne la réponse est écartée.
Le lot passe par un client simulé (aucun appel réseau)."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import diagnostiquer_distracteurs as dd  # noqa: E402
import rediger_solutions as rs  # noqa: E402

QCM = {"id": "t-q1", "concours": "ENSA", "annee": 2015, "matiere": "mathematiques", "type": "qcm",
       "enonce": "Calculer $\\frac{1}{2}\\sum_{k=0}^{12} C_{12}^k - 34$.",
       "options": ["$2012$", "$2013$", "$2014$", "$4062$"], "bonne_reponse": 2,
       "solution_verifiee": "On a $2^{12}/2-34=2014$. CORRECTION-VERIFIEE"}


def option(categorie="calcul", retour="Tu as oublié le facteur $\\frac12$ devant la somme.", plausible=True):
    return {"erreur": "facteur 1/2 oublié", "categorie": categorie, "retour": retour, "plausible": plausible}


def reponse_valide():
    return {"options": {"0": option(), "1": option("lecture_enonce"), "3": option(plausible=False)}}


# ================================================================= sélection
def test_selection_garde_seulement_les_qcm_en_accord(tmp_path, monkeypatch):
    dossier = tmp_path / "questions"
    dossier.mkdir()
    base = {k: v for k, v in QCM.items() if k != "solution_verifiee"}
    qs = [dict(base, id="accord"), dict(base, id="desaccord"), dict(base, id="incertain"),
          dict(base, id="sans-solution"), dict(base, id="copie"), dict(base, id="dependante", depend_de="accord"),
          dict(base, id="rejetee", statut="rejete"), dict(base, id="courte", type="reponse_courte"),
          dict(base, id="sans-type", type=None), dict(base, id="hors-bornes", bonne_reponse=9)]
    (dossier / "s.json").write_text(json.dumps({"questions": qs}), encoding="utf-8")
    analyse = tmp_path / "analyse.json"
    analyse.write_text(json.dumps({"doublons": [{"a": "accord", "b": "copie"}]}), encoding="utf-8")
    accord = {"verification": "accord", "solution": "Correction."}
    solutions = {"accord": accord, "desaccord": dict(accord, verification="desaccord"),
                 "incertain": dict(accord, verification="incertain"),
                 **{k: accord for k in ("copie", "dependante", "rejetee", "courte", "sans-type", "hors-bornes")}}
    chemin = tmp_path / "solutions.json"
    chemin.write_text(json.dumps({"solutions": solutions}), encoding="utf-8")
    monkeypatch.setattr(rs, "QUESTIONS", dossier)
    monkeypatch.setattr(rs, "ANALYSE", analyse)
    monkeypatch.setattr(dd, "SOLUTIONS", chemin)
    retenues = dd.charger_questions()
    assert [q["id"] for q in retenues] == ["accord"]
    assert retenues[0]["solution_verifiee"] == "Correction."


# ================================================================= requête
def test_la_requete_porte_la_bonne_lettre_et_la_correction():
    params = dd.parametres(QCM, "claude-haiku-5-5")
    texte = json.dumps(params, ensure_ascii=False)
    assert "Bonne réponse : C (2) : $2014$" in texte
    assert "CORRECTION-VERIFIEE" in texte
    assert "Mauvaises options à diagnostiquer (indices) : 0, 1, 3" in texte
    assert all(c in dd.CONSIGNE for c in dd.CATEGORIES)
    assert params["system"][0]["cache_control"] == {"type": "ephemeral"}


def test_reflexion_coupee_selon_le_modele():
    # Sonnet 5.5 renvoie une erreur 400 sur {"type": "disabled"} : il faut "between_tools".
    haiku = dd.parametres(QCM, "claude-haiku-5-5")
    sonnet = dd.parametres(QCM, "claude-sonnet-5-5")
    assert haiku["thinking"] == {"type": "disabled"} and haiku["model"] == "claude-haiku-5-5"
    assert sonnet["thinking"] == {"type": "between_tools"} and sonnet["model"] == "claude-sonnet-5-5"
    assert haiku["output_config"] == sonnet["output_config"] == {"effort": "low"}


def test_cache_distinct_par_modele():
    assert dd.fichier_cache(QCM, "claude-haiku-5-5") != dd.fichier_cache(QCM, "claude-sonnet-5-5")


# ================================================================= validation
def test_reponse_valide_retenue_et_normalisee():
    r = {"options": {"0": option(), 1: option("signe"), "D": option(plausible=False)}}  # indice entier, lettre
    options, problemes, _ = dd.valider(QCM, r)
    assert problemes == []
    assert list(options) == ["0", "1", "3"]
    assert options["3"]["plausible"] is False and options["1"]["categorie"] == "signe"


def test_rejette_la_bonne_option_ou_une_mauvaise_oubliee():
    r = reponse_valide()
    r["options"]["2"] = option()
    assert any("bonne option (C)" in p for p in dd.valider(QCM, r)[1])
    r = reponse_valide()
    del r["options"]["3"]
    assert dd.valider(QCM, r)[1] == ["option(s) manquante(s) : D"]
    assert dd.valider(QCM, {"autre": 1})[1] == ['pas de champ "options"']


def test_taxonomie_et_champs_obligatoires():
    r = reponse_valide()
    r["options"]["0"] = option(categorie="etourderie")
    assert dd.valider(QCM, r)[1] == ["A : catégorie inconnue « etourderie »"]
    r["options"]["0"] = option(retour="  ")
    assert dd.valider(QCM, r)[1] == ["A : retour vide"]
    r["options"]["0"] = option(plausible="oui")
    assert dd.valider(QCM, r)[1] == ["A : « plausible » n'est pas un booléen"]


def test_heuristique_retour_qui_donne_la_reponse():
    assert dd.donne_la_reponse("Relis l'énoncé : la bonne réponse est C.", QCM)
    assert dd.donne_la_reponse("La réponse correcte est $2014$.", QCM)
    assert dd.donne_la_reponse("Il fallait cocher la troisième.", QCM)
    assert dd.donne_la_reponse("C'est donc la réponse C qu'il fallait.", QCM)
    assert dd.donne_la_reponse("Choisis plutôt l'option (C).", QCM)
    # Contrôles : un retour qui pointe l'erreur, ou qui cite l'option choisie (fausse), passe.
    assert not dd.donne_la_reponse("Tu as oublié le facteur $\\frac12$ : refais le calcul.", QCM)
    assert not dd.donne_la_reponse("L'option A vient d'une soustraction de 36 au lieu de 34.", QCM)
    # La fuite n'invalide plus la question : le bilan écarte l'option seule (voir le test du lot).
    r = reponse_valide()
    r["options"]["1"] = option(retour="Attention, la bonne réponse est C.")
    assert dd.valider(QCM, r)[1] == []


# ================================================================= lecture tolérante
def test_lecture_tolerante_latex_imbrique():
    # \f (\frac), \t (\theta) et \n devant neq lus comme caractères de contrôle, deux niveaux plus bas,
    # avec du texte (et des accolades) avant le bloc JSON.
    texte = ('Analyse : $\\frac{1}{2}$.\n```json\n'
             '{"options": {"0": {"erreur": "e", "categorie": "calcul", '
             '"retour": "Tu as \\frac{1}{2}, \\theta \\neq 0 et \\sqrt{2}.", "plausible": true}}}\n```')
    d = dd.lire_reponse(texte)
    assert d["options"]["0"]["retour"] == "Tu as \\frac{1}{2}, \\theta \\neq 0 et \\sqrt{2}."
    # JSON valide d'emblée mais \frac lu comme saut de page : restauré aussi.
    d = dd.lire_reponse('{"options": {"1": {"retour": "\\frac12"}}}')
    assert d["options"]["1"]["retour"] == "\\frac12"


def test_lecture_sans_options_refusee():
    try:
        dd.lire_reponse('{"solution": "x"}')
    except ValueError:
        return
    raise AssertionError("une réponse sans « options » doit être refusée")


# ================================================================= lot simulé et bilan
def message(texte, sortie=300):
    return NS(content=[NS(type="text", text=texte)], stop_reason="end_turn", stop_details=None,
              model="claude-haiku-5-5",
              usage=NS(input_tokens=1200, output_tokens=sortie, cache_read_input_tokens=0,
                       cache_creation_input_tokens=0))


class Lots:
    def __init__(self, reponses):
        self.reponses, self.envoyes = reponses, []

    def create(self, requests):
        self.envoyes.append(requests)
        return NS(id=f"msgbatch_{len(self.envoyes)}")

    def retrieve(self, lot_id):
        return NS(processing_status="ended", request_counts=NS(processing=0, succeeded=1))

    def results(self, lot_id):
        for requete in self.envoyes[int(lot_id.split("_")[1]) - 1]:
            yield NS(custom_id=requete["custom_id"], result=NS(type="succeeded", message=message(self.reponses.pop(0))))


def test_lot_soumis_recupere_puis_bilan(tmp_path, monkeypatch):
    monkeypatch.setattr(dd, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(dd, "LOTS", tmp_path / "lots")
    monkeypatch.setattr(dd, "SORTIE", tmp_path / "distracteurs" / "distracteurs.json")
    monkeypatch.setattr(dd, "ROOT", tmp_path)
    monkeypatch.setattr(rs, "TRAVAIL", tmp_path)
    invalide = dict(QCM, id="t-q2")
    reponse_qui_donne = reponse_valide()
    reponse_qui_donne["options"]["0"]["retour"] = "La bonne réponse est C."
    lots = Lots([json.dumps(reponse_valide()), json.dumps(reponse_qui_donne)])
    client = NS(messages=NS(batches=lots))
    modele = "claude-sonnet-5-5"
    kwargs = dict(modele=modele, lots=dd.LOTS, prefixe="d", client=client,
                  fichier=lambda q: dd.fichier_cache(q, modele), params=lambda q: dd.parametres(q, modele),
                  estimer=lambda qs: dd.estimation(qs, modele))
    rs.soumettre([QCM, invalide], budget=1.0, **kwargs)
    envoyee = lots.envoyes[0][0]
    assert envoyee["params"]["thinking"] == {"type": "between_tools"} and envoyee["custom_id"] == "d00000"

    rs.recuperer(modele=modele, lots=dd.LOTS, cache=dd.CACHE, etape="distracteurs", lire=dd.lire_reponse,
                 client=client)
    assert dd.fichier_cache(QCM, modele).exists() and dd.fichier_cache(invalide, modele).exists()
    journal = [json.loads(l) for l in (tmp_path / "journal.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {j["etape"] for j in journal} == {"distracteurs"} and len(journal) == 2

    rs.soumettre([QCM, invalide], budget=1.0, **kwargs)  # tout est en cache : rien n'est renvoyé
    assert len(lots.envoyes) == 1
    assert dd.sortie_mesuree([QCM, invalide], modele) == (300, 2)
    assert dd.sortie_mesuree([QCM, invalide], "claude-haiku-5-5") is None  # pas de mélange entre modèles

    monkeypatch.setattr(dd, "CACHE_FUITES", tmp_path / "fuites")
    dd.bilan([QCM, invalide], modele)
    ecrit = json.loads(dd.SORTIE.read_text(encoding="utf-8"))
    assert set(ecrit["t-q1"]["options"]) == {"0", "1", "3"}
    assert set(ecrit["t-q2"]["options"]) == {"1", "3"}  # seule l'option qui donne la réponse est écartée
    assert "_jetons_sortie" not in json.dumps(ecrit)
    fuites = json.loads((tmp_path / "distracteurs" / "fuites_sonnet-5-5.json").read_text(encoding="utf-8"))
    assert list(fuites) == ["t-q2"] and list(fuites["t-q2"]) == ["0"]
    assert fuites["t-q2"]["0"]["source"] == "heuristique" and fuites["t-q2"]["0"]["retour"] == "La bonne réponse est C."
    assert fuites["t-q2"]["0"]["statut_v2"] == "absent"  # pas encore réécrit


# ================================================================= juge des fuites
def item(retours=None):
    return dd.item_juge(QCM, {k: option(retour=r) for k, r in (retours or {
        "0": "Tu as oublié le facteur $\\frac12$.", "1": "Le numérateur donne $4028$, il reste à diviser par 2.",
        "3": "Relis la somme."}).items()})


def test_requete_du_juge_une_question_et_ses_retours():
    params = dd.parametres_juge(item())
    texte = json.dumps(params, ensure_ascii=False)
    assert params["model"] == "claude-haiku-5-5" and params["thinking"] == {"type": "disabled"}
    assert params["output_config"] == {"effort": "low"}
    assert "Bonne réponse : C (2) : $2014$" in texte
    assert "Option A (0) choisie" in texte and "Option D (3) choisie" in texte and "Option C (2) choisie" not in texte
    assert "il reste à diviser par 2" in texte
    assert "CORRECTION-VERIFIEE" not in texte  # le juge n'a pas besoin de la correction
    assert texte.count("Question :") == 1 and [b["type"] for b in params["messages"][0]["content"]] == ["text"]
    assert dd.parametres_juge(item(), "claude-sonnet-5-5")["thinking"] == {"type": "between_tools"}


def test_cache_du_juge_par_modele_auteur_et_par_retours(tmp_path, monkeypatch):
    monkeypatch.setattr(dd, "CACHE_FUITES", tmp_path)
    haiku = dd.fichier_fuite(item(), "claude-haiku-5-5")
    sonnet = dd.fichier_fuite(item(), "claude-sonnet-5-5")
    assert haiku.parent.name == "haiku-5-5" and sonnet.parent.name == "sonnet-5-5"
    assert dd.fichier_fuite(item({"0": "a", "1": "b", "3": "c"}), "claude-haiku-5-5") != haiku  # retours changés


def test_lecture_des_verdicts(tmp_path, monkeypatch):
    monkeypatch.setattr(dd, "CACHE_FUITES", tmp_path)
    it = item()
    chemin = dd.fichier_fuite(it, "claude-haiku-5-5")
    chemin.parent.mkdir(parents=True)
    texte = ('Voici :\n{"options": {"0": {"fuite": false, "type": "aucune", "extrait": ""}, '
             '"1": {"fuite": true, "type": "etape", "extrait": "Le numérateur donne $4028$"}, '
             '"2": {"fuite": true, "type": "option", "extrait": "x"}, '
             '"3": {"fuite": "peut-être", "type": "aucune", "extrait": ""}}}')
    chemin.write_text(json.dumps(dd.lire_reponse(texte)), encoding="utf-8")
    avis = dd.verdicts(it, "claude-haiku-5-5")
    assert avis == {"0": {"fuite": False, "type": "aucune", "extrait": ""},
                    "1": {"fuite": True, "type": "etape", "extrait": "Le numérateur donne $4028$"}}
    # "2" n'est pas un retour jugé (bonne option), "3" a un verdict invalide : ignorés.
    assert dd.verdicts(item({"0": "autre"}), "claude-haiku-5-5") == {}


def test_bilan_ecarte_seulement_les_options_jugees_fuyantes(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(dd, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(dd, "CACHE_FUITES", tmp_path / "fuites")
    monkeypatch.setattr(dd, "SORTIE", tmp_path / "distracteurs" / "distracteurs.json")
    monkeypatch.setattr(dd, "ROOT", tmp_path)
    modele = "claude-haiku-5-5"
    r = {"options": {"0": option(retour="Tu as oublié le facteur $\\frac12$."),
                     "1": option(retour="Le numérateur donne $4028$, il reste à diviser par 2."),
                     "3": option(retour="Relis la somme.")}}
    dd.fichier_cache(QCM, modele).parent.mkdir(parents=True)
    dd.fichier_cache(QCM, modele).write_text(json.dumps(r), encoding="utf-8")
    [it] = dd.a_juger([QCM], modele)
    chemin = dd.fichier_fuite(it, modele)
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps({"options": {
        "0": {"fuite": False, "type": "aucune", "extrait": ""},
        "1": {"fuite": True, "type": "etape", "extrait": "Le numérateur donne $4028$"}}}), encoding="utf-8")
    # Le juge pour les retours de Sonnet ne compte pas pour ceux de Haiku.
    autre = dd.fichier_fuite(it, "claude-sonnet-5-5")
    autre.parent.mkdir(parents=True)
    autre.write_text(json.dumps({"options": {"0": {"fuite": True, "type": "valeur", "extrait": "x"}}}),
                     encoding="utf-8")

    dd.bilan([QCM], modele)
    ecrit = json.loads(dd.SORTIE.read_text(encoding="utf-8"))
    assert set(ecrit["t-q1"]["options"]) == {"0", "3"}  # « 3 » sans verdict : gardé et signalé
    fuites = json.loads((tmp_path / "distracteurs" / "fuites_haiku-5-5.json").read_text(encoding="utf-8"))
    assert set(fuites["t-q1"]) == {"1"} and fuites["t-q1"]["1"]["source"] == "juge"
    assert fuites["t-q1"]["1"]["type"] == "etape"
    sortie = capsys.readouterr().out
    assert "2 jugés, fuites juge 1 (50%)" in sortie and "sans verdict" in sortie


def test_juge_direct_en_cache_et_sous_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(dd, "CACHE_FUITES", tmp_path / "fuites")
    monkeypatch.setattr(dd, "TRAVAIL", tmp_path)
    appels = []

    def create(**params):
        appels.append(params)
        return message('{"options": {"0": {"fuite": false, "type": "aucune", "extrait": ""}}}', sortie=40)

    client = NS(messages=NS(create=create))
    it = item({"0": "Relis la somme."})
    dd.juger_fuites([it], "claude-haiku-5-5", dd.JUGE, budget=1.0, client=client)
    assert dd.verdicts(it, "claude-haiku-5-5") == {"0": {"fuite": False, "type": "aucune", "extrait": ""}}
    dd.juger_fuites([it], "claude-haiku-5-5", dd.JUGE, budget=1.0, client=client)  # en cache : aucun appel
    assert len(appels) == 1
    autre = item({"0": "Autre retour."})
    dd.juger_fuites([autre], "claude-haiku-5-5", dd.JUGE, budget=0.0, client=client)  # budget nul : aucun appel
    assert len(appels) == 1


def test_rediger_solutions_garde_ses_valeurs_par_defaut(tmp_path, monkeypatch):
    # Sans argument nommé, le lot partagé reste celui des corrections : Opus, cache_solutions, étape « solution ».
    monkeypatch.setattr(rs, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(rs, "LOTS", tmp_path / "lots")
    monkeypatch.setattr(rs, "TRAVAIL", tmp_path)
    q = {k: v for k, v in QCM.items() if k != "solution_verifiee"}
    # Texte avant le JSON et antislash non doublé : le lecteur par défaut (ancre "solution") répare.
    lots = Lots(['Je résous.\n{"solution": "On a \\sqrt{2}.", "option": 2, "confiance": 0.9}'])
    client = NS(messages=NS(batches=lots))
    rs.soumettre([q], budget=1.0, client=client)
    envoyee = lots.envoyes[0][0]
    assert envoyee["custom_id"] == "s00000" and envoyee["params"]["model"] == rs.MODELE
    assert "bonne_reponse" not in json.dumps(envoyee["params"])
    rs.recuperer(client=client)
    resultat = json.loads(rs.fichier_cache(q).read_text(encoding="utf-8"))
    assert resultat["option"] == 2 and resultat["solution"] == "On a \\sqrt{2}."
    journal = json.loads((tmp_path / "journal.jsonl").read_text(encoding="utf-8"))
    assert journal["etape"] == "solution"


# ================================================================= v2 : juge, évaluation, réécriture
def test_cle_v1_du_diagnostic_inchangee_et_v2_distincte():
    # Le cache v1 est payé : sa clé doit rester celle calculée avant l'ajout des versions.
    import hashlib
    h = hashlib.sha256()
    for part in ("claude-sonnet-5-5", json.dumps({"type": "between_tools"}), "low", dd.CONSIGNE, dd.demande(QCM)):
        h.update(part.encode("utf-8"))
    assert dd.fichier_cache(QCM, "claude-sonnet-5-5").name == f"t-q1-sonnet-5-5-{h.hexdigest()[:12]}.json"
    v2 = dd.fichier_cache(QCM, "claude-sonnet-5-5", "v2")
    assert v2.name.startswith("t-q1-sonnet-5-5-v2-")
    texte = json.dumps(dd.parametres(QCM, "claude-sonnet-5-5", "v2"), ensure_ascii=False)
    assert dd.RUBRIQUE in dd.CONSIGNE_V2 and "Mauvaises options à diagnostiquer (clés) : A, B, D" in texte
    assert dd.RUBRIQUE not in dd.CONSIGNE  # v1 intacte


def test_cle_du_juge_couvre_modele_juge_et_version(tmp_path, monkeypatch):
    monkeypatch.setattr(dd, "CACHE_FUITES", tmp_path)
    auteur = "claude-sonnet-5-5"
    cles = {dd.fichier_fuite(item(), auteur, j, v) for j in dd.MODELES.values() for v in ("v1", "v2")}
    assert len(cles) == 4  # aucun verdict v1, ni d'un autre juge, n'est réutilisé
    assert dd.fichier_fuite(item(), auteur, "claude-sonnet-5-5", "v2").name.startswith("t-q1-sonnet-5-5-v2-")
    params = dd.parametres_juge(item(), "claude-sonnet-5-5", "v2")
    assert params["thinking"] == {"type": "between_tools"} and dd.RUBRIQUE in params["system"][0]["text"]


def test_renumerotation_et_case_vide_sur_la_bonne_option():
    # Clés 0, 1, 2 pour les mauvaises options A, B, D (bonne : C) : remises à leurs indices.
    r = {"options": {"0": option(), "1": option("signe"), "2": option("unite")}}
    options, problemes, remarques = dd.valider(QCM, r)
    assert problemes == [] and options["3"]["categorie"] == "unite" and options["1"]["categorie"] == "signe"
    assert remarques == ["options renumérotées 0..m-1, remises à leurs indices"]
    # Case laissée pour la bonne option (null, vide, « non applicable ») : ignorée.
    for vide in (None, option(retour=""), {**option(), "erreur": "Cas non applicable : bonne réponse"}):
        r = {"options": {**reponse_valide()["options"], "2": vide}}
        options, problemes, remarques = dd.valider(QCM, r)
        assert problemes == [] and set(options) == {"0", "1", "3"}
        assert remarques == ["case vide sur la bonne option ignorée"]
    # Un vrai diagnostic sur la bonne option reste un problème (réponse stockée à vérifier).
    r = {"options": {**reponse_valide()["options"], "2": option(retour="Tu as mal développé.")}}
    assert dd.valider(QCM, r)[1] == ["diagnostique la bonne option (C)"]


def test_metriques_et_kappa():
    m = dd.metriques([(True, True)] * 41 + [(False, True)] * 19 + [(True, False)] * 19 + [(False, False)] * 65)
    assert (m["precision"], m["rappel"], m["f1"], m["kappa"]) == (0.683, 0.683, 0.683, 0.457)
    assert dd.metriques([(True, True), (False, False)])["kappa"] == 1.0


def ecrire(chemin, donnees):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees), encoding="utf-8")


def preparer_question_jugee(tmp_path, monkeypatch, modele="claude-sonnet-5-5"):
    for nom, sous in (("CACHE", "cache"), ("CACHE_FUITES", "fuites"), ("CACHE_RETOURS", "retours")):
        monkeypatch.setattr(dd, nom, tmp_path / sous)
    monkeypatch.setattr(dd, "SORTIE", tmp_path / "distracteurs" / "distracteurs.json")
    monkeypatch.setattr(dd, "ROOT", tmp_path)
    r = {"options": {"0": option(retour="Tu as oublié le facteur $\\frac12$."),
                     "1": option(retour="Le numérateur donne $4028$, il reste à diviser par 2."),
                     "3": option(retour="Relis la somme.")}}
    ecrire(dd.fichier_cache(QCM, modele), r)
    [it] = dd.a_juger([QCM], modele)
    ecrire(dd.fichier_fuite(it, modele), {"options": {
        "0": {"fuite": False, "type": "aucune", "extrait": ""},
        "1": {"fuite": True, "type": "etape", "extrait": "Le numérateur donne $4028$"},
        "3": {"fuite": True, "type": "valeur", "extrait": "x"}}})
    return modele


def test_evaluation_contre_un_etalon(tmp_path, monkeypatch):
    modele = preparer_question_jugee(tmp_path, monkeypatch)
    monkeypatch.setattr(dd, "charger_questions", lambda: [QCM])
    etalon = tmp_path / "etalon.json"
    etalon.write_text(json.dumps({"t-q1|0": False, "t-q1|1": True, "t-q1|3": False, "absente|0": True}),
                      encoding="utf-8")
    r = dd.evaluer_juge([etalon], modele)["etalons"]["etalon.json"]
    assert r["evalues"] == 3 and r["manquants"] == [{"cle": "absente|0", "raison": "pas de diagnostic valide"}]
    assert (r["juge"]["vp"], r["juge"]["fp"], r["juge"]["fn"], r["juge"]["vn"]) == (1, 1, 0, 1)
    assert [d["cle"] for d in r["desaccords"]] == ["t-q1|3"]


def test_reecriture_seulement_des_retours_qui_fuient(tmp_path, monkeypatch):
    modele = preparer_question_jugee(tmp_path, monkeypatch)
    [it] = dd.a_regenerer([QCM], modele)
    assert set(it["a_reecrire"]) == {"1", "3"}
    params = dd.parametres_retours(it, modele)
    texte = json.dumps(params, ensure_ascii=False)
    assert params["model"] == modele and params["thinking"] == {"type": "between_tools"}
    assert "Option B choisie" in texte and "Option D choisie" in texte and "Option A choisie" not in texte
    assert "Passage qui donne la réponse : « Le numérateur donne $4028$ »" in texte
    assert "CORRECTION-VERIFIEE" in texte and dd.RUBRIQUE in params["system"][0]["text"]


def test_bilan_prefere_un_v2_sans_fuite(tmp_path, monkeypatch):
    modele = preparer_question_jugee(tmp_path, monkeypatch)
    [it] = dd.a_regenerer([QCM], modele)
    # Réécriture : B et D réécrits (clés en lettres) ; une clé non demandée (A) est ignorée.
    ecrire(dd.fichier_retours(it, modele), {"options": {"B": {"retour": "Revois la factorisation du numérateur."},
                                                        "D": {"retour": "La réponse est 2014."},
                                                        "A": {"retour": "ignoré"}}})
    assert dd.retours_v2(it, modele) == {"1": "Revois la factorisation du numérateur.", "3": "La réponse est 2014."}
    items = dd.a_juger([QCM], modele)
    assert len(items) == 2 and set(items[1]["retours"]) == {"1", "3"}  # v1 puis v2 à juger
    ecrire(dd.fichier_fuite(items[1], modele), {"options": {
        "1": {"fuite": False, "type": "aucune", "extrait": ""},
        "3": {"fuite": True, "type": "valeur", "extrait": "2014"}}})
    dd.bilan([QCM], modele)
    ecrit = json.loads(dd.SORTIE.read_text(encoding="utf-8"))["t-q1"]["options"]
    assert set(ecrit) == {"0", "1"}
    assert ecrit["1"]["retour"] == "Revois la factorisation du numérateur."
    assert ecrit["1"]["erreur"] == option()["erreur"] and ecrit["0"]["retour"] == "Tu as oublié le facteur $\\frac12$."
    fuites = json.loads((tmp_path / "distracteurs" / "fuites_sonnet-5-5.json").read_text(encoding="utf-8"))
    assert list(fuites["t-q1"]) == ["3"] and fuites["t-q1"]["3"]["statut_v2"] == "fuite"


def test_bilan_liste_les_reponses_stockees_suspectes(tmp_path, monkeypatch, capsys):
    preparer_question_jugee(tmp_path, monkeypatch)
    suspecte = dict(QCM, id="t-q9")
    ecrire(dd.fichier_cache(suspecte, "claude-sonnet-5-5"),
           {"options": {**reponse_valide()["options"], "2": option(retour="Tu as mal développé.")}})
    dd.bilan([QCM, suspecte], "claude-sonnet-5-5")
    sortie = capsys.readouterr().out
    assert "réponse stockée à vérifier" in sortie and "à valider : t-q9" in sortie


def test_estimation_plus_chere_pour_sonnet_et_suit_la_mesure():
    haiku = dd.estimation([QCM] * 10, "claude-haiku-5-5")
    sonnet = dd.estimation([QCM] * 10, "claude-sonnet-5-5")
    assert 0 < haiku < sonnet
    assert dd.estimation([QCM] * 10, "claude-haiku-5-5", 700) > haiku
    assert dd.estimation([], "claude-haiku-5-5") == 0.0
