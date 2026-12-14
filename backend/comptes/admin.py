from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Utilisateur


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    list_display = ["username", "email", "role", "is_staff", "date_joined"]
    fieldsets = UserAdmin.fieldsets + (("Plateforme", {"fields": ("role", "concours_vises", "filiere", "niveau_declare")}),)
