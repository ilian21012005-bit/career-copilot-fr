# career-copilot-fr

[![CI](https://github.com/ilian21012005-bit/career-copilot-fr/actions/workflows/ci.yml/badge.svg)](https://github.com/ilian21012005-bit/career-copilot-fr/actions/workflows/ci.yml)
[![Démo GitHub Pages](https://img.shields.io/badge/d%C3%A9mo-GitHub%20Pages%20%280%20inscription%29-0f766e.svg)](https://ilian21012005-bit.github.io/career-copilot-fr/)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB.svg)](https://www.python.org/downloads/)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![Zero-PII](https://img.shields.io/badge/privacy-zero--PII-0f766e.svg)](SECURITY.md)

Copilote open source, **100 % local** et **zero-PII** pour trouver, trier, préparer et suivre tes **stages**, **alternances** et **jobs étudiants** en France — sans serveur tiers, sans pistage et sans candidature automatisée à l'aveugle.

> **[Essayer la démo en ligne — 0 inscription](https://ilian21012005-bit.github.io/career-copilot-fr/)**  
> Explore l'interface complète directement dans ton navigateur (sandbox fictif `Alex Martin`, état en mémoire, aucune donnée personnelle requise).

---

## Aperçu de l'interface

| Tableau de bord & priorités | Offres, score XAI & dossier CV/LM | Prospection PME SIRENE (Décret 2026-168) |
| :---: | :---: | :---: |
| ![Tableau de bord Career Copilot FR](docs/screenshots/dashboard.png) | ![Vue Offres et onglet Candidature](docs/screenshots/offers-letter.png) | ![Prospection PME et aides apprentissage](docs/screenshots/prospecting-pme.png) |

---

## Démarrage rapide (Linux, macOS, Windows)

### 1. Sans cloner (recommandé : `uvx` / Python 3.12+)

Installer [`uv`](https://docs.astral.sh/uv/) si besoin :

- **Linux** : `curl -LsSf https://astral.sh/uv/install.sh | sh`
- **macOS** : `brew install uv` (ou `curl -LsSf https://astral.sh/uv/install.sh | sh`)
- **Windows (PowerShell)** : `irm https://astral.sh/uv/install.ps1 | iex`

Puis sur **les 3 OS** (terminal Bash, Zsh ou PowerShell) :

```bash
# Essayer instantanément avec un bac à sable fictif (offres, CV démo, lettres PDF)
uvx career-copilot-fr demo

# Ou démarrer ton espace personnel privé (127.0.0.1:8765 + ouverture navigateur)
uvx career-copilot-fr start
```

> **Emplacement du coffre local (`CAREER_COPILOT_DATA_DIR` pour le personnaliser)** :  
> - **Linux** : `~/.local/share/career-copilot-fr` (ou `$XDG_DATA_HOME/career-copilot-fr`)  
> - **macOS** : `~/Library/Application Support/career-copilot-fr`  
> - **Windows** : `%LOCALAPPDATA%\career-copilot-fr`

### 2. Depuis le code source (`uv`)

```bash
git clone https://github.com/ilian21012005-bit/career-copilot-fr.git
cd career-copilot-fr
uv sync

uv run career-copilot demo
# ou pour ton vrai espace privé :
uv run career-copilot start
```

> **Alternative PyPI** : `pip install career-copilot-fr` puis `career-copilot demo` / `career-copilot start`.  
> **Aperçu miniature PNG des CV uploadés (optionnel)** : `poppler-utils` sur Linux, `brew install poppler` sur macOS ; optionnel sous Windows (téléchargement PDF et lettres Typst fonctionnent sans rien installer).  
> **Note Windows ARM64** : `typst` ne publie pas encore de wheel `win_arm64` — utilise Python x64 via émulation ou Docker Desktop.

### 3. Docker durci (`read_only`, non-root)

```bash
docker compose -f docker-compose.yml config
docker compose -f docker-compose.yml up -d
curl -fsS http://127.0.0.1:8765/healthz

# Clé d'accès locale générée au 1er démarrage :
docker compose -f docker-compose.yml exec career-copilot cat /data/career-copilot-token
```

---

## Pourquoi 100 % local et sans auto-apply ?

1. **Tes données personnelles restent sur ta machine** : CV PDF, coordonnées, candidatures et notes vivent dans une base **SQLite WAL + FTS5** privée (`0700` / `0600`, refus des liens symboliques, `127.0.0.1` par défaut). Aucune revente de profil ni base cloud exposée.
2. **Zéro spam recruteur / zéro ban de compte** : les bots d'envoi massif envoient des lettres génériques et abîment ta réputation auprès des ATS. Ici, tu gardes le contrôle humain (HITL) à chaque clic : scoring lisible, filtre anti-ESN optionnel, prompt IA sans clé à copier vers ChatGPT/Claude/Gemini/Le Chat (ou Ollama local), compilation PDF A4 vérifiée sans faits inventés, et extension Co-pilot MV3 pour pré-remplir les formulaires sans jamais soumettre sans ton accord.
3. **Coût 0 € par défaut** : sources légales publiques (France Travail v2, La Bonne Alternance, Annuaire Entreprises SIRENE, flux ATS directs) et aide chiffrée **Décret n° 2026-168** sur les PME de moins de 250 salariés.

---

## Accès multi-appareils auto-hébergé (Any-Device, 0 €)

Tu veux consulter tes offres ou suivre tes relances J+7 depuis ton téléphone en restant 100 % souverain ?

- **Option privée recommandée — Tailscale / WireGuard** : laisse le serveur écouter sur `127.0.0.1:8765` et expose uniquement à ton tailnet privé (`tailscale serve 8765`). Ton mobile accède au PWA (`icon-192.png`, `apple-touch-icon.png`) chiffré de bout en bout sans ouvrir aucun port public.
- **Option nom de domaine HTTPS — Cloudflare Tunnel / Caddy** : place un reverse proxy TLS devant `127.0.0.1:8765` avec authentification Zero Trust en amont du jeton Bearer (`>= 32` caractères, `hmac.compare_digest`).

---

## Fonctionnalités principales (`v6.0.0`)

- **3 filières indépendantes ou combinées** : `Stage`, `Alternance` et `Job étudiant`, avec double périmètre géographique (`zones` vs `job_zones`) et contraintes horaires campus.
- **Onboarding en 3 étapes & `Ctrl+K`** : assistant guidé dès le premier lancement (import CV avec pré-remplissage des champs vides, choix filière/ville, 1ère collecte) + palette de commandes rapides `Ctrl+K` / `Cmd+K` et navigation clavier (`j`/`k`/`r`/`x`).
- **Explication du score (XAI) & filtre ESN** : synthèse claire des raisons, écarts et distance km dans le dossier d'offre, plus interrupteur `Masquer ESN / cabinets`.
- **Coffre CV PDF & Lettres A4 anti-hallucination** : dépôt sécurisé (`0600`), pont IA zéro-coût et génération PDF locale via Typst.
- **Prospection PME ciblée (SIRENE + La Bonne Boîte v2)** : calcul de l'aide à l'embauche apprentissage 2026 (< 250 salariés) et préparation de candidature spontanée en 1 clic.
- **Extension navigateur Co-pilot MV3 (`extension/`) & serveur MCP (`career-copilot-mcp`)** : pré-remplissage ATS à la demande et intégration locale avec les clients MCP stdio.

---

## Qualité & vérifications locales

```bash
uv run ruff format --check src tests scripts
uv run ruff check src tests scripts
uv run ty check src
DISABLE_AI=1 STANDALONE_CAREER_MODE=1 uv run pytest -q
node --test tests/test_extension_dom.mjs
(cd frontend && npm run typecheck && npm run build && npm run build:demo)
DISABLE_AI=1 STANDALONE_CAREER_MODE=1 uv run python scripts/verify_oss_export.py --source .
```

---

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — packages, schéma SQLite WAL/FTS5 et API FastAPI.
- [RUNBOOK.md](RUNBOOK.md) — exploitation locale, migrations, Docker et sauvegardes.
- [SECURITY.md](SECURITY.md) — garanties zero-PII, CSP stricte et signalement.
- [CONTRIBUTING.md](CONTRIBUTING.md) & [CLA.md](CLA.md) — contribution et accord contributeur.
- [NOTICE](NOTICE) & [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) — licence **AGPL-3.0-or-later** et double licence commerciale.
- [CHANGELOG.md](CHANGELOG.md) — historique des versions (`v3.0.0` à `v6.0.0`).
- [docs/research/2026-12-04-mega-plan-last-dance.md](docs/research/2026-12-04-mega-plan-last-dance.md) — feuille de route v6.0.0 & perspectives SaaS/Mobile.
- [extension/README.md](extension/README.md) — installation locale Chrome / Firefox de l'extension ATS.
