# Méga Plan d'Action « Last Dance » — `career-copilot-fr` (`v6.0.0` OSS & Feuille de route Any-Device / Payant)

*Date : 4 décembre 2026 · Synthèse consolidée des 4 recherches externes (2025–2026 : benchmarks OSS/emploi, UX/UI & psychologie web, architectures Any-Device, légal FR/UE & facturation) et de l'audit interne `v5.5.0`.*

---

## 0. Décisions stratégiques directrices

1. **Conserver l'esthétique « Instrument Éditorial Français »** (`Newsreader` + `IBM Plex`, papier clair + encre sombre, filet `1px`, zéro CDN, CSP stricte) : alignée avec les standards productivité 2025–2026 (Linear, Stripe, Attio, Welcome UI). Pas de refonte visuelle *big bang*, mais des gains ciblés sur la clarté cognitive, le flux d'entrée, l'accessibilité WCAG 2.2 AA et la fiabilité.
2. **Publier d'abord une `v6.0.0` OSS irréprochable (0 € burn)** avant d'écrire la moindre ligne d'infrastructure SaaS multi-utilisateurs : valider l'appétit réel via `uvx`, démo GitHub Pages et liste d'attente Cloud.
3. **Rester strictement Human-in-the-Loop (HITL)** : zéro auto-apply aveugle (leçon AIHawk & mur anti-spam Greenhouse 2026 : 90 % des employeurs rejettent les spams IA suspectés ; 97 % des candidatures de masse échouent), zéro scraping fragile type LinkedIn/Indeed (`HTTP 999` / `403`).

---

## 1. Plan d'exécution « Last Dance » (`v6.0.0` OSS)

### Sprint 1 — Correctifs critiques & Élagage complet
- **6 bugs critiques à corriger** :
  1. Remplacer les IDs de modèles IA fictifs/inexistants dans `src/career_copilot/ai/presets.py` par de vrais IDs de production vérifiés (`gemini-2.5-flash-lite`, `llama-3.3-70b-versatile`, `gpt-4o-mini`, `claude-3-5-haiku-latest` / `claude-sonnet-4-5`, `mistral-small-latest`, `deepseek-chat`).
  2. Corriger l'auto-remplissage CV au premier démarrage (`cv_vault.py` + `SetupView.tsx`) : retourner systématiquement `extracted_draft` dans `PUT /api/v1/cvs/{category}` et fusionner les champs vides côté UI même si l'utilisateur a déjà touché un critère (`profileDirty`).
  3. Corriger la priorité des statuts dans `OfferListRow.tsx` : évaluer `interview`, `replied`, `applied`, `rejected`, `ignored` avant `has_kit`.
  4. Éviter les 5 appels API fantômes sur mobile dans `OffersView.tsx` en conditionnant le montage de `OfferDetailPanel` au breakpoint desktop (`min-width: 1024px`).
  5. Aligner le KPI `Dossiers prêts` (`analytics_service.py`) sur les offres actives uniquement (`new`, `shortlist`, `prepared`, `to_finish`).
  6. Supprimer l'injection silencieuse de dates de stage hardcodées (`2027-01-18 → 2027-05-14`) dans `profile/model.py` et harmoniser la durée par défaut.
- **Élagage code mort, CLI & UI étudiante** :
  - Retirer les 3 dépendances Python inutilisées (`beautifulsoup4`, `et-xmlfile`, `openpyxl`) de `pyproject.toml`.
  - Supprimer les drapeaux CLI ambigus/morts (`--send`, `--standalone` dans `cli.py`/`daemon.py`), ne conserver que `--prepare-kits`.
  - Retirer les endpoints zombies/doublons (`POST /api/v1/runs/sync`, `POST /api/v1/profile/import-cv`, `POST /api/v1/offers/{offer_id}/ai/bridge-prompt`), les paramètres `template` ignorés et les anciens marqueurs `hellowork_*`.
  - Corriger le couplage global `get_profile()` dans `store/kits.py` au profit de `handle.data_dir`.
  - Nettoyer l'UI étudiante : sortir la case *Mode commercial strict* et le bloc *MCP stdio développeurs* de `RuntimeAiSettingsSection.tsx`, replier les slugs ATS dans `<details>` et mettre en avant l'extension navigateur (`AtsBoardsCard.tsx`), retirer le Bookmarklet JS redondant (`ImportOfferModal.tsx`), supprimer la double navigation burger sur mobile (`AppShell.tsx`) et le résidu textuel technique dans `extension/popup.js`.

### Sprint 2 — Refonte UX, Psychologie Produit & Craftsmanship Web (WCAG 2.2 AA)
- **Onboarding 3 étapes (< 60 s)** (`OnboardingWizard.tsx`) quand `!profile_configured` : Upload CV PDF → Contrats/Domaine/Ville → Lancer la 1re recherche et atterrir sur `Offres`.
- **Progressive Disclosure dans `SetupView.tsx`** : 6–8 champs essentiels visibles d'emblée, sections secondaires repliées avec résumé d'état sur `<summary>`, lien direct `francetravail.io` + mini-guide dans `RuntimeSettingsCard.tsx`.
- **Psychologie anti-abandon (Routine 15 min/jour)** :
  - Score explicable XAI dans `OfferDetailsBody.tsx` (signaux factuels présents/manquants, zéro boîte noire).
  - Relances sans culpabilisation sur `HomeView` / `BoardView` + état de clôture calme + spinner de scan et guidage constructif si 0 offre + bandeau `Mode Démo` propre dans `AppShell.tsx` + aide clé locale sur `AuthGate.tsx`.
  - Dédoublonnage actions `OfferDetailHeader.tsx`, `Ouvrir Mail` sur `buildShortEmailMessage` dans `OfferLetterTab.tsx`, suppression du flash par défaut sur `ProspectingView.tsx`, remplacement des `window.confirm` par un `ConfirmModal` accessible.
- **Craftsmanship Web 2026 & WCAG 2.2 AA** :
  - Toggle *« Masquer ESN / cabinets »* + tri *« Plus récentes »* mis en avant (`OffersToolbar.tsx`).
  - Raccourcis clavier `j`/`k`/`Enter`/`Escape`, `useDeferredValue`, palette rapide `Cmd+K` / `Ctrl+K` (`CommandPalette.tsx`), `role="tablist"`/`aria-selected`, `useFocusTrap` sur lightbox, autocomplétion clavier communes, actions 1-clic Kanban (`SC 2.5.7`), cibles tactiles ≥ `44×44px` (`SC 2.5.8`).
  - Icônes PWA PNG (`180×180` Apple, `192×192`, `512×512`).

### Sprint 3 — Vitrine GitHub, Gouvernance, Démo en ligne & Release `v6.0.0`
- **Screenshots réels + refonte `README.md`** (`docs/screenshots/*.png` autorisés explicitement dans `verify_oss_export.py` tout en bloquant le reste), mise en avant `uvx career-copilot-fr demo` / `start` et section « Pourquoi 100 % local et sans auto-envoi ? ».
- **Démo statique GitHub Pages (`VITE_DEMO_STATIC=1`)** : jeu fictif `Alex Martin` 100 % navigateur (tree-shaken du bundle local), workflow `.github/workflows/pages.yml` validé `actionlint` + `zizmor`.
- **Gouvernance Dual-License** : `CLA.md` contraignant aligné avec `NOTICE` et `CONTRIBUTING.md`.
- **Parité `v6.0.0`** + `CHANGELOG.md` + validation clean-room wheel.

---

## 2. Roadmap Post-Publish — Version « Any-Device » (PC, iPhone, Android, Tablette)

| Option | Coût / mois | Compatibilité stack actuelle | UX Mobile (iOS + Android) | Décision |
|---|---|---|---|---|
| **A. Self-hosted + Tunnel** *(Docker + Tailscale Serve / CF Tunnel)* | 0 € (PC perso) ou ~6 € VPS | 100 % native | Bonne pour power-users ; setup CLI inadapté au grand public ; coupe si PC éteint | Documenter dès `v6.0` |
| **B. 100 % Navigateur** *(SQLite WASM + Typst WASM)* | 0 € (sync PowerSync ~$49/m) | Réécriture Python → TS/WASM | Bloqué par CORS import URL, OAuth2 `client_secret` France Travail, purge ITP 7j Safari iOS | **Rejeté** |
| **C1. Cloud UE léger (Gagnant)** *(Hetzner DE/FI + SQLite/tenant + Litestream v0.5 + Scaleway S3 Paris + TEM)* | ~7–9 € (100 u.) · ~18–25 € (1k u.) · ~55–95 € (10k u.) | **95 % native** (FastAPI + SQLite WAL/FTS5 + Typst conservés) | **Excellente** : 1 URL + PWA écran d'accueil, sync instantanée multi-appareils | **Cible Phase 2** |
| **C2/C3. Postgres géré / Fly + Turso** | 20–65 € (100–1k u.) · 450+ $ Turso à 10k u. | Réécriture FTS5 → Postgres | Idem C1 | Seulement si > 10k actifs |
| **D. Apps natives** *(Tauri v2 / Capacitor)* | Apple $99/an + Mac + Google $25 | iOS interdit les sidecars Python ; Apple rejette les wrappers web (4.2) | Lourd en solo | Non prioritaire |

### Réalité Mobile 2026 (sans extension Chrome/Safari)
- Chrome Android et iOS ne supportent pas les extensions MV3 ; Safari iOS impose Mac + Xcode + $99/an.
- **Solution retenue à 0 €** :
  1. **Android PWA** : `Web Share Target API` (`share_target` dans le manifest).
  2. **iOS / iPadOS** : Raccourci iOS officiel (Apple Shortcuts en 1 lien iCloud) + bouton « Coller l'URL ».
  3. **Candidature mobile** : Tiroir « Copie Express » (`navigator.clipboard.writeText`) + partage fichier via `navigator.share({ files })`.
  4. **Firefox Android** : publication AMO gratuite avec `gecko_android`.

### 4 découplages à garder propres pour la Phase 2 (à ne coder qu'au passage Cloud)
1. `TenantContext` + `AuthProvider` (Magic Link + WebAuthn Passkeys + cookies `HttpOnly; Secure; SameSite=Lax` + SQLite par utilisateur répliqué Litestream v0.5).
2. Séparation **Worker de collecte mutualisé** (pool offres publiques, préservation quotas SIRENE 7 req/s & France Travail) vs **DB privée candidat**.
3. **Isolation Typst + aperçu PDF côté navigateur (`pdf.js`)** pour éliminer Poppler/`pdftoppm` côté serveur sur des fichiers non fiables.
4. `BlobStore` (`LocalFSBlobStore` 0600 → `S3BlobStore` Scaleway Paris).

---

## 3. Conformité Légale FR/UE, Facturation Solo & Monétisation

- **EU AI Act (Règlement 2024/1689 + Digital Omnibus 2026/1744)** : Annexe III reportée au **2 décembre 2027**, Article 50 actif depuis le **2 août 2026**. Outil B2C côté candidat = **non haut risque** (garder la relecture humaine sur les lettres, Art. 50(2)). **Red-line B2B2C** : ne jamais vendre de scoring/présélection IA d'étudiants aux écoles/CFA (Annexe III 4(a) + blocage profilage Art. 6(3)).
- **APIs Publiques FR** :
  - DINUM Recherche d'Entreprises (SIRENE) & Geo = Etalab 2.0 (commercial OK avec attribution).
  - **La Bonne Alternance** = **clause non-lucrative stricte** → toujours désactivée en offre commerciale via `COMMERCIAL_SAFE=1`.
  - France Travail = CGU spécifiques (logo + attribution + habilitation commerciale requise avant lancement payant).
- **RGPD / CNIL SaaS** : hébergement 100 % UE + DPA Art. 28 + LLM avec Zero Training (Mistral UE ou BYOK) + purge auto comptes inactifs à 12–24 mois + export/suppression Art. 17/20.
- **AGPL-3.0 + Dual Licensing** : `CLA.md` contraignant avant toute PR externe.
- **Facturation micro-entreprise FR (2026)** : franchise TVA maintenue à **37 500 €**, URSSAF BNC **25,6 %**, seuil TVA UE B2C **10 000 €**.
  - **Stripe France direct (1,5 % + 0,25 €, 0 % TVA Art. 293 B)** recommandé en Phase 1 (vs Paddle/Creem MoR qui gomment la franchise TVA sur acheteurs FR, Polar.sh à ~6,5 % hors-US, et Lemon Squeezy dont la fermeture définitive est prévue le 31 mars 2027).
- **Offre tarifaire anti-churn** : cœur OSS 100 % gratuit & complet ; **Pass Saison Cloud sans abonnement (19 € / 3 mois ou 29 € / 6 mois)** avec quotas IA bornés ; B2B2C écoles/CFA (1 500–3 500 €/an) uniquement après traction B2C et sans LBA/scoring IA.

---

## 4. Playbook de Lancement Organique (0 € Pub) & Seuil Go/No-Go Cloud

1. **Pré-requis** : README avec 3 screenshots + GIF, `uvx career-copilot-fr`, démo GitHub Pages en ligne, PyPI Trusted Publisher (OIDC), `CLA.md`.
2. **Séquence J0–J14** : Show HN (mardi–jeudi 14h–16h CET) → LinuxFr.org → Reddit FR (`r/etudiants`, `r/developpeurs`, `r/emploi`) & EN (`r/selfhosted`, `r/Python`) → LinkedIn FR (vidéo 45 s + angle PME `<250 sal.` Décret 2026-168) + Discords d'écoles.
3. **Validation Cloud** : lien waitlist discret *« Accès Cloud multi-appareils sans installation (Pass Saison 19 €) »*. **Seuil Go/No-Go avant de coder le SaaS** : **≥ 100 inscrits qualifiés** ou **2 pilotes CFA signés**.
