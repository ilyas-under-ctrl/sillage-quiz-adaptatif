"""Correction d'une question par un validateur : une seule logique pour la file et l'audit.

Chaque champ réellement modifié laisse une ligne dans le registre d'erreurs
(CorrectionValidation) ; une nouvelle difficulté recale le paramètre IRT b.
"""

from django.db import transaction

from banque.models import Question
from banque.serializers import QuestionValidationSerializer

from .models import CorrectionValidation

B_PAR_DIFFICULTE = {1: -2.0, 2: -1.0, 3: 0.0, 4: 1.0, 5: 2.0}


def source_decision(champ: str) -> str:
    return {"chapitre": "classement", "matiere": "classement", "difficulte_estimee": "calibration"}.get(champ, "extraction")


def confiance(q: Question, champ: str) -> float | None:
    if champ == "chapitre":
        return q.confiance_classement
    if champ == "difficulte_estimee":
        return q.confiance_calibration
    return q.confiance_extraction


def corriger_question(q: Question, donnees: dict, validateur, commentaire: str = "") -> list[CorrectionValidation]:
    """Applique une correction partielle ; lève ValidationError si elle est incohérente.

    Renvoie les lignes du registre créées (une par champ corrigeable modifié).
    """
    avant = QuestionValidationSerializer(q).data
    s = QuestionValidationSerializer(q, data=donnees, partial=True)
    s.is_valid(raise_exception=True)
    lignes = []
    with transaction.atomic():
        s.save()
        apres = QuestionValidationSerializer(q).data
        for champ in QuestionValidationSerializer.CORRIGEABLES:
            if champ in donnees and avant.get(champ) != apres.get(champ):
                lignes.append(CorrectionValidation.objects.create(
                    question=q, validateur=validateur, decision="corrige", champ=champ,
                    valeur_proposee=avant.get(champ), valeur_corrigee=apres.get(champ),
                    confiance=confiance(q, champ), source_decision=source_decision(champ),
                    commentaire=str(commentaire or "")[:1000],
                ))
        if "difficulte_estimee" in donnees:
            q.b = B_PAR_DIFFICULTE[q.difficulte_estimee]
            q.save(update_fields=["b"])
    return lignes
