"""Une question dont la figure recadrée manque sur le disque n'est pas proposée.

Les images des annales sont hors dépôt : tant qu'elles ne sont pas régénérées,
une question « voir la figure » serait insoluble pour l'élève.
"""

from io import StringIO

from django.conf import settings
from django.core.management import call_command

from banque.models import Question
from quiz import services

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def test_question_sans_figure_sur_disque_exclue(creer_question):
    creer_question("SANS-FIGURE")
    creer_question("FIGURE-ABSENTE", figure="ensa-2024/q02.png")
    cles = set(services.questions_utilisables("mathematiques").values_list("cle", flat=True))
    assert cles == {"SANS-FIGURE"}


def test_question_dont_la_figure_existe_proposee(creer_question):
    (settings.FIGURES_DIR / "ensa-2024").mkdir()
    (settings.FIGURES_DIR / "ensa-2024" / "q02.png").write_bytes(PNG)
    creer_question("FIGURE-PRESENTE", figure="ensa-2024/q02.png")
    assert services.questions_utilisables("mathematiques").filter(cle="FIGURE-PRESENTE").exists()


def test_filtre_desactivable(creer_question, monkeypatch):
    monkeypatch.setattr(services, "EXCLURE_FIGURES_ABSENTES", False)
    creer_question("FIGURE-ABSENTE", figure="ensa-2024/q02.png")
    assert services.questions_utilisables("mathematiques").filter(cle="FIGURE-ABSENTE").exists()


def test_formes_diagnostiques_sans_figure_absente(creer_question):
    for i in range(60):
        creer_question(f"Q{i:02d}", origine="annale", figure="ensa-2024/manque.png" if i % 2 else "")
    call_command("creer_formes", taille=20, stdout=StringIO())
    dans_formes = Question.objects.exclude(forme="")
    assert dans_formes.exists()
    assert not dans_formes.exclude(figure="").exists()


def test_banque_sans_filtre_de_matiere_exclut_aussi(api_candidat, creer_question):
    creer_question("SANS-FIGURE")
    creer_question("FIGURE-ABSENTE", figure="ensa-2024/q02.png")
    cles = {q["cle"] for q in api_candidat.get("/api/questions/").json()["results"]}
    assert cles == {"SANS-FIGURE"}
