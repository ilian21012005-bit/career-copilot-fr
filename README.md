# career-copilot-fr

[![CI](https://github.com/ilian21012005-bit/career-copilot-fr/actions/workflows/ci.yml/badge.svg)](https://github.com/ilian21012005-bit/career-copilot-fr/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB.svg)](https://www.python.org/downloads/)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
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
- **API HTTP FastAPI, Coffre CV PDF & Lettres Typst** : factory `create_app()`, authentification locale par code `#code` / clé locale, coffre de CV PDF locaux (`Stage`, `Alternance`, `Job étudiant`) avec extraction automatique, copie 1-clic de l'offre + prompt vers ton IA habituelle, et lettres de motivation PDF 1 page compilées via `typst` et vérifiées par `pypdf` (`DISABLE_AI=1` par défaut).
- **Serveur MCP local & Extension Co-pilot navigateur** : serveur stdio `career-copilot-mcp` (lecture/préparation locale sans exposition réseau) et extension navigateur MV3 (`extension/`) de pré-remplissage HITL (6 ATS auto + à la demande sur tous sites + Copie express 1 clic), sans jamais envoyer automatiquement.
- **Profil candidat v2 zero-PII & Mode démo instantané** : validation stricte, rétrocompatibilité v1, écriture atomique `0600`, aucun fait inventé, et bac à sable fictif prêt en 1 commande (`career-copilot demo`).
- **Interface Éditoriale React 19 + Tailwind v4 CSP stricte** : design « Instrument Éditorial Français » (polices auto-hébergées `Newsreader` & `IBM Plex`, mode clair papier + thème sombre encre, 0 CDN, 0 style inline) servi directement depuis `/static/assets/`.

## Démarrage rapide

### 1. Essayer ou lancer en local (`uv` recommandé, Python 3.12+)

```bash
git clone https://github.com/ilian21012005-bit/career-copilot-fr.git
cd career-copilot-fr
uv sync

# Option A — Essayer immédiatement (bac à sable fictif : 8 offres, 1 CV démo, 2 lettres PDF)
uv run career-copilot demo

# Option B — Lancer ton espace personnel en 1 commande (veille locale + bascule auto de port + navigateur)
uv run career-copilot start
```

> **Alternative PyPI** : `pip install career-copilot-fr` puis `career-copilot demo` ou `career-copilot start`.  
> **Aperçu miniature PNG des CV/lettres (optionnel)** : installer `poppler-utils` (`pdftoppm`), sinon le téléchargement et la lecture PDF fonctionnent normalement.

### 2. Docker durci (standalone)

```bash
docker compose -f docker-compose.yml config
docker compose -f docker-compose.yml up -d
curl -fsS http://127.0.0.1:8765/healthz

# Récupérer la clé d'accès locale générée au 1er démarrage pour ouvrir http://127.0.0.1:8765
docker compose -f docker-compose.yml exec career-copilot cat /data/career-copilot-token
```

Conteneur non-root (`10001:10001`), système de fichiers `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true` et publication strictement limitée à `127.0.0.1:8765`. Tu peux aussi fixer ta propre clé (`>= 32` caractères) via `CAREER_COPILOT_TOKEN` dans `docker-compose.yml`.

### 3. Commandes CLI avancées (optionnel)

```bash
# Initialiser manuellement un dossier de données + profil fictif (mode 0600) et contrôler sa santé
uv run career-copilot --data-dir ./tmp-data migrate
uv run career-copilot --data-dir ./tmp-data init-example
uv run career-copilot --data-dir ./tmp-data health

# Démarrer explicitement le serveur HTTP sur 127.0.0.1:8765 sans bascule auto de port
uv run career-copilot serve --open
```

## Architecture confidentialité & sécurité

- **Zéro PII dans Git** : aucune donnée personnelle (`candidate-profile.json`, `.env`, `*.db*`, CV/lettres PDF/DOCX) n'est versionnée ; `scripts/verify_oss_export.py` bloque toute fuite avant export ou release.
- **Permissions privées & anti-traversal (`career_copilot.fs_privacy`)** : répertoires `0700`, fichiers privés écrits atomiquement en `0600`, rejet explicite des liens symboliques.
- **Exposition loopback & authentification constante** : écoute par défaut sur `127.0.0.1:8765`, jeton d'au moins 32 caractères vérifié en temps constant (`hmac.compare_digest`).
- **CSP stricte & zéro `innerHTML`** : frontend natif sans CDN externe ni JavaScript/CSS inline.
- **Garde-fous d'automatisation** : `DISABLE_AI=1` / `AI_ENABLED=0` et `AUTOPILOT_SEND=0` par défaut (aucun envoi autonome non sollicité).

## Qualité & vérification

```bash
uv run ruff format --check src tests scripts
uv run ruff check src tests scripts
uv run ty check src
DISABLE_AI=1 STANDALONE_CAREER_MODE=1 uv run pytest -q
node --test tests/test_extension_dom.mjs
DISABLE_AI=1 STANDALONE_CAREER_MODE=1 uv run python scripts/verify_oss_export.py --source .
```

## Modes d'utilisation & Journée type

`career-copilot-fr` gère **Stage**, **Alternance** et **Job étudiant** ensemble ou **de façon totalement indépendante** :

- **Stage seul** : coche uniquement `Stage` dans **Mon profil**, renseigne tes dates/semaines de convention et tes villes cibles. Les offres d'alternance et de job étudiant sont automatiquement écartées.
- **Alternance seule** : coche uniquement `Alternance`. Choisir le Service Public, les portails carrières directs, La Bonne Alternance (si clé configurée en usage non lucratif) et France Travail (optionnel) collectent uniquement des alternances.
- **Job étudiant seul** : coche uniquement `Job étudiant`, définis ton rayon de proximité (`job_zones`, ex. 10–15 km du campus) et tes disponibilités horaires (temps partiel, sans dimanche, plafond hebdomadaire).
- **Combiné (ex. Stage + Job étudiant ou les 3 filières)** : chaque filière garde ses propres règles de scoring, son double périmètre géographique (`zones` pour Stage/Alternance, `job_zones` pour Job étudiant) et ses filtres dédiés dans **Offres**.

### Journée type (15 min / jour)

1. **Collecte automatique ou manuelle** : clique sur *Trouver des offres* dans le **Tableau de bord** (ou active la veille locale / `career-copilot daemon`), importe une annonce trouvée ailleurs via *Importer*, ou prospecte des entreprises actives dans **Prospection PME**.
2. **Tri par filière** : filtre par `Stage`, `Alternance` ou `Job étudiant` dans **Offres** et ouvre les meilleures annonces dans le panneau latéral.
3. **Préparation du dossier** : ton CV PDF est associé automatiquement selon la filière ; tu peux copier l'offre + prompt en 1 clic vers ton IA habituelle ou générer/éditer une lettre PDF 1 page locale puis télécharger `CV PDF` + `Lettre PDF`.
4. **Envoi & suivi J+7** : postule sur le portail recruteur (manuellement ou avec l'extension Co-pilot), clique sur *Déclarer envoyée*, puis suis tes réponses, entretiens (avec brief dédié) et relances dans **Suivi & Relances**.

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — découpage des packages, schéma SQLite WAL/FTS5 et contrat API.
- [RUNBOOK.md](RUNBOOK.md) — exploitation locale, migrations, Docker et sauvegardes.
- [SECURITY.md](SECURITY.md) — politique de divulgation et garanties de sécurité zero-PII.
- [CONTRIBUTING.md](CONTRIBUTING.md) — guide de contribution, CLA et vérifications obligatoires.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — code de conduite de la communauté.
- [NOTICE](NOTICE) & [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) — licence AGPL-3.0, double licence et attributions tierces (OFL / Etalab 2.0).
- [extension/README.md](extension/README.md) — installation locale de l'extension navigateur Co-pilot ATS (Chrome / Firefox).
- [CHANGELOG.md](CHANGELOG.md) — historique des versions (`v3.0.0` à `v5.5.0`).
- [AGENTS.md](AGENTS.md) — règles d'ingénierie et garde-fous pour les agents.
