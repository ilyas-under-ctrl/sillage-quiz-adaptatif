"""Paramètres de l'API de la plateforme (Django REST).

Toute la configuration variable passe par des variables d'environnement, avec
des valeurs par défaut pour le développement local (SQLite, microservice IA sur
le port 8200, interface sur le port 5180). Voir .env.example à la racine.
"""

from datetime import timedelta
import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BASE_DIR.parent


def charger_cles_tuteur(chemin: Path = REPO_DIR / ".env") -> None:
    """Développement hors Docker : reprend la clé du tuteur IA du .env de la racine (non versionné).

    Seules ANTHROPIC_API_KEY et TUTEUR_* sont lues, sans écraser l'environnement ; jamais sous
    pytest (les tests n'appellent aucune API réelle). Docker passe ces variables lui-même.
    """
    import sys

    if "pytest" in sys.modules or not chemin.is_file():
        return
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        nom, _, valeur = ligne.strip().partition("=")
        if nom == "ANTHROPIC_API_KEY" or nom.startswith("TUTEUR_"):
            os.environ.setdefault(nom, valeur.strip().strip('"').strip("'"))


charger_cles_tuteur()


def env_bool(nom: str, defaut: bool) -> bool:
    return os.environ.get(nom, str(defaut)).lower() in {"1", "true", "yes", "oui"}


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-uniquement-a-changer-en-production")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,backend").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "comptes",
    "banque",
    "quiz",
    "validation",
    "progression",
    "tuteur",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}", conn_max_age=60
    )
}

AUTH_USER_MODEL = "comptes.Utilisateur"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Casablanca"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Images des annales : figures recadrées (affichées aux candidats) et pages
# complètes (affichées au validateur, pour comparer avec la transcription).
DATA_DIR = Path(os.environ.get("DATA_DIR", REPO_DIR / "data"))
FIGURES_DIR = DATA_DIR / "figures"
PAGES_DIR = DATA_DIR / "pages"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_THROTTLE_RATES": {"connexion": "20/min"},
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=2),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "API — Plateforme de préparation aux concours ENSA / ENSAM",
    "DESCRIPTION": "Comptes, banque de questions, quiz adaptatifs, tableau de bord et validation humaine.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}

CORS_ALLOWED_ORIGINS = os.environ.get(
    "CORS_ALLOWED_ORIGINS", "http://localhost:5180,http://127.0.0.1:5180"
).split(",")

# Microservice IA (FastAPI) : sélection adaptative, estimation, similarité.
IA_URL = os.environ.get("IA_URL", "http://127.0.0.1:8200")
IA_TIMEOUT = float(os.environ.get("IA_TIMEOUT", "5"))
# Apprentissage en ligne des difficultés (docs/demarrage_froid.md, « Dans le produit ») :
# non (comportement d'avant), en_ligne (b apprises), melange (b apprises + politique mélange, défaut).
DIFFICULTE_EN_LIGNE = os.environ.get("QUIZ_DIFFICULTE_EN_LIGNE", "melange").strip().lower()
if DIFFICULTE_EN_LIGNE not in {"non", "en_ligne", "melange"}:
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured("QUIZ_DIFFICULTE_EN_LIGNE doit valoir non, en_ligne ou melange")
