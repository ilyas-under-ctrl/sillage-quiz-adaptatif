"""Comptes : inscription, profil, connexion JWT (F-01 à F-04)."""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import permissions, serializers, status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import Utilisateur


class UtilisateurSerializer(serializers.ModelSerializer):
    peut_valider = serializers.BooleanField(read_only=True)

    class Meta:
        model = Utilisateur
        fields = ["id", "username", "email", "first_name", "last_name", "role", "concours_vises", "filiere",
                  "niveau_declare", "objectif_score", "peut_valider", "date_joined"]
        read_only_fields = ["id", "username", "role", "peut_valider", "date_joined"]


class InscriptionSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = Utilisateur
        fields = ["username", "email", "password", "first_name", "last_name", "concours_vises", "filiere", "niveau_declare"]

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate_concours_vises(self, value):
        if not set(value) <= {"ENSA", "ENSAM"}:
            raise serializers.ValidationError("Concours possibles : ENSA, ENSAM.")
        return value

    def create(self, data):
        return Utilisateur.objects.create_user(role=Utilisateur.Role.CANDIDAT, **data)


class Connexion(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "connexion"


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
@throttle_classes([ScopedRateThrottle])
def inscription(request):
    s = InscriptionSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    u = s.save()
    jeton = RefreshToken.for_user(u)
    return Response({"utilisateur": UtilisateurSerializer(u).data, "access": str(jeton.access_token),
                     "refresh": str(jeton)}, status=status.HTTP_201_CREATED)


inscription.cls.throttle_scope = "connexion"


class MotDePasseSerializer(serializers.Serializer):
    ancien = serializers.CharField(write_only=True)
    nouveau = serializers.CharField(write_only=True, min_length=8)

    def validate_ancien(self, value):
        if not self.context["utilisateur"].check_password(value):
            raise serializers.ValidationError("Mot de passe actuel incorrect.")
        return value

    def validate(self, attrs):
        if attrs["ancien"] == attrs["nouveau"]:
            raise serializers.ValidationError({"nouveau": "Choisis un mot de passe différent de l'actuel."})
        try:
            validate_password(attrs["nouveau"], self.context["utilisateur"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"nouveau": list(exc.messages)})
        return attrs


@api_view(["POST"])
@throttle_classes([ScopedRateThrottle])
def mot_de_passe(request):
    """Changer son mot de passe : l'actuel est exigé (une session laissée ouverte ne suffit pas)."""
    s = MotDePasseSerializer(data=request.data, context={"utilisateur": request.user})
    s.is_valid(raise_exception=True)
    request.user.set_password(s.validated_data["nouveau"])
    request.user.save(update_fields=["password"])
    return Response(status=status.HTTP_204_NO_CONTENT)


mot_de_passe.cls.throttle_scope = "connexion"


@api_view(["GET", "PATCH", "DELETE"])
def moi(request):
    if request.method == "DELETE":  # droit de suppression du compte (NF-05)
        request.user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    if request.method == "PATCH":
        s = UtilisateurSerializer(request.user, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)
    return Response(UtilisateurSerializer(request.user).data)
