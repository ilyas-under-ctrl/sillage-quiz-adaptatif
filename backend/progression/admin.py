from django.contrib import admin

from .models import ActiviteJour, CarteRevision, Favori, ObtentionBadge, ProfilApprenant


@admin.register(ProfilApprenant)
class ProfilApprenantAdmin(admin.ModelAdmin):
    list_display = ["utilisateur", "xp_total", "objectif_xp_jour", "concours_cible", "gels", "serie_record"]


@admin.register(ActiviteJour)
class ActiviteJourAdmin(admin.ModelAdmin):
    list_display = ["utilisateur", "date", "xp", "questions", "justes", "objectif_atteint", "gel"]
    list_filter = ["date"]


@admin.register(CarteRevision)
class CarteRevisionAdmin(admin.ModelAdmin):
    list_display = ["utilisateur", "question", "boite", "prochaine", "vues"]


admin.site.register([ObtentionBadge, Favori])
