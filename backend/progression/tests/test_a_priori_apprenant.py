"""Mémoire entre sessions : une session d'entraînement part de l'état de l'apprenant.

L'état est calculé une fois, à partir des sessions précédentes seulement, et renvoyé au moteur
à chaque sélection. Les mesures (diagnostic, concours blanc) et les révisions n'en reçoivent jamais,
pour que les diagnostics avant / après restent des mesures indépendantes.
"""

from quiz.models import Session

from .conftest import demarrer, repondre


def selections(fake_ia):
    return fake_ia.charges("/selection")


def test_entrainement_recoit_l_etat_des_sessions_precedentes(api_candidat, candidat, creer_question, passe, fake_ia):
    anciennes = [creer_question(f"ensa-2020-maths-q0{i}") for i in range(1, 4)]
    passe(candidat, anciennes, [True, False, None])
    creer_question("ensa-2024-maths-q01")
    creer_question("ensa-2024-maths-q02")

    sid = demarrer(api_candidat, mode="entrainement", matiere="mathematiques").json()["id"]
    etats = fake_ia.charges("/apprenant/etat")
    assert len(etats) == 1
    historique = etats[0]["historique"]
    assert sorted(h["cle"] for h in historique) == [q.cle for q in anciennes]   # rien de la session en cours
    assert sorted(h["note"] for h in historique if h["note"] is not None) == [0.0, 1.0]
    assert any(h["note"] is None for h in historique)                             # « je ne sais pas » transmis
    assert selections(fake_ia)[-1]["a_priori"]["chapitres"] == {"M01": {"theta": 0.4, "sd": 0.5}}

    cle = Session.objects.get(pk=sid).question_courante.cle
    repondre(api_candidat, sid, cle, "1")
    # Même a priori renvoyé, pas recalculé à partir des réponses de la session en cours.
    assert len(fake_ia.charges("/apprenant/etat")) == 1
    assert selections(fake_ia)[-1]["a_priori"] == selections(fake_ia)[0]["a_priori"]


def test_sans_historique_pas_d_a_priori(api_candidat, creer_question, fake_ia):
    creer_question("ensa-2024-maths-q01")
    demarrer(api_candidat, mode="entrainement", matiere="mathematiques")
    assert fake_ia.charges("/apprenant/etat") == []
    assert "a_priori" not in selections(fake_ia)[-1]


def test_mesures_et_revisions_n_ont_jamais_d_a_priori(api_candidat, candidat, creer_question, passe, fake_ia):
    passe(candidat, [creer_question("ensa-2020-maths-q01")], [True])
    for i in range(1, 4):
        creer_question(f"ensam-2014-maths-q0{i}", concours="ENSAM", annee=2014)
    demarrer(api_candidat, mode="concours_blanc", sujet="ensam-2014-maths")
    demarrer(api_candidat, mode="adaptatif", matiere="mathematiques")
    assert fake_ia.charges("/apprenant/etat") == []
    assert all("a_priori" not in s for s in selections(fake_ia))
    # Témoin : une session d'entraînement du même élève en reçoit un.
    demarrer(api_candidat, mode="entrainement", matiere="mathematiques")
    assert "a_priori" in selections(fake_ia)[-1]


def test_service_absent_la_session_demarre_sans_a_priori(api_candidat, candidat, creer_question, passe, ia_hors_ligne):
    passe(candidat, [creer_question("ensa-2020-maths-q01")], [True])
    creer_question("ensa-2024-maths-q01")
    r = demarrer(api_candidat, mode="entrainement", matiere="mathematiques")
    assert r.status_code == 201
    assert Session.objects.get(pk=r.json()["id"]).a_priori is None
