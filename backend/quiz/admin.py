from django.contrib import admin

from .models import ProfilNiveau, Reponse, Session

admin.site.register([Session, Reponse, ProfilNiveau])
