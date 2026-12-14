#!/bin/sh
# Initialisation de l'API au démarrage du conteneur, puis lancement du serveur.
# Toutes les étapes sont idempotentes : le conteneur peut redémarrer sans risque.
set -e

echo "[entrypoint] migrations"
python manage.py migrate --noinput

echo "[entrypoint] fichiers statiques (admin Django)"
python manage.py collectstatic --noinput --verbosity 0

echo "[entrypoint] import du référentiel et de la banque de questions"
python manage.py importer_questions

echo "[entrypoint] formes diagnostiques A et B"
python manage.py creer_formes

if [ -n "${DEMO_MOT_DE_PASSE:-}" ]; then
    echo "[entrypoint] comptes de démonstration"
    python manage.py creer_demo
else
    echo "[entrypoint] DEMO_MOT_DE_PASSE non défini : pas de comptes de démonstration"
fi

# Le service IA est optionnel pour l'API (repli dégradé) : un échec de
# synchronisation est signalé mais n'empêche pas le démarrage.
echo "[entrypoint] synchronisation du microservice IA"
python manage.py synchroniser_ia || echo "[entrypoint] AVERTISSEMENT : service IA non synchronisé (mode dégradé)"

exec "$@"
