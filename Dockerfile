# Career Copilot FR — Image standalone construite depuis pyproject.toml.
#
# Utilisation depuis la racine du dépôt :
#   docker build -t career-copilot-fr .
#   docker compose up -d

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STANDALONE_CAREER_MODE=1 \
    DISABLE_AI=1 \
    AUTOPILOT_SEND=0 \
    CAREER_COPILOT_DATA_DIR=/app/data \
    CAREER_COPILOT_HOST=0.0.0.0 \
    CAREER_COPILOT_PORT=8765

# Dépendances système pour WeasyPrint (Pango + HarfBuzz subset + GLib + Fontconfig + polices).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libharfbuzz-subset0 \
        libglib2.0-0 \
        libfontconfig1 \
        fonts-dejavu-core \
        fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

# Utilisateur non-root sans shell de connexion.
RUN groupadd --gid 10001 copilot \
    && useradd --uid 10001 --gid 10001 --no-create-home \
        --home-dir /app --shell /usr/sbin/nologin copilot

WORKDIR /app

# Installation standalone du package Python depuis pyproject.toml (sans dossier bot/).
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m pip install --no-cache-dir .

# Répertoire de données privé (0700), monté en volume nommé au runtime.
RUN mkdir -p /app/data \
    && chown -R 10001:10001 /app/data \
    && chmod 0700 /app/data

USER 10001:10001

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, sys, urllib.request; port = os.getenv('CAREER_COPILOT_PORT', '8765'); resp = urllib.request.urlopen(f'http://127.0.0.1:{port}/healthz', timeout=4); sys.exit(0 if resp.status == 200 else 1)"

CMD ["career-copilot-api"]
