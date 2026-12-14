from django.urls import path

from . import views

urlpatterns = [
    path("etat/", views.etat),
    path("indice/", views.indice),
    path("expliquer/", views.expliquer),
]
