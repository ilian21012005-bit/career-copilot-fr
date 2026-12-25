# Changelog

All notable changes to `career-copilot-fr` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Conformité SIL OFL 1.1 complète** : ajout du texte officiel intégral `src/career_copilot/letters/fonts/OFL-1.1.txt`, mise à jour de `LICENSES.txt` avec les notices copyright Adobe (`Source Sans 3` v3.052, `Source Serif 4` v4.004, Reserved Font Name `Source`), inclusion de `OFL-1.1.txt` dans `package-data` (`pyproject.toml`) et copie de `NOTICE` et `THIRD_PARTY_LICENSES.md` dans `Dockerfile`.

### Changed & Fixed

- **Durcissement transport `public_network`** : mise en cache de `_build_ssl_context()` via `@functools.lru_cache(maxsize=1)` et suppression des en-têtes `Content-Type` / `Content-Length` lors d'un downgrade `POST` → `GET` sur redirection `301`/`302`/`303` same-origin, avec tests unitaires dédiés.
- **Préparation `6.1.0`** : alignement parité de version (`pyproject.toml`, `__init__.py`, `frontend/package*.json`, `frontend/src`, `extension/manifest*.json`, `extension/background.js`, `SECURITY.md`, bundle `src/career_copilot/web/`), sans création de tag.

## [6.0.0]

### Added

- **Onboarding guidé 3 étapes & raccourci `Ctrl+K`** : assistant de premier lancement (`OnboardingWizard`) avec pré-remplissage auto du profil dès l'upload du CV PDF (`extracted_draft`), palette de commandes rapides `Ctrl+K`/`Cmd+K` (`CommandPalette`), confirmation modale accessible (`ConfirmModal`) et pieux focus lightbox (`useFocusTrap`).
- **Démo statique GitHub Pages (`VITE_DEMO_STATIC=1`)** : sandbox interactif 100 % navigateur (persona fictif `Alex Martin`, 4 offres dont ESN, 3 PME SIRENE Décret 2026-168, relance J+8) déployé via `.github/workflows/pages.yml` avec actions épinglées par SHA et permissions minimales.
- **Filtre ESN, score XAI & PWA complet** : interrupteur *Masquer ESN / cabinets* (`isLikelyEsnOffer`), bandeau synthétique XAI dans `OfferDetailsBody`, guide intégré France Travail, icônes PNG PWA (`icon-192.png`, `icon-512.png`, `apple-touch-icon.png`), captures produit `docs/screenshots/`, `CLA.md` et refonte `README.md`.

### Changed & Fixed

- **Simplification produit & nettoyage** : suppression de 3 dépendances mortes (`beautifulsoup4`, `et-xmlfile`, `openpyxl`), mise à jour des presets LLM vers les modèles de production actuels, suppression des routes/flags obsolètes (`--send`, `--standalone`, `/runs/sync`, `/profile/import-cv`, `/bridge-prompt`, `/bookmarklet`), séparation des compteurs dossiers actifs vs candidatures envoyées, et accès clavier/touch WCAG 2.2 (`min-h-11`, `role="tablist"`, navigation clavier `ZonePickerField`).

## [5.5.0]

### Added

- **Coffre CV PDF & Pont LDM simplifié** : dépôt local `0600` des CV PDF (`Stage`, `Alternance`, `Job étudiant`) avec pré-remplissage auto du profil et aperçu PNG A4 (`poppler-utils`), copie 1-clic offre + prompt vers ChatGPT/Claude/Gemini/Le Chat, nettoyage/vérification anti-bavardage, compteur de mots / badge `1 page A4`, nommage `Lettre-{Candidat}-{Entreprise}.pdf` et copie message court Email.
- **Extension navigateur Co-pilot v2** : pré-remplissage à la demande (`scripting` + `activeTab`) sur tous les sites carrières, guidage visuel vert/orange + bouton *Aller au 1er*, détection d'iframe carrière externe, Copie express 1 clic, pièce jointe LDM PDF opt-in (uniquement si personnalisée) et ciblage strict par `frameId` (anti-fuite cross-frame).
- **Suivi & déduplication renforcés** : statut `rejected` (*Refusée*), acquittement des relances `POST /api/v1/followups/{offer_id}/ack`, déduplication FTS5 + canonicalisation d'URL avec préservation des lettres, recherche SIRENE basée sur `matching_etablissements` (fin des faux positifs siège parisien), découverte parallèle avec cache HTTP, et déclaration externe directe depuis *Suivi & Relances*.

### Fixed

- **Pipeline PDF & KPIs** : sauvegarde de lettre sans brouillon préalable crée désormais immédiatement le kit (`has_kit=true`), calcul `reply_total` aligné sur les candidatures suivies (fin des taux > 100 %), suppression de `ENV DISABLE_AI=1` dans `Dockerfile` pour permettre l'activation IA depuis l'UI, et pitch entretien adapté aux alternances.
- **UX & sécurité** : cold-start neutre sans 59 compétences IT forcées, vocabulaire de statuts unifié (`Retenue`, `Écartée`, `Dossier prêt`), badge aides alternance masqué sur Stage/Job, durcissement ReDoS dans `ai/bridge.py` et validation hostname iframe, point d'entrée `python -m career_copilot.mcp_stdio`.

## [5.4.0]

### Added

- **APIs France Travail à 100 % & fraîcheur réelle** :
  - Exploitation complète d'**Offres d'emploi v2** (`range=0-149`, `codeROME`, `natureContrat=E2,FS`, `tempsPlein=false`, `experience=0,1`, `publieeDepuis=31`, salaire, compétences/formations, retry HTTP 429).
  - Connecteur **La Bonne Boîte v2** (`labonneboite.py`) fusionné à SIRENE/LBA dans la prospection PME avec score de potentiel d'embauche, et connecteur **ROMEO v2** zero-PII (`romeo.py`, endpoint `POST /api/v1/romeo/predict`).
  - Calcul dynamique de fraîcheur (`compute_posted_days`) sur tous les flux ATS/RSS/FT/LBA et récupération complète de la description + requêtes EN (`intern`/`apprentice`) sur **SmartRecruiters**.
- **Brief entretien complet, dossier JSON & pilotage live** :
  - Câblage du moteur `career_copilot.interview` dans `GET /api/v1/interview-prep/{offer_id}` (pitch 2 minutes factuel, questions techniques ciblées, questions RH, questions au recruteur).
  - Polling live `/api/v1/runs/{run_id}`, alertes `quality.issues[]`, KPIs d'entonnoir `/api/v1/analytics` et export `GET /api/v1/offers/{offer_id}/dossier`.

### Changed & Fixed

- **Refonte UX (« Option B+ »)** : liste d'offres épurée à 4 données clés + panneau latéral maître-détail sur desktop, prospection PME clarifiée avec aides 2026 exactes, barre latérale fixe et relances bornées à 45 jours.
- **Sécurité & fiabilité** : déduplication atomique cross-source (`BEGIN IMMEDIATE` + préservation description longue), synchronisation des lettres IA et protection des éditions manuelles, filtrage strict des offres seniors/durées bruitées, échappement `.env`, durcissement Docker (`read_only`, `cap_drop: ALL`) et extension MV3 (icônes PNG, champs EU, sécurité expéditeur).
- **Performance & propreté** : polices `latin`/`latin-ext` allégées, code-splitting `React.lazy`, tutoiement cohérent et suppression des modules morts (`cv/render.py`, `store/alerts.py`).

## [4.1.0]

### Added

- **Éditeur visuel complet du profil (`SetupView`, `ExperienceProjectsEditor`, `ZonePickerField`)** :
  - Ajout / modification / suppression directe de `experiences[]` et `projects[]` depuis l'interface, répercutés immédiatement sur les CV PDF Typst.
  - Réglage individuel du rayon en `km` sur chaque commune cible (`1..150 km`).
- **Portabilité & Effacement RGPD (Art. 17 & 20)** :
  - Endpoints `GET /api/v1/rgpd/export` et `POST /api/v1/rgpd/purge` + carte dédiée dans **Profil & Sources** (téléchargement JSON et confirmation explicite `SUPPRIMER`).
- **Bookmarklet 1-clic HITL** :
  - Endpoint `GET /api/v1/bookmarklet` (strictement limité au loopback), bouton de copie dans `Importer une offre`, et ouverture automatique pré-remplie via `#import=...`.

## [4.0.0]

### Changed

- **Refonte UI complète (« Instrument Éditorial Français »)** :
  - Remplacement de l'interface vanilla JS par **React 19 + Vite + TypeScript + Tailwind v4** dans `frontend/`, compilé vers `src/career_copilot/web/`.
  - Typographie éditoriale auto-hébergée (`Newsreader`, `IBM Plex Sans`, `IBM Plex Mono`), thème clair papier chaud par défaut + mode sombre encre, zéro gradient décoratif, zéro CDN externe, zéro `style` inline (`script-src 'self'; style-src 'self'; font-src 'self'`).
  - 4 vues structurées (Tableau de bord, Offres & Prospection SIRENE, Suivi & Relances, Profil & Sources) et tiroir unifié offre / modèle CV Typst / lettre / entretien.
- **CI** : ajout d'un job Node 22 `frontend-build` (`npm ci && npm run typecheck && npm run build`).

## [3.3.0]

### Added

- **Typst PDF Engine & Pure-Python ATS Check (`cv/typst_engine.py`, `cv/ats_check.py`, `cv/payload.py`)**:
  - 3 ATS-safe French `.typ` templates (`classique_fr`, `moderne_ats`, `academique_stage`) compiled purely via `typst` with JSON `sys.inputs` only and jailed `--root` (zero template injection, zero Pango/GTK OS deps).
  - French Typst cover letter template (`letters/templates/letter_fr.typ`) and automatic 1-page compact fallback.
  - Pure-Python `pypdf` ATS readability check (`verify_ats_pdf`) stored inside `dossier.json`.
  - New authenticated endpoints `GET /api/v1/cv/templates`, `GET /api/v1/ai/status`, and `?template=...` query parameter on `POST /api/v1/offers/{offer_id}/kit`.
- **Optional Loopback Ollama / BYOK AI Adapter (`career_copilot.ai`)**:
  - Opt-in letter polishing strictly disabled by default (`DISABLE_AI=1`), enforcing loopback-only hosts for Ollama and `net.public_network` anti-SSRF routing for external providers.
- **Zero-Friction Demo Mode (`career-copilot demo`)**:
  - Instant fictional `Alex Martin` sandbox with 8 realistic French offers, 2 pre-generated Typst CV/letter kits, 2 applications, and interview prep.

### Changed

- Replaced default `weasyprint` runtime dependency with `typst>=0.12.0` (moved `weasyprint>=62.0` to optional `legacy-pdf` extra) and slimmed `Dockerfile` to `fonts-liberation`.

## [3.2.0]

### Added

- **Self-Contained Core & Legal Discovery (`src/career_copilot`)**:
  - Offline French communes dataset (`geo/data/communes_fr.json.gz`, 34,969 communes) and `GET /api/v1/geo/cities`.
  - SSRF-hardened `net.public_network` transport, pure `geo.distance`, and standalone `scoring` package.
  - Legal source providers (`csp`, `sirene` with RGPD anti-EI/non-diffusible filter and 2025–2026 apprentissage cost pitch, documented `ats_public` boards excluding Workday CXS, BYO-key `francetravail`, and OSS non-profit `lba_nonprofit`).
  - Official plugin boundary via Python `entry_points` (`career_copilot.sources` and `career_copilot.hooks`).
  - New API v1 routes: `POST /api/v1/offers/import`, `POST /api/v1/profile/import-cv`, `POST /api/v1/spontaneous/search`, `PUT /api/v1/offers/{offer_id}/letter`, `GET /api/v1/sources`, and `POST /api/v1/auth/exchange`.
  - Bounded subprocess discovery runner wired by default in `create_app()`, plus `career-copilot discover` and `career-copilot migrate-data` (WAL checkpointing).
- **Safe Local Auth Bootstrap & Anti-DNS-Rebinding**:
  - Single-use 60s `#code=...` URL fragment bootstrap (`career-copilot serve --open`) exchanged into `sessionStorage` Bearer token, plus strict `Host` header validation.

### Changed

- Switched license to **AGPL-3.0-or-later** (dual commercial licensing available).
- Switched default data storage to XDG (`~/.local/share/career-copilot-fr/career-copilot.db` with fallback to `hellowork.db`).
- Added top-level `"data"` exclusion to `scripts/verify_oss_export.py`.

### Removed

- Removed legacy `bot/` directory, `playwright`/`python-jobspy` optional extras, and obsolete `submission`/`assist`/`hellowork_cli`/`daily` subpackages.

## [3.1.0]

### Added

- **Dual Stage/Alternance & Student-Job Geo Zones**:
  - Separate `job_zones` configuration in Profile v2 (`effective_job_zones` fallback to main `zones` when omitted).
  - Dedicated Student-Job availability constraints (`job_availability`: `exclude_sunday`, `exclude_long_weekday_shifts`, `part_time_only`, `max_weekly_hours`, `allow_seasonal_full_time`, `extra_reject_keywords`).
  - Setup UI quick-summary chips displaying active Stage zones count, Job zones count (or `"Mêmes que Stage"`), and active Student-Job availability badges.
- **SQLite FTS5 Search & SQL Pagination**:
  - Schema migration v5 introducing FTS5 full-text search over offers and SQL-level paginated filtering.
- **HTML + Plain-Text Recap**:
  - Daily and evening HTML + plain-text email recap formatting with clean section breakdown.
- **PyPI Packaging & OSS Community Tooling**:
  - `.github/workflows/release.yml` with `verify_oss_export.py`, `python3 -m build`, `SHA256SUMS.txt`, and PEP 740 OIDC trusted publishing (`pypa/gh-action-pypi-publish@release/v1`).
  - `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, issue templates, and PR template.

### Changed

- Bumped minimum `weasyprint>=70.0` dependency for upstream security fixes.
- Updated `[project.urls]` metadata to `https://github.com/ilian21012005-bit/career-copilot-fr`.
- Hardened student-job keyword/geo filters and mail complexity boundaries.

## [3.0.0]

### Added

- **Standalone Zero-PII `src/career_copilot` Package**:
  - `cli`, `fs_privacy`, `db.migrations` (SQLite WAL + `PRAGMA user_version`), `profile` (v1/v2 validation + `0600` atomic storage), `store`, `sources`, `cv`, `assist`, `interview`, `scoring`, `api`, and `web`.
- **FastAPI OpenAPI Server & Strict-CSP Web UI**:
  - Factory `create_app()` with constant-time Bearer/Basic auth, `/healthz`, `/api/v1/*`, Jinja2 shell, and native ES modules with zero `innerHTML` or external CDNs.
- **Hardened Container & OSS Leak Gate**:
  - Non-root read-only `Dockerfile` / `docker-compose.yml` bound to `127.0.0.1:8765`.
  - `scripts/verify_oss_export.py` zero-PII export verifier and CI workflow.
