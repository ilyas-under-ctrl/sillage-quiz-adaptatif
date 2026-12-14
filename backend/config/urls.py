from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework_simplejwt.views import TokenRefreshView

from banque import views as banque
from comptes import views as comptes
from progression import views as progression
from quiz import views as quiz
from validation import views as validation


def sante(_request):
    return JsonResponse({"statut": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/sante/", sante),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
    # Comptes
    path("api/auth/connexion/", comptes.Connexion.as_view()),
    path("api/auth/rafraichir/", TokenRefreshView.as_view()),
    path("api/auth/inscription/", comptes.inscription),
    path("api/moi/", comptes.moi),
    path("api/moi/mot-de-passe/", comptes.mot_de_passe),
    # Banque
    path("api/chapitres/", banque.chapitres),
    path("api/chapitres/<str:code>/fiche/", banque.fiche),
    path("api/questions/", banque.questions),
    path("api/questions/<str:cle>/", banque.question),
    path("api/questions/<str:cle>/essayer/", banque.essayer),
    path("api/questions/<str:cle>/similaires/", banque.similaires),
    path("api/questions/<str:cle>/signaler/", banque.signaler),
    path("media/figures/<path:chemin>", banque.figure),
    path("media/pages/<path:chemin>", banque.page),
    # Quiz et tableau de bord
    path("api/sessions/", quiz.sessions),
    path("api/sessions/<int:pk>/", quiz.session_detail),
    path("api/sessions/<int:pk>/repondre/", quiz.repondre),
    path("api/sessions/<int:pk>/retour/", quiz.retour),
    path("api/sessions/<int:pk>/auto-evaluer/", quiz.auto_evaluer),
    path("api/sessions/<int:pk>/abandonner/", quiz.abandonner),
    path("api/tableau-de-bord/", quiz.tableau_de_bord),
    # Application élève : progression, parcours, concours blancs, classement
    path("api/apprenant/", progression.apprenant),
    path("api/apprenant/erreurs/", progression.erreurs),
    path("api/parcours/<str:matiere>/", progression.parcours),
    path("api/parcours/<str:matiere>/<str:chapitre>/", progression.unite),
    path("api/activite/", progression.activite),
    path("api/badges/", progression.badges),
    path("api/revisions/", progression.revisions),
    path("api/annales/", progression.annales),
    path("api/classement/", progression.classement),
    path("api/favoris/", progression.favoris),
    path("api/favoris/<str:cle>/", progression.favori),
    path("api/tuteur/", include("tuteur.urls")),
    # Validation humaine
    path("api/validation/file/", validation.file),
    path("api/validation/questions/<str:cle>/", validation.question),
    path("api/validation/questions/<str:cle>/decision/", validation.decision),
    path("api/validation/registre/", validation.registre),
    path("api/validation/signalements/", validation.signalements),
    path("api/validation/decisions-ia/", validation.decisions_ia),
    path("api/validation/statistiques/", validation.statistiques),
    path("api/validation/synchroniser-ia/", validation.synchroniser_ia),
    path("api/validation/audit/", include("validation.urls_audit")),
]
