from django.contrib import admin

from .models import AideQuestion, AppelTuteur


@admin.register(AppelTuteur)
class AppelTuteurAdmin(admin.ModelAdmin):
    list_display = ["cree_le", "utilisateur", "type", "niveau", "statut", "tokens_entree", "tokens_sortie",
                    "tokens_cache_lecture", "cout_usd"]
    list_filter = ["jour", "type", "statut"]


admin.site.register(AideQuestion)
