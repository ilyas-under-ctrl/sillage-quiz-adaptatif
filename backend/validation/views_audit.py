"""API de l'audit à l'aveugle (/api/validation/audit/…).

Ordre imposé : un élément est servi sans sa réponse ; la réponse du validateur
est enregistrée (une seule fois) ; alors seulement la réponse stockée, l'explication
et la solution sont révélées et les verdicts acceptés.
"""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from banque.models import Chapitre, Question
from banque.serializers import CHAMPS_CORRIGEABLES

from . import audit as A
from .models import RevueAudit
from .services import corriger_question
from .views import EstValidateur

AUCUN_AUDIT = {"detail": "Aucune campagne d'audit active. Lancer « manage.py creer_audit »."}


class AveugleSerializer(serializers.Serializer):
    reponse_option = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    reponse_texte = serializers.CharField(required=False, allow_blank=True, default="", max_length=500)
    ne_sait_pas = serializers.BooleanField(required=False, default=False)


class VerdictSerializer(serializers.Serializer):
    enonce_fidele = serializers.ChoiceField(choices=["oui", "non"])
    reponse_correcte = serializers.ChoiceField(choices=["oui", "non", "incertain"])
    chapitre_correct = serializers.ChoiceField(choices=["oui", "non"])
    chapitre_corrige = serializers.CharField(required=False, allow_blank=True, default="")
    concorde = serializers.BooleanField(required=False, allow_null=True, default=None)
    corrections = serializers.DictField(required=False, default=dict)
    commentaire = serializers.CharField(required=False, allow_blank=True, default="", max_length=2000)
    duree_secondes = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=6 * 3600)

    def validate_corrections(self, valeur):
        inconnus = set(valeur) - set(CHAMPS_CORRIGEABLES)
        if inconnus:
            raise serializers.ValidationError(f"Champs non corrigeables : {', '.join(sorted(inconnus))}.")
        return valeur

    def validate(self, attrs):
        if attrs["chapitre_correct"] == "non":
            code = attrs["chapitre_corrige"]
            if not code or not Chapitre.objects.filter(code=code).exists():
                raise serializers.ValidationError({"chapitre_corrige": "Chapitre corrigé attendu."})
        return attrs


def _audit_ou_404():
    audit = A.audit_actif()
    if audit is None:
        return None, Response(AUCUN_AUDIT, status=status.HTTP_404_NOT_FOUND)
    return audit, None


@api_view(["GET"])
@permission_classes([EstValidateur])
def campagne(request):
    """Campagne active et progression du validateur connecté."""
    audit, erreur = _audit_ou_404()
    return erreur or Response(A.progression(audit, request.user))


@api_view(["GET"])
@permission_classes([EstValidateur])
def suivant(request):
    """Élément en cours du validateur, sinon le prochain disponible (réservé pour lui)."""
    audit, erreur = _audit_ou_404()
    if erreur:
        return erreur
    revue = A.revue_en_cours(audit, request.user)
    if revue is None:
        with transaction.atomic():
            element = A.disponibles(audit, request.user).first()
            if element is None:
                return Response({"element": None, "progression": A.progression(audit, request.user)})
            revue = RevueAudit.objects.create(element=element, validateur=request.user)
    return Response({"element": A.charge_element(revue), "progression": A.progression(audit, request.user)})


def _ma_revue(request, pk: int) -> RevueAudit:
    return get_object_or_404(
        RevueAudit.objects.select_related("element__question__chapitre"),
        element_id=pk, validateur=request.user, element__audit__actif=True,
    )


@api_view(["POST"])
@permission_classes([EstValidateur])
def aveugle(request, pk: int):
    """Enregistre la réponse du validateur avant révélation ; renvoie l'élément révélé."""
    revue = _ma_revue(request, pk)
    if revue.aveugle_le:
        return Response({"detail": "Réponse à l'aveugle déjà enregistrée."}, status=status.HTTP_409_CONFLICT)
    s = AveugleSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    v = s.validated_data
    inst = revue.element.instantane
    option, texte = v.get("reponse_option"), v["reponse_texte"].strip()
    if not v["ne_sait_pas"]:
        if inst["type"] == Question.Type.QCM:
            if option is None or option >= len(inst.get("options") or []):
                return Response({"reponse_option": "Option inexistante."}, status=status.HTTP_400_BAD_REQUEST)
            texte = ""
        else:
            if not texte:
                return Response({"reponse_texte": "Réponse attendue (ou « je ne sais pas »)."},
                                status=status.HTTP_400_BAD_REQUEST)
            option = None
    else:
        option, texte = None, ""
    revue.reponse_option, revue.reponse_texte, revue.ne_sait_pas = option, texte, v["ne_sait_pas"]
    revue.concorde_auto = None if v["ne_sait_pas"] else A.concordance_auto(inst, option, texte)
    revue.aveugle_le = timezone.now()
    revue.save()
    return Response({"element": A.charge_element(revue)})


@api_view(["POST"])
@permission_classes([EstValidateur])
def verdict(request, pk: int):
    """Verdicts après révélation ; les corrections passent par le registre comme dans la file."""
    revue = _ma_revue(request, pk)
    if not revue.aveugle_le:
        return Response({"detail": "Répondre d'abord à l'aveugle."}, status=status.HTTP_409_CONFLICT)
    if revue.termine_le:
        return Response({"detail": "Verdict déjà enregistré."}, status=status.HTTP_409_CONFLICT)
    s = VerdictSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    v = s.validated_data
    concorde = revue.concorde_auto
    if not revue.ne_sait_pas and concorde is None:
        if v["concorde"] is None:
            return Response({"concorde": "Dire si ta réponse correspond à la réponse stockée."},
                            status=status.HTTP_400_BAD_REQUEST)
        concorde = v["concorde"]

    corrections = dict(v["corrections"])
    if v["chapitre_correct"] == "non":
        chapitre = Chapitre.objects.get(code=v["chapitre_corrige"])
        corrections["chapitre"] = chapitre.code
        corrections["matiere"] = chapitre.matiere_id
    q: Question = revue.element.question
    with transaction.atomic():
        if corrections:
            corriger_question(q, corrections, request.user,
                              f"Audit {revue.element.audit.nom}. {v['commentaire']}".strip())
        revue.concorde = None if revue.ne_sait_pas else concorde
        revue.enonce_fidele, revue.reponse_correcte = v["enonce_fidele"], v["reponse_correcte"]
        revue.chapitre_correct = v["chapitre_correct"]
        revue.chapitre_corrige = v["chapitre_corrige"] if v["chapitre_correct"] == "non" else ""
        revue.commentaire = v["commentaire"]
        revue.termine_le = timezone.now()
        revue.duree_secondes = v.get("duree_secondes")
        if revue.duree_secondes is None:
            revue.duree_secondes = int((revue.termine_le - revue.debut).total_seconds())
        revue.save()
    audit = revue.element.audit
    return Response({"ok": True, "progression": A.progression(audit, request.user)})


@api_view(["GET"])
@permission_classes([EstValidateur])
def resultats(request):
    """Taux d'erreur (IC de Wilson à 95 %), accord inter-juges, concordance des réponses à l'aveugle."""
    audit, erreur = _audit_ou_404()
    return erreur or Response(A.resultats(audit))
