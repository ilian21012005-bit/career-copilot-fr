# Architecture — career-copilot-fr

## Vue d'ensemble

`career-copilot-fr` est un package Python autonome (`src/career_copilot/`) sous licence **AGPL-3.0-or-later** (double licence commerciale disponible), sans aucune dépendance legacy ni PII dans le dépôt.

```text
career-copilot-fr/
├── pyproject.toml                  # Package uv/PEP 621, ruff, ty, pytest
├── src/career_copilot/
│   ├── __init__.py
│   ├── paths.py                    # Dossier XDG (~/.local/share/career-copilot-fr) & career-copilot.db
│   ├── cli.py                      # Entrée CLI `career-copilot` (start, demo, discover, rescore, migrate, migrate-data, serve, daemon)
│   ├── demo.py                     # Bac à sable zero-PII (`Alex Martin`, 8 offres, CV démo et 2 lettres PDF)
│   ├── cv_vault.py                 # Coffre local 0600 des CV PDF (`stage`, `alternance`, `job`) + extraction texte & aperçu PNG
│   ├── runtime_settings.py         # Réglages runtime Web (`runtime-settings.json` + `.env` 0600)
│   ├── daemon.py                   # Daemon planifié autonome (zéro dépendance legacy)
│   ├── ai/                         # Adaptateur IA opt-in (`ollama` loopback, `openai_compat`, `anthropic`, DISABLE_AI=1 par défaut)
│   ├── fs_privacy.py               # Écriture atomique 0600, dossiers 0700, anti-symlink
│   ├── db/
│   │   ├── migrations.py           # Connexion SQLite WAL + runner PRAGMA user_version
│   │   └── data_migration.py       # Checkpoint WAL + migration sécurisée vers XDG
│   ├── net/
│   │   └── public_network.py       # Client HTTP anti-SSRF (résolution unique, redirections validées)
│   ├── geo/
│   │   ├── data/communes_fr.json.gz # 34 969 communes françaises officielles hors-ligne (Etalab)
│   │   ├── cities.py               # Autocomplétion & résolution hors-ligne
│   │   └── distance.py             # Haversine pure & résolution offre/zone
│   ├── profile/                    # Profil candidat v2 zero-PII, presets & stockage 0600
│   ├── scoring/                    # Moteur déterministe 5 blocs, filtres jobs étudiants & texte
│   ├── sources/
│   │   ├── common.py               # Normalisation & ingestion directe dans SQLite
│   │   ├── plugins.py              # Découverte officielle `entry_points` (`career_copilot.sources` / `hooks`)
│   │   ├── catalog.py              # Registre légal + scan multi-sources
│   │   ├── importer.py             # Import 1-clic URL / texte (HITL)
│   │   ├── cv_parser.py            # Extraction locale PDF (`pypdf`) -> brouillon profil v2
│   │   ├── rgpd.py                 # Portabilité Art. 20 & effacement Art. 17
│   │   └── providers/              # `csp`, `sirene` (anti-EI), `ats_public`, `francetravail`, `lba_nonprofit`
│   ├── store/                      # SQLite WAL + FTS5 (`offers`, `offers_dedup`, `applications`, `submissions`, `kits`, `plan`)
│   ├── letters/ & interview/       # Lettres PDF 1 page Typst + check `pypdf` + brief d'entretien factuel
│   ├── mcp_stdio.py                # Serveur MCP stdio local (`career-copilot-mcp`, lecture & préparation kit)
│   ├── api/                        # Factory FastAPI `create_app()`, middleware Host, bootstrap `#code`, routes v1
│   └── web/                        # Bundle Vite compilé (`templates/index.html` + `static/assets/*`)
├── frontend/                       # Sources UI React 19 + TypeScript + Tailwind v4 + `@fontsource` local
├── extension/                      # Extension navigateur MV3 Co-pilot ATS (pré-remplissage HITL loopback)
└── tests/                          # Suite de tests unitaires & d'intégration HTTP
```

## Principes structurants

1. **Autonomie & frontière de plugins propre** : `career-copilot-fr` embarque ses propres connecteurs légaux et expose `importlib.metadata.entry_points(group="career_copilot.sources")` et `career_copilot.hooks` pour toute extension externe locale.
2. **SQLite WAL + `PRAGMA user_version` + XDG** :
   - Données privées stockées hors dépôt par défaut dans `$XDG_DATA_HOME/career-copilot-fr` (`~/.local/share/career-copilot-fr/career-copilot.db`, avec repli transparent sur `hellowork.db` si présent).
   - `career-copilot migrate-data --from-dir ...` effectue `PRAGMA wal_checkpoint(TRUNCATE)` avant copie en `0600`/`0700`.
3. **Sécurité HTTP & amorçage local** :
   - Validation stricte de l'en-tête `Host` (anti-DNS rebinding).
   - `career-copilot start` (ou `serve --open`) génère un code éphémère (60 s, usage unique) transmis via fragment `#code=...` (jamais dans les logs ni l'URL serveur) et échangé contre le jeton local via `POST /api/v1/auth/exchange`.
4. **Contrat API v1 (`/api/v1/*`)** :
   - `GET /healthz`, `GET /api/v1/status`, `GET /api/v1/quality/summary`.
   - `GET /api/v1/cvs`, `PUT/DELETE /api/v1/cvs/{category}`, `GET /api/v1/cvs/{category}.pdf`, `GET /api/v1/offers/{offer_id}/copy-prompt`.
   - `GET /api/v1/offers`, `POST /api/v1/offers/import`, `GET /api/v1/offers/{offer_id}`, `PATCH /api/v1/offers/{offer_id}/status`, `PUT /api/v1/offers/{offer_id}/letter`, `POST /api/v1/offers/{offer_id}/kit`.
   - `GET /api/v1/geo/cities`, `POST /api/v1/spontaneous/search`, `GET /api/v1/sources`, `GET /api/v1/ai/status`.
   - `GET/PUT /api/v1/setup`, `GET/PUT /api/v1/settings`, `GET /api/v1/applications`, `POST /api/v1/applications/manual`, `DELETE /api/v1/applications/manual/{offer_id}`, `POST /api/v1/followups/{offer_id}/ack`, `POST /api/v1/runs/daily` (sous-processus borné), `GET /api/v1/interview-prep/{offer_id}`, `GET /api/v1/rgpd/export`, `POST /api/v1/rgpd/purge`.
