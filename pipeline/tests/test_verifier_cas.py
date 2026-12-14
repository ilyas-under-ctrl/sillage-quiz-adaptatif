"""Tests de la vérification par calcul formel (pipeline/verifier_cas.py, pipeline/cas_bac_a_sable.py).

Depuis la racine du dépôt :
    .venv/Scripts/python -m pytest pipeline/tests/test_verifier_cas.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cas_bac_a_sable as bac  # noqa: E402
import verifier_cas as v  # noqa: E402


def question(**champs) -> dict:
    q = {"id": "test-q01", "matiere": "mathematiques", "type": "qcm", "chapitre": "M01", "enonce": "",
         "options": [], "bonne_reponse": None, "provenance_reponse": "modele", "contexte": None, "figure": None}
    q.update(champs)
    return q


# =============================================================== bac à sable
INTERDITS = {
    "import os": "import os\nos.system('echo x')",
    "import sys": "import sys",
    "import subprocess": "import subprocess",
    "import socket": "import socket",
    "from os import system": "from os import system",
    "import numpy": "import numpy",
    "sous-module sympy": "from sympy.utilities import lambdify",
    "open": "f = open('marqueur', 'w')",
    "exec": "exec('reponse = 1')",
    "eval": "reponse = eval('1')",
    "compile": "c = compile('1', 'a', 'eval')",
    "getattr": "from sympy import *\nreponse = getattr(pi, 'evalf')()",
    "__import__": "m = __import__('os')",
    "attribut dunder": "reponse = (1).__class__",
    "évasion classique": "reponse = ().__class__.__bases__[0].__subclasses__()",
    "attribut privé": "from sympy import *\nreponse = pi._args",
    "cadre de générateur": "g = (i for i in [1])\nreponse = g.gi_frame",
    "sympify d'une chaîne": "from sympy import *\nreponse = sympify('1+1')",
    "chaîne exécutable": "from sympy import *\nreponse = S(\"__import__('os').getcwd()\")",
    "lambdify": "from sympy import *\nf = lambdify(Symbol('x'), Symbol('x'))",
    "f-string": "x = 1\nreponse = f'{x}'",
    "classe": "class A:\n    pass",
    "try": "try:\n    reponse = 1\nexcept Exception:\n    pass",
    "globals": "reponse = globals()",
    "with": "with x:\n    pass",
    "syntaxe": "reponse = = 1",
    "getattr déguisé via fractions":
        'import fractions\nreponse = fractions.operator.attrgetter("sys")(fractions).modules["os"].getcwd()',
}


@pytest.mark.parametrize("code", INTERDITS.values(), ids=INTERDITS.keys())
def test_programme_interdit_refuse_sans_execution(code, monkeypatch):
    lances = []
    monkeypatch.setattr(bac.subprocess, "Popen", lambda *a, **k: lances.append(a) or pytest.fail("exécuté"))
    assert bac.verifier_programme(code)
    resultat = bac.executer(code)
    assert resultat.statut == "refuse" and resultat.raisons
    assert lances == []


def test_programme_refuse_n_ecrit_pas_de_fichier(tmp_path):
    marqueur = tmp_path / "marqueur"
    resultat = bac.executer(f"f = open({str(marqueur)!r}, 'w')\nf.write('x')")
    assert resultat.statut == "refuse"
    assert not marqueur.exists()


def test_programme_admis_execute():
    resultat = bac.executer("from sympy import *\nimport math\nfrom fractions import Fraction\n"
                            "x = Symbol('x')\nreponse = integrate(x**2, (x, 0, 3)) + Fraction(1, 2)")
    assert resultat.statut == "ok", resultat.raisons
    assert resultat.valeur["texte"] == "19/2"


def test_modules_autorises_sans_sous_modules():
    # `from sympy import *` ne donne pas accès aux sous-modules (polys, utilities…) ni fractions à sys.
    resultat = bac.executer("from sympy import *\nreponse = polys")
    assert resultat.statut == "erreur" and "NameError" in resultat.raisons[0]
    resultat = bac.executer("import fractions\nreponse = fractions.numbers")
    assert resultat.statut == "erreur" and "AttributeError" in resultat.raisons[0]
    resultat = bac.executer("import fractions\nimport math\nreponse = fractions.Fraction(1, 3) + math.floor(2.5)")
    assert resultat.statut == "ok" and resultat.valeur["texte"] == "7/3"


def test_chaine_construite_a_l_execution_refusee_par_sympy():
    # La chaîne « sin(x) » échappe à l'analyse statique ; le parseur bridé de SymPy la refuse.
    resultat = bac.executer("from sympy import *\nreponse = S(str(sin(Symbol('x'))))")
    assert resultat.statut == "erreur"
    assert "refusee" in resultat.raisons[0]


def test_environnement_sans_cle_api(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secret-de-test")
    assert "GEMINI_API_KEY" not in bac._environnement_minimal()


def test_delai_depasse():
    resultat = bac.executer("while True:\n    pass", delai=4)
    assert resultat.statut == "delai_depasse"
    assert resultat.duree_s < 4 + 5


# =============================================================== niveau 1
def test_reponse_coherente_avec_reponse_numerique():
    q = question(type="reponse_courte", reponse=r"$I = \dfrac{415}{2}$", reponse_numerique=207.5, tolerance=0.01)
    assert v.controle_reponse_numerique(q)["statut"] == "coherent"


def test_reponse_avec_unite_et_approximation():
    q = question(type="reponse_courte", reponse=r"$g'(1) = \dfrac{2}{3}$", reponse_numerique=0.6667, tolerance=0.01)
    assert v.controle_reponse_numerique(q)["statut"] == "coherent"
    q = question(type="reponse_courte", reponse=r"$P = 50\ \mathrm{g}$", reponse_numerique=50, unite="g")
    assert v.controle_reponse_numerique(q)["statut"] == "coherent"


def test_reponse_incoherente_avec_reponse_numerique():
    q = question(type="reponse_courte", reponse=r"$P = 50\ \mathrm{g}$", reponse_numerique=60, tolerance=0.01)
    c = v.controle_reponse_numerique(q)
    assert c["statut"] == "incoherent"
    assert v.statut_final([c], attente=True)[0] == "desaccord"


def test_cible_nulle_tolerance_absolue():
    q = question(type="reponse_courte", reponse=r"$g'(x) = 0$", reponse_numerique=0, tolerance=0.01)
    assert v.controle_reponse_numerique(q)["statut"] == "coherent"


@pytest.mark.parametrize("reponse", [
    r"La limite n'existe pas : $\lim\limits_{x\to0^+} = 2$ et $\lim\limits_{x\to0^-} = -2$",
    r"$100 = 99 + \dfrac{99}{99}$",
    r"Les fonctions constantes",
    r"$S = ]-\infty\,;\,0]$",
])
def test_reponse_non_valeur_non_comparable(reponse):
    assert v.valeur_stockee(question(type="reponse_courte", reponse=reponse, reponse_numerique=None))[0] is None


def test_reponse_a_plusieurs_egalites_lue_comme_n_uplet():
    stockee, _ = v.valeur_stockee(question(type="reponse_courte", reponse=r"$a = 1,\ b = 1,\ c = 1,\ d = 0$"))
    assert v.texte_valeur(stockee) == "(1 ; 1 ; 1 ; 0)"


def test_options_numeriques_sans_anomalie():
    q = question(options=[r"$L = 1$", r"$L = \dfrac{\pi}{2}$", r"$L = +\infty$", r"$L = 0$"], bonne_reponse=2)
    analyse = v.analyser_options(q)
    assert analyse["numerique"] and not analyse["anomalies"]


def test_options_de_meme_valeur():
    q = question(options=[r"$\dfrac{1}{2}$", r"$0{,}5$", r"$2$", r"$3$"], bonne_reponse=0)
    analyse = v.analyser_options(q)
    assert [a["code"] for a in analyse["anomalies"]] == ["options_de_meme_valeur"]
    assert analyse["anomalies"][0]["options"] == [0, 1]


def test_options_symboliques_de_meme_valeur():
    q = question(options=[r"$\dfrac{1}{\sqrt{a}}$", r"$\dfrac{\sqrt{a}}{a}$", r"$-\dfrac{1}{\sqrt{a}}$"], bonne_reponse=0)
    assert [a["code"] for a in v.analyser_options(q)["anomalies"]] == ["options_de_meme_valeur"]


def test_option_non_analysable():
    q = question(options=[r"$\dfrac{1}{2}$", r"$\dfrac{1}{3}$", r"$\dfrac{1}{4}$", r"$\dfrac{1}{$"], bonne_reponse=0)
    anomalies = v.analyser_options(q)["anomalies"]
    assert [a["code"] for a in anomalies] == ["option_non_analysable"] and anomalies[0]["options"] == [3]


def test_qcm_textuel_sans_anomalie():
    q = question(options=["Une journée et demie", "Deux journées", "Trois journées"], bonne_reponse=1)
    analyse = v.analyser_options(q)
    assert not analyse["numerique"] and not analyse["anomalies"]


def test_membre_gauche_incoherent():
    q = question(options=[r"$S = \emptyset$", r"$L = \mathbb{C}$", r"$S$ = le cercle de centre $(1,0)$",
                          r"$S$ = la droite $x = 1$"], bonne_reponse=2)
    anomalies = v.analyser_options(q)["anomalies"]
    assert anomalies[0]["code"] == "membre_gauche_incoherent" and anomalies[0]["options"] == [1]


def test_options_physique_avec_unites():
    q = question(matiere="physique", options=[r"$800\ \mu\mathrm{J}$", r"$870\ \mu\mathrm{J}$", r"$950\ \mu\mathrm{J}$"],
                 bonne_reponse=2)
    analyse = v.analyser_options(q)
    assert analyse["numerique"] and [o["texte"] for o in analyse["valeurs"]] == ["800", "870", "950"]
    assert v.eligibilite_niveau2(q, analyse) is not None


def test_calcul_direct_verifie():
    q = question(enonce=r"La valeur de l'intégrale $$I = \int_0^{1} x^2\,dx$$ est :",
                 options=[r"$\dfrac{1}{2}$", r"$\dfrac{1}{3}$", r"$1$"], bonne_reponse=1)
    c = v.controle_calcul_direct(q, v.analyser_options(q), delai=20)
    assert c["statut"] == "verifie", c


def test_calcul_direct_desaccord():
    q = question(type="reponse_courte", enonce=r"Calculer $I = \int_0^{2} x\,dx$", reponse="$I = 3$",
                 reponse_numerique=3)
    c = v.controle_calcul_direct(q, None, delai=20)
    assert c["statut"] == "desaccord" and c["raison"] == "valeur_differente"


def test_calcul_direct_ignore_les_enonces_a_variable_libre():
    q = question(type="reponse_courte", enonce=r"Soit $f(x) = x^2$. Calculer $f'(1)$.", reponse="$2$")
    assert v.candidat_calcul_direct(q) is None


def test_correspondance_approchee_d_options_decimales():
    q = question(options=[r"$p = 1.041\%$", r"$p = 1.089\%$", r"$p = 1.025\%$", r"$p = 1\%$"], bonne_reponse=1)
    analyse = v.analyser_options(q)
    calcule = v.serialiser(v.sp.Rational(10893, 1000000))  # 1,0893 % : arrondi de l'option 1
    assert v.correspondances(calcule, analyse["valeurs"]) == ([1], "approchee")


# =============================================================== niveau 2
class FauxAppel:
    def __init__(self, texte):
        self.texte, self.jetons_entree, self.jetons_sortie, self.duree_s = texte, 10, 20, 0.1


class FauxFournisseur:
    nom, modele = "faux", "faux-1"

    def __init__(self, programme: str):
        self.programme = programme
        self.demandes: list[str] = []

    def generer(self, consigne, images, demande):
        assert images == []
        self.demandes.append(demande)
        return FauxAppel(json.dumps({"programme": self.programme, "remarque": "test"}))


QCM_INTEGRALE = question(
    id="test-q15", enonce=r"La valeur de l'intégrale $$I = \int_0^{\sqrt{3}} x^2\ln(x^2+1)\,dx$$ est :",
    options=[r"$I = \sqrt{3}\ln(2) - \dfrac{\pi}{9}$", r"$I = \sqrt{3}\ln(2) + \dfrac{\pi}{9}$",
             r"$I = 2\left(\sqrt{3}\ln(2) - \dfrac{\pi}{9}\right)$", r"$I = \sqrt{3}\ln(2)$"],
    bonne_reponse=2)
PROGRAMME_INTEGRALE = "from sympy import *\nx = Symbol('x')\nreponse = integrate(x**2*log(x**2+1), (x, 0, sqrt(3)))"


def test_niveau2_programme_correct_verifie_et_cache(tmp_path):
    faux = FauxFournisseur(PROGRAMME_INTEGRALE)
    modele = v.VerificateurModele(faux, dossier=tmp_path)
    c = modele.verifier(QCM_INTEGRALE, v.analyser_options(QCM_INTEGRALE))
    assert c["statut"] == "verifie", c
    assert "bonne_reponse" not in faux.demandes[0] and "2\\left" in faux.demandes[0]  # options oui, réponse non
    journal = (tmp_path / "journal.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(journal[0])["etape"] == "verification_cas"
    # deuxième passage : cache, aucun nouvel appel
    c2 = modele.verifier(QCM_INTEGRALE, v.analyser_options(QCM_INTEGRALE))
    assert c2["statut"] == "verifie" and c2["cache"] and len(faux.demandes) == 1


def test_niveau2_desaccord_qcm(tmp_path):
    q = {**QCM_INTEGRALE, "bonne_reponse": 0}  # réponse stockée fausse
    c = v.VerificateurModele(FauxFournisseur(PROGRAMME_INTEGRALE), dossier=tmp_path).verifier(q, v.analyser_options(q))
    assert c["statut"] == "desaccord" and c["raison"] == "autre_option" and c["options_egales"] == [2]


def test_niveau2_desaccord_aucune_option(tmp_path):
    faux = FauxFournisseur("from sympy import *\nreponse = Rational(7, 3)")
    c = v.VerificateurModele(faux, dossier=tmp_path).verifier(QCM_INTEGRALE, v.analyser_options(QCM_INTEGRALE))
    assert c["statut"] == "desaccord" and c["raison"] == "aucune_option"


def test_niveau2_reponse_courte_symbolique(tmp_path):
    q = question(type="reponse_courte", enonce=r"Calculer $A_n = \sum_{k=0}^{n} k$.",
                 reponse=r"$A_n = \dfrac{n(n+1)}{2}$", reponse_numerique=None)
    bon = "from sympy import *\nn, k = symbols('n k', integer=True)\nreponse = summation(k, (k, 0, n))"
    assert v.VerificateurModele(FauxFournisseur(bon), dossier=tmp_path).verifier(q, None)["statut"] == "verifie"
    faux = "from sympy import *\nn = Symbol('n')\nreponse = n*(n-1)/2"
    c = v.VerificateurModele(FauxFournisseur(faux), dossier=tmp_path / "b").verifier(q, None)
    assert c["statut"] == "desaccord"


def test_niveau2_reponse_corrige_reconnue(tmp_path):
    q = question(type="reponse_courte", enonce="Combien de mouchoirs par jour ?", reponse="$6$",
                 reponse_numerique=6, reponse_corrige="$12$")
    c = v.VerificateurModele(FauxFournisseur("reponse = 12"), dossier=tmp_path).verifier(q, None)
    assert c["statut"] == "desaccord" and c["raison"] == "egale_au_corrige_publie"


def test_niveau2_option_par_indice(tmp_path):
    q = question(enonce="Comparer les modules des racines non réelles.", options=[
        r"$|z_1| = |z_2|$", r"$|z_1| > |z_2|$", r"$|z_1| < |z_2|$"], bonne_reponse=0)
    c = v.VerificateurModele(FauxFournisseur("reponse = None\noption = 0"), dossier=tmp_path).verifier(q, v.analyser_options(q))
    assert c["statut"] == "verifie"


def test_niveau2_programme_dangereux_non_execute(tmp_path, monkeypatch):
    lances = []
    monkeypatch.setattr(bac.subprocess, "Popen", lambda *a, **k: lances.append(a) or pytest.fail("exécuté"))
    faux = FauxFournisseur("import os\nreponse = os.getcwd()")
    c = v.VerificateurModele(faux, dossier=tmp_path).verifier(QCM_INTEGRALE, {"numerique": False, "valeurs": []})
    assert c["statut"] == "non_verifiable" and "refuse" in c["raison"] and lances == []


def test_niveau2_hors_de_portee(tmp_path):
    c = v.VerificateurModele(FauxFournisseur("reponse = None"), dossier=tmp_path).verifier(
        QCM_INTEGRALE, v.analyser_options(QCM_INTEGRALE))
    assert c["statut"] == "non_verifiable"


def test_simulation_sans_appel(tmp_path):
    class Interdit(FauxFournisseur):
        def generer(self, *a, **k):
            raise AssertionError("appel en simulation")

    modele = v.VerificateurModele(Interdit(""), simulation=True, dossier=tmp_path)
    r = v.verifier_question("test.json", QCM_INTEGRALE, modele, delai=20)
    n2 = [c for c in r["controles"] if c["controle"] == "programme_modele"][0]
    assert n2["statut"] == "non_execute"
    assert r["statut"] == "verifie"  # le calcul direct de niveau 1 tranche déjà
    r = v.verifier_question("test.json", question(enonce="Trouver $m$.", options=["$1$", "$2$"], bonne_reponse=0),
                            modele, delai=20)
    assert r["statut"] == "en_attente"


def test_lire_json_tolerant():
    assert v.lire_json('```json\n{"programme": "reponse = 1"}\n```') == {"programme": "reponse = 1"}
    assert v.lire_json("Voici :\n```python\nreponse = 2\n```") == {"programme": "reponse = 2\n"}


def test_cle_absente(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        v.creer_fournisseur("gemini", None)
