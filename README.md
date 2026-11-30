# career-copilot-fr

[![CI](https://github.com/ilian21012005-bit/career-copilot-fr/actions/workflows/ci.yml/badge.svg)](https://github.com/ilian21012005-bit/career-copilot-fr/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Zero-PII](https://img.shields.io/badge/privacy-zero--PII-0f766e.svg)](SECURITY.md)
[![FastAPI + SQLite FTS5](https://img.shields.io/badge/stack-FastAPI%20%2B%20SQLite%20WAL%20FTS5-1d4ed8.svg)](ARCHITECTURE.md)

Copilote open source, local et **zero-PII** pour organiser la recherche de **stages**, **alternances** et **jobs étudiants** en France.

## Architecture du pipeline

```mermaid
flowchart LR
    P["Profile v2 (0600)"] --> D["Discovery / Feeds"]
    D --> G["Dual Geo + Filters"]
    G --> S["Scoring"]
    S --> DB["SQLite FTS5 (WAL)"]
    DB --> UI["Web UI + Kit + Recap"]
```

## Points clés

- **Package autonome `src/career_copilot`** : CLI (`career-copilot`), API FastAPI (`career-copilot-api`), SQLite WAL + FTS5, et moteur de scoring déterministe.
- **Double périmètre géographique & disponibilités job étudiant** : séparation stricte entre `zones` (Stage / Alternance) et `job_zones` (Job étudiant, avec repli sur `zones` si absent), plus filtrage `job_availability` (`exclude_sunday`, `part_time_only`, `max_weekly_hours`, `exclude_long_weekday_shifts`).
- **Base SQLite WAL + FTS5 versionnée** : connexion privée `0600`/`0700`, refus des liens symboliques, migrations idempotentes pilotées par `PRAGMA user_version` et recherche plein texte FTS5.
- **API HTTP FastAPI + Interface Web stricte CSP** : factory `create_app()`, authentification constante (`Bearer` / `Basic`), `/healthz`, endpoints `/api/v1/*`, génération de kits PDF/lettres (`WeasyPrint >= 70.0`) et récapitulatif HTML + texte.
- **Profil candidat v2 zero-PII** : validation stricte, rétrocompatibilité v1, écriture atomique `0600`, aucun fait inventé.

## Démarrage rapide

### 1. CLI locale (`uv`)

```bash
cd career-copilot-fr
uv sync

# Appliquer les migrations SQLite WAL + FTS5
uv run career-copilot --data-dir ./tmp-data migrate

# Créer un profil fictif d'exemple (Alex Martin, mode 0600)
uv run career-copilot --data-dir ./tmp-data init-example

# Vérifier l'état local (WAL + schéma + profil)
uv run career-copilot --data-dir ./tmp-data health
```

### 2. Serveur API & Interface Web FastAPI

```bash
CAREER_COPILOT_DATA_DIR=./tmp-data uv run career-copilot-api
# Interface Web & OpenAPI disponibles uniquement sur http://127.0.0.1:8765
```

### 3. Docker durci (standalone)

```bash
docker compose -f docker-compose.yml config
docker compose -f docker-compose.yml up -d
curl -fsS http://127.0.0.1:8765/healthz
```

Conteneur non-root (`10001:10001`), système de fichiers `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true` et publication strictement limitée à `127.0.0.1:8765`.

## Architecture confidentialité & sécurité

- **Zéro PII dans Git** : aucune donnée personnelle (`candidate-profile.json`, `.env`, `*.db*`, CV/lettres PDF/DOCX) n'est versionnée ; `scripts/verify_oss_export.py` bloque toute fuite avant export ou release.
- **Permissions privées & anti-traversal (`career_copilot.fs_privacy`)** : répertoires `0700`, fichiers privés écrits atomiquement en `0600`, rejet explicite des liens symboliques.
- **Exposition loopback & authentification constante** : écoute par défaut sur `127.0.0.1:8765`, jeton d'au moins 32 caractères vérifié en temps constant (`hmac.compare_digest`).
- **CSP stricte & zéro `innerHTML`** : frontend natif sans CDN externe ni JavaScript/CSS inline.
- **Garde-fous d'automatisation** : `DISABLE_AI=1` / `AI_ENABLED=0` et `AUTOPILOT_SEND=0` par défaut (aucun envoi autonome non sollicité).

## Qualité & vérification

```bash
uv run ruff format --check src tests scripts
uv run ruff check src tests scripts bot
uv run ty check src
DISABLE_AI=1 STANDALONE_CAREER_MODE=1 uv run pytest -q
python3 scripts/verify_oss_export.py --source .
```

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — découpage des packages, schéma SQLite WAL/FTS5 et contrat API.
- [RUNBOOK.md](RUNBOOK.md) — exploitation locale, migrations, Docker et sauvegardes.
- [SECURITY.md](SECURITY.md) — politique de divulgation et garanties de sécurité zero-PII.
- [CONTRIBUTING.md](CONTRIBUTING.md) — guide de contribution et vérifications obligatoires.
- [CHANGELOG.md](CHANGELOG.md) — historique des versions (`v3.0.0`, `v3.1.0`).
- [AGENTS.md](AGENTS.md) — règles d'ingénierie et garde-fous pour les agents.
