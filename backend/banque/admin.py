from django.contrib import admin

from .models import Chapitre, Matiere, Question, Signalement


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ["cle", "concours", "annee", "matiere", "chapitre", "type", "statut", "provenance_reponse", "forme"]
    list_filter = ["concours", "matiere", "statut", "type", "provenance_reponse", "forme", "annee"]
    search_fields = ["cle", "enonce", "contexte"]


admin.site.register([Matiere, Chapitre, Signalement])
