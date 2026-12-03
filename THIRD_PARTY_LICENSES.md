# Licences tierces & Attributions — `career-copilot-fr`

Ce document recense les ressources embarquées et principales bibliothèques open source utilisées par **career-copilot-fr**.

## 1. Polices embarquées (0 CDN externe)

| Police | Emplacement | Auteur / Origine | Licence |
|---|---|---|---|
| **Source Sans 3 Variable** (`SourceSans3-VF.ttf`, `SourceSans3-Italic-VF.ttf`) | `src/career_copilot/letters/fonts/` | Paul D. Hunt / Adobe | SIL Open Font License 1.1 (`OFL-1.1`) |
| **Source Serif 4 Variable** (`SourceSerif4-VF.ttf`, `SourceSerif4-Italic-VF.ttf`) | `src/career_copilot/letters/fonts/` | Frank Grießhammer / Adobe | SIL Open Font License 1.1 (`OFL-1.1`) |
| **Newsreader Variable** (`@fontsource-variable/newsreader`) | `src/career_copilot/web/static/assets/` | Production Type / Fontsource | SIL Open Font License 1.1 (`OFL-1.1`) |
| **IBM Plex Sans** (`@fontsource/ibm-plex-sans`) | `src/career_copilot/web/static/assets/` | IBM / Fontsource | SIL Open Font License 1.1 (`OFL-1.1`) |
| **IBM Plex Mono** (`@fontsource/ibm-plex-mono`) | `src/career_copilot/web/static/assets/` | IBM / Fontsource | SIL Open Font License 1.1 (`OFL-1.1`) |

## 2. Données publiques embarquées

| Jeu de données | Emplacement | Source officielle | Licence |
|---|---|---|---|
| **Communes françaises** (34 969 communes, codes postaux, INSEE, coordonnées) | `src/career_copilot/geo/data/communes_fr.json.gz` | DINUM / Etalab (`geo.api.gouv.fr`) | Licence Ouverte Etalab 2.0 |

## 3. APIs publiques françaises interrogées à la demande (non embarquées)

| Service | Usage | Conditions / Licence |
|---|---|---|
| **API Recherche d'Entreprises (DINUM / SIRENE)** | Prospection PME (personnes morales actives/diffusibles uniquement) | Licence Ouverte Etalab 2.0 |
| **Choisir le Service Public (CSP)** | Flux RSS publics stages / alternances | Licence Ouverte Etalab 2.0 |
| **France Travail Offres v2 / La Bonne Boîte v2 / ROMEO v2** | Connecteurs BYO-Key partenaire OAuth2 | CGU Partenaire France Travail (`francetravail.io`) |
| **La Bonne Alternance (DGEFP / beta.gouv.fr)** | Connecteur alternance OSS non lucratif (`COMMERCIAL_SAFE=0` uniquement) | API Apprentissage v3 (usage non lucratif) |

## 4. Dépendances logicielles majeures

### Backend Python (`pyproject.toml`)
- **FastAPI** — MIT
- **Pydantic v2** — MIT
- **Uvicorn** — BSD-3-Clause
- **Typst** (Python binding + compilateur Rust) — Apache-2.0
- **pypdf** — BSD-3-Clause
- **BeautifulSoup4** — MIT
- **lxml** — BSD-3-Clause
- **openpyxl** / **et-xmlfile** — MIT
- **requests** — Apache-2.0
- **urllib3** — MIT

### Frontend (`frontend/package.json`)
- **React 19** & **React DOM** — MIT
- **Vite** & **@vitejs/plugin-react** — MIT
- **Tailwind CSS v4** — MIT
- **TypeScript** — Apache-2.0
- **lucide-react** — ISC

Pour obtenir l'inventaire complet des licences résolues dans votre environnement, exécutez `uv pip list` et `cd frontend && npm ls --all`.
