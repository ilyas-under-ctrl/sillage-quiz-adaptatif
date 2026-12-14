# Microservice IA : FastAPI + moteur IRT (NumPy uniquement, pas de PyTorch).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    IA_DB_PATH=/var/lib/ia/ia.sqlite3 \
    IA_EMBEDDINGS=/srv/data/embeddings/questions.npz \
    IA_CLASSIFIEUR=/srv/data/modeles/chapitres/lr_e5.npz

# Même profondeur que dans le dépôt (services/ia/app/…) : app/similarite.py
# calcule le chemin par défaut des plongements à partir de son emplacement.
WORKDIR /srv/services/ia

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY irt_engine ./irt_engine
COPY app ./app

# Base dédiée du service (SQLite) : répertoire monté en volume nommé.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /var/lib/ia \
    && chown app:app /var/lib/ia
USER app

EXPOSE 8000

# Un seul processus : la banque synchronisée est gardée en mémoire.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
