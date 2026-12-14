from django.urls import path

from . import views_audit as v

urlpatterns = [
    path("", v.campagne),
    path("suivant/", v.suivant),
    path("elements/<int:pk>/aveugle/", v.aveugle),
    path("elements/<int:pk>/verdict/", v.verdict),
    path("resultats/", v.resultats),
]
