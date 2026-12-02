# Étude approfondie : Marché CV/LM, Science du Recrutement ATS, IA vs Python & Architecture Cible (`career-copilot-fr`)

> **Date de vérification** : 2 décembre 2026 | **Périmètre** : France & International (2020–2026), filières **Stage**, **Alternance** et **Job étudiant**, contrainte hôte **Intel i7-8550U / 7,6 Go RAM (CPU uniquement)**, zéro-PII et anti-hallucination.
> **Règle épistémique** : Chaque donnée distingue explicitement **`[Étude empirique / RCT]`**, **`[Enquête déclarative datée]`**, **`[Source officielle / Doc éditeur]`** et **`[Inconnues / Limites]`**.

---

## TL;DR — Verdict exécutif

1. **Pourquoi l'approche « IA générique par filière + remplacement de mots-clés en Python » (Option B) échoue sur le cœur du problème** :
   - En français, injecter dynamiquement des mots-clés dans une prose pré-générée casse l'élision (`de/d'`), les accords en genre/nombre et les prépositions (*en/avec/sur/chez*), tout en fabriquant des **mensonges par contamination croisée** (ex. injecter `Docker` dans une puce d'une expérience où l'outil n'a jamais servi).
   - Surtout, en France, **91,5 % des dossiers sont lus par des humains et seuls 8,5 % des recruteurs utilisent un pré-tri IA** (`[Enquête HelloWork 2026]`, *n* = 695 recruteurs). Une lettre « Master » générique avec `{entreprise}` et `{poste}` collés produit exactement la prose interchangeable rejetée par **62 % des employeurs** (`[Enquêtes US/FR 2024–2026]`).
   - En revanche, le **polissage IA 1-fois du profil maître (validé par l'humain) + zéro LLM par offre** écrase toute concurrence sur le **Job étudiant** (où les managers filtrent sur les créneaux horaires, la proximité et la fiabilité) et garantit une **base CV modulaire 100 % hors-ligne**.
2. **Pourquoi le 100 % LLM libre par offre (Option D) et le « Scoped-C naïf » échouent aussi** :
   - L'Option D invente des métriques/compétences, expose aux injections de prompt cachées dans les offres et casse les budgets de mise en page 1 page.
   - Même l'Option C classique (JSON structuré par offre) comporte 4 pièges révélés par notre stress-test contradictoire : **fuite de quasi-identifiants RGPD** (`école + entreprise + dates`) sur les tiers gratuits qui entraînent sur les données, **contamination croisée** si la vérification utilise une *allowlist globale* au lieu d'une *allowlist scopée par `source_id`*, **cascade de repli vers le texte robotique** si le validateur rejette tout le bloc, et **clichés structurels français** (*« Votre offre a retenu toute mon attention… »*) que les listes de mots bannis ne suffisent pas à bloquer.
3. **Architecture gagnante recommandée (`Hybride Routée par Filière` — v5.5)** :
   - **Socle Tier 0 (toujours actif, hors-ligne, 0 €)** : CV composé de **blocs modulaires vérifiés et approuvés une fois** (avec aide optionnelle 1-fois par IA ou pont copier-coller sans clé API), classés et sélectionnés par Python selon l'offre → **0 % d'hallucination croisée** + densité 1 page maîtrisée. Filière **Job étudiant** toujours en Tier 0 (encadré disponibilités/mobilité + message court 5–8 lignes).
   - **Couche Tier 1 (`Scoped-C`, strictement opt-in BYOK, Stage & Alternance uniquement)** : appel API pseudonymisé (`[ECOLE_1]`, `[ENT_1]`, `[VILLE_1]`) limité à **2 surfaces à fort ROI** : (1) Titre + accroche CV 1–2 lignes, (2) corps de Lettre court (200–260 mots : fait entreprise + 2 preuves liées chacune à un `source_id` unique). Les dates, le rythme d'alternance, les coordonnées et la logistique restent injectés **100 % par Python**.
   - **Coût réel** : **`$0.00`** (Mistral Free Mode / OpenRouter `:free` / Groq 100K TPD — avec consentement explicite de confidentialité) ou **`~0,06 € à 0,09 €` pour 100 dossiers complets** sur API payante sans entraînement (**Mistral Small 4**, **GPT-4o-mini**, **Claude Haiku 5.5**, **Gemini 2.5 Flash-Lite**).
   - **Moteur PDF** : conserver **Typst** (`typst>=0.14.0`, <50 ms, <50 Mo RAM, zéro daemon) en activant `ligatures: false`, `number-width: "tabular"`, `#pdf.artifact` et la stratégie double thème (`ats-executive` 1 colonne stricte + `pme-moderne` optionnel pour envoi direct).

---

## 1. Contexte & Contraintes de `career-copilot-fr`

- **Stack existante** : Python 3.12+/uv, FastAPI/Uvicorn, Pydantic v2, SQLite WAL, frontend React/Vite/Tailwind, génération PDF locale via Typst (`pyproject.toml` déclare actuellement `typst>=0.12.0`).
- **Existant déjà observé dans le code** :
  - `src/career_copilot/ai/client.py` supporte `ollama`, `openai_compat`, `anthropic`, avec `DISABLE_AI=1` par défaut.
  - `src/career_copilot/api/kit_generator.py` génère le CV de manière **100 % déterministe** (`cv/payload.py`, zéro appel IA), tandis que `polish_letter_draft()` ne fait qu'un léger polissage du brouillon déterministe (`letters/bodies.py`).
- **Contraintes machine & projet** : Intel i7-8550U (4C/8T), **7,6 Go RAM, sans GPU** (zéro démon lourd), zéro-PII sur le dépôt, authentification locale, anti-hallucination strict sur `facts`, `experiences` et `projects`.

---

## 2. Étude du marché CV & Lettre de motivation (2025–2026)

### A. Paysage concurrentiel : comment les leaders génèrent et facturent

| Plateforme | Positionnement & Prix (2025–2026) | Offre gratuite | Mécanisme réel de génération / ciblage |
|---|---|---|---|
| **Teal HQ** (`tealhq.com`) | US — Passes sprint : **$13 / 7j**, **$29 / 30j**, **$79 / 90j** | Tracker + versions illimitées, top-5 mots-clés, crédits IA limités | Profil maître cloné par offre ; extension Chrome extrait la JD ; matching NLP + réécriture IA de puces/résumé/LM. |
| **Jobscan** (`jobscan.co`) | US — **$49,95/mois** ou **$89,95/trimestre** | 5 scans/mois | Comparaison lexicale/NLP CV vs JD (hard/soft skills + formatage ATS) puis réécriture IA ciblée. |
| **Rezi** (`rezi.ai`) | US — **$29/mois** ou **$149 à vie** | 1 CV, **3 exports PDF à vie** | Templates 1-colonne ATS stricts + score rubric (*Rezi Score*) + ciblage IA par mots-clés de l'offre. |
| **FlowCV** (`flowcv.com`) | EU/Intl — **~60 €/an** (Pro) | **Gratuit à vie** (1 CV + 1 LM, 50+ templates, PDF sans filigrane) | Éditeur structuré propre ; gratuit = 1 CV maître édité manuellement ; Pro = clonage multi-versions + rédaction IA. |
| **Huntr / Simplify** | US — **$40/mois** (Huntr) / **$39,99/mois** (Simplify+) | Extension autofill ATS Workday/Greenhouse + tracker | Kanban + autofill navigateur gratuit + paquets CV/LM générés par IA (crédits payants). |
| **CVDesignR** (`cvdesignr.com`) | **France** — Gratuit (base) / **~9,99 €/mois** (Premium) | Création/téléchargement PDF de base illimités | Leader visuel français CV + LM assortie ; Premium débloque réécriture IA par section, score ATS et adaptation à l'annonce. |
| **DoYouBuzz** (`doyoubuzz.com`) | **France** — Gratuit (1 CV) / **4,90 €/mois** | 1 CV PDF ou Web | Données structurées → PDF + CV web ; faibles capacités de personnalisation IA par annonce. |
| **HelloWork (HelloCV)** | **France** — **100 % gratuit** candidats | Accès complet (~10 templates ATS) | Modèles statiques propres reliés à la CVthèque HelloWork ; aucune adaptation automatique par offre. |
| **Canva** (`canva.com`) | Intl/FR — Gratuit / **~12 €/mois** Pro | Large catalogue graphique | Canevas visuel libre sans aucune logique ATS ; source majeure de PDF illisibles (boîtes flottantes, SVG, PDF aplati). |
| **Resume.io / Zety / etc.** | Intl/FR — Essai **0,50–2,95 €** → **~29,95 € / 4 sem.** | Export `.TXT` ou 1 modèle basique | Dark patterns d'abonnement récurrent dénoncés sur **SignalConso / DGCCRF** et par le **CEC France**. |

### B. Écosystème Open-Source GitHub (2025–2026)

| Projet OSS | Ordre de grandeur ★ (non vérifié temps réel API) | Moteur PDF & Stack | Leçon d'architecture clé |
|---|---|---|---|
| **Reactive Resume** (`reactive-resume/reactive-resume`) | ~36k–46k★ | React/TypeScript + Postgres + **Gotenberg (Chrome headless)** | JSON portable + v6.x introduit serveur **MCP** et paquets complets CV + LM + réponses formulaires. |
| **RenderCV** (`rendercv/rendercv`) | ~17k–18k★ | Python + Pydantic YAML → **Typst** (`rendercv-typst`) | **Référence design Typst** (v2.x a quitté LaTeX pour Typst) : 0 LLM intégré, données 100 % déterministes + *skill* agent externe (`rendercv-skill`). |
| **Resume-Matcher** (`srbhr/Resume-Matcher`) | ~28k–29k★ | Python **FastAPI** + Next.js + SQLite | Vérification déterministe de parsabilité ATS (sans LLM) + réécriture multi-LLM (incl. Ollama) avec boucle d'autocritique factuelle + serveur MCP. |
| **Career-Ops** (`career-ops-hq/career-ops`) | ~70k–86k★ | Node/Playwright + Chromium PDF + CLIs agents | `cv.md` maître + **script déterministe `verify-cv-facts.mjs`** empêchant l'invention de métriques. |
| **AIHawk** (`Jobs_Applier_AI_Agent`) | ~20k+★ (2024) | Bot Selenium/Playwright + LLM | **Contre-exemple** : l'envoi massif automatisé a provoqué blocages anti-bot LinkedIn et rejet massif du « spam IA ». |

### C. Trou dans le marché français (et choc 2025–2026 de l'alternance)

- **Choc budgétaire sur l'alternance (`[Sources officielles DARES & Légifrance]`)** : après le pic historique de **~889 400–890 000** nouveaux contrats en 2024, **2025 a reculé d'environ 5 % (~846 700)**. Le **Décret n° 2026-168 du 6 mars 2026** (après le Décret n° 2025-174 du 22 fév. 2025) réduit fortement l'aide 1re année pour le supérieur :
  - **PME (< 250 sal.)** : **5 000 €** (CAP/Bac), **4 500 €** (Bac+2), **2 000 €** (Bac+3/Bac+5).
  - **Entreprises ≥ 250 sal.** : **2 000 €** (CAP/Bac), **1 500 €** (Bac+2), **750 €** (Bac+3/Bac+5).
  - *Conséquence recruteur* : pour un Bac+3 à Bac+5, l'employeur exige une **opérationnalité et des preuves concrètes beaucoup plus tôt**, rendant les dossiers génériques inefficaces.
- **Angle mort des outils existants** : aucun outil US (Teal, Rezi, Jobscan, Simplify) ne gère nativement les champs français clés (*rythme d'alternance*, *apprentissage vs pro / OPCO*, *dates de convention de stage*, *créneaux horaires de job étudiant*, *1 page stricte*), tandis que les outils FR (HelloCV, CVDesignR, Canva) n'ont pas de pipeline local anti-hallucination relié aux offres.

---

## 3. Science empirique du recrutement, des ATS et de la rédaction CV / LM

### A. Ce qui augmente objectivement les rappels (et ce qui les détruit)

1. **Clarté et zéro faute d'orthographe** :
   - `[Étude empirique RCT — Wiles, Munyikwa & Horton, NBER WP #30886 / Management Science, n ≈ 480 900]` : une aide rédactionnelle **non générative** (orthographe, grammaire, lisibilité) augmente les embauches de **+8 %** sans dégrader la satisfaction employeur.
   - `[Expérimentation contrôlée France — Martin-Lacroux, Univ. Toulon/Grenoble, n = 536 recruteurs]` : les fautes d'orthographe sur CV/LM **divisent par 3** les chances d'être rappelé.
2. **Hiérarchie visuelle pour le scan de 7,4 secondes** :
   - `[Étude oculométrique — TheLadders 2018]` : le premier tri dure **7,4 secondes** en **F-pattern** centré sur 6 ancres (*Nom, Poste/Entreprise récents, Dates, Poste/Entreprise précédents, Dates, Formation*). Tout mur de texte ou colonne confuse échoue.
3. **Personnalisation et preuves chiffrées** :
   - `[Expérimentation terrain — ResumeGo, n = 7 287 candidatures US]` : une lettre de motivation ciblée obtient **16,4 %** de rappels contre **12,5 %** pour une lettre générique et **10,7 %** sans lettre (**+53 %** vs aucune lettre).
   - `[Analyse observationnelle — Cultivated Culture / ResyMatch, n > 125 000 CV]` : **36 % des CV** ne contiennent **aucune métrique chiffrée** ; l'adéquation moyenne aux mots-clés de l'offre n'est que de **51 %**.
   - **Nuance page unique France** : si ResumeGo note une préférence US pour 2 pages, le consensus recruteur français reste **1 page A4 stricte** pour Stage, Alternance et Job étudiant.
4. **Effet d'équilibre IA (*Signal Collapse*)** :
   - `[Études empiriques — Cui et al. / Cowgill et al., Management Science]` : quand l'IA rend la prose soignée gratuite, la valeur de signal de la lettre chute et les recruteurs reportent leur confiance sur les **signaux vérifiables** (projets réels, chiffres, historique, cohérence).

### B. La réalité des ATS et de la Lettre de motivation en France (2025–2026)

- **Mythe débunké des « 75 % rejetés par un robot » (`[Enquête HelloWork 17e éd., été 2026 — n = 2 532 candidats & 695 recruteurs]`)** :
  - **61,8 % des candidats** pensent être écartés par une machine, mais **seuls 8,5 % des recruteurs français** utilisent l'IA pour le pré-tri des CV (alors que **93,1 %** l'utilisent pour rédiger des offres ou préparer les entretiens).
  - Les seuls rejets automatiques massifs viennent des **questions éliminatoires** (*localisation, permis/mobilité, niveau d'études, éligibilité contrat, disponibilités*) et de l'**illisibilité ATS** (CV Canva/colonnes illisibles devenant introuvables dans les recherches booléennes).
- **Comportement des ATS présents en France (`[Docs éditeurs & audits]`)** :
  - **Workday / Oracle Taleo** : très sensibles aux titres de sections standards, dates simples et structure **1 colonne linéaire**.
  - **SmartRecruiters / Flatchr / Taleez / Welcome AI (WTTJ)** : parsing NLP (Textkernel/Sovren/maison) + score de matching pour **trier la file** (sans auto-rejet natif par défaut), plus recherche booléenne en CVthèque → combiner **mots-clés exacts de l'offre + acronymes développés**.
  - **France Travail (ROME 4.0)** : indexation normée par compétences (*savoir-faire, savoirs, savoir-être*).
- **Lecture de la LM en France** :
  - Selon HelloWork (2025), **56 %** des recruteurs ne la jugent pas décisive au premier tri global ; selon **APEC / WTTJ / Cadremploi**, **50 % à ~80 %** la consultent **en second temps** précisément pour les **juniors, stages, alternances (peu de vécu CV) et PME**.
  - **Optimal** : **150–300 mots** (½ à ¾ de page max, 3 blocs *Vous / Moi / Nous*) pour Stage/Alternance ; **4–8 lignes factuelles** (créneaux, trajet, disponibilité) pour Job étudiant.

### C. Attentes spécifiques par filière française

| Filière | Ce que le recruteur scanne en 7 secondes | Format optimal CV & LM |
|---|---|---|
| **Stage** | Niveau/école, **dates exactes & durée (conventionnable)**, projets concrets & outils maîtrisés, potentiel d'apprentissage. | CV **1 page** centré Projets + Compétences ; LM courte (~200–250 mots) reliant le programme de formation à la mission. |
| **Alternance** | **Rythme exact** (`3 sem./1 sem.`, `3j/2j`), **durée (12–24 mois)**, **contrat (apprentissage/pro)**, preuves d'autonomie et ROI rapide (post Décret 2026-168). | CV **1 page** avec bloc *Rythme · Durée · Début* en tête + résultats chiffrés ; LM ciblée fortement recommandée. |
| **Job étudiant** | **Créneaux disponibles (week-ends, soirs, vacances, nb h/sem.)**, **proximité / permis**, fiabilité et réactivité. | CV **1 page** avec encadré **Disponibilités** clair ; note brève factuelle (pas de dissertation littéraire). |

### D. Backlash IA & Empreintes linguistiques à bannir

- `[Enquêtes 2024–2026 — HelloWork 2026, Greenhouse 2025/2026, Resume Genius, Resume.io]` : **2 recruteurs français sur 3** notent que les candidatures se ressemblent ; **~70 %** des lettres sont jugées génériques ; **62 %** des employeurs rejettent les dossiers IA non personnalisés, tandis que **90 %** (Greenhouse) craignent parfois de rejeter un bon profil à cause d'un style trop « lisse ». Les détecteurs automatiques d'IA ne sont pas fiables (`[Liang et al., Stanford 2023]` : >60 % de faux positifs sur non-natifs).
- **Empreintes IA typiques en français à interdire (`[APEC / HelloWork / Robert Walters / Randstad]` + `[Kobak et al., Science Advances 2024/2025]` sur les marqueurs lexicaux LLM)** :
  - Ouvertures : *« C'est avec un vif intérêt… »*, *« Vivement intéressé(e) par votre entreprise, leader dans son domaine… »*, *« Actuellement étudiant(e) en… votre offre a retenu toute mon attention… »*.
  - Creux : *« Fort(e) d'une solide expérience »*, *« mettre mes compétences au service de votre développement »*, *« relever un défi stimulant »*, *« candidat(e) dynamique, rigoureux(se) et force de proposition »*.
  - Clôtures / connecteurs scolaires : *« En effet… De plus… Par ailleurs… »*, *« pour vous exposer de vive voix mes motivations »*.
- **Test décisif (Randstad)** : si l'on masque le nom de l'entreprise et l'intitulé de l'offre et que le paragraphe reste interchangeable, la lettre sera perçue comme du *AI slop*.

---

## 4. Comparatif technique & Red-Team des 4 architectures IA / Python

### A. Matrice comparative neutre

| Critère | **Option A** (100 % Déterministe Python) | **Option B** (IA Master 1-fois/filière + Swap mots-clés Python) | **Option C** (Profil maître + IA JSON contraint par offre + Vérifieur Python) | **Option D** (LLM libre par offre) |
|---|---|---|---|---|
| **Risque d'hallucination** | **0 %** | **Faible–Moyen** (mensonge par combinaison) | **Très faible** (si vérifié par `source_id`) | **Élevé** |
| **Qualité français (Stage/Alt.)** | Robotique / « texte à trous » | **Cassée si swap lexical** (élisions, genre, prépositions) ; figée sinon | **Élevée** (sous contraintes anti-clichés) | Fluide mais très « cliché IA » |
| **Qualité Job étudiant** | **Très adaptée** (sobre, factuel) | Bonne | Sur-ingénierie contre-productive | Inadaptée (trop corporate) |
| **Résilience hors-ligne / latence** | **< 100 ms**, 100 % offline | **< 100 ms** après init | 1,5–6 s/offre (avec repli Tier 0) | 5–15 s, échoue offline |
| **Coût / 100 dossiers** | **0,00 $** | **~0,01 $** (une fois) | **0,00 $** (free) à **0,06–0,09 $** (ZDR) | 0,09–1,95 $+ |

### B. Pourquoi l'Option B (« IA générique + remplacement Python ») casse en français — et ce qu'on doit en garder

1. **Pièges grammaticaux du français** : un remplacement naïf sur prose figée détruit élisions (`de IA` vs `d'IA`, `à le` vs `au`), accords (`un mission réalisé`), et prépositions (*en Python* vs *avec Docker* vs *chez Airbus* vs *à l'INRIA*).
2. **Contamination croisée** : injecter un mot-clé de l'offre issu de la liste globale de compétences dans une phrase liée à une ancienne mission crée une fausse affirmation en entretien.
3. **Effondrement sur la LM Stage/Alternance** : 1 lettre maître par filière reste structurellement aveugle au besoin précis de l'entreprise (taux de rejet ~62 % si perçue générique).
4. **Ce qu'il faut *absolument* garder d'Option B** : le **polissage IA 1-fois du profil maître** (transformer les notes brutes du candidat en puces factuelles orientées résultats, approuvées par diff humain une seule fois) et la **sélection modulaire par Python** (sans modifier les phrases à la volée).

### C. Les 5 pièges critiques d'Option C découverts par le Red-Team (et leurs parades)

1. **Illusion de « Zéro-PII » + entraînement sur tiers gratuits** : retirer nom/email ne rend pas un CV anonyme au sens RGPD (`école + entreprise + année + ville` suffit à ré-identifier). Or Google AI Studio Free / Mistral Free / certains routes `:free` peuvent journaliser ou entraîner sur les prompts.
   - *Parade* : **pseudonymisation des quasi-identifiants** (`[ECOLE_1]`, `[ENT_1]`, `[VILLE_1]`) avant tout appel externe + distinction explicite dans l'UI entre API payante **Zero-Data-Retention (~0,07 $/100 dossiers)** et tiers gratuit avec opt-in.
2. **Contamination croisée & inflation d'autonomie** : une *allowlist* globale laisse l'LLM attribuer `Kubernetes` (d'un projet perso) à un ancien stage, ou transformer *"en équipe de 4, -30 %"* en *"réduit de 30 % en autonomie"* sans aucun mot de séniorité banni.
   - *Parade* : chaque puce/affirmation cite **1 `source_id` exact** et n'est vérifiée **que** contre le sous-ensemble de mots-clés et nombres de cet item précis + champs **dates/diplômes/entreprises injectés 100 % par Python**.
3. **Fragmentation des `json_schema` stricts & repli en cascade (« Limp-Mode Ferrari »)** : `strict: true` (Tam et al., EMNLP 2024, *Let Me Speak Freely?*) et les petits modèles gratuits ratent parfois le JSON ou déclenchent un faux positif numérique (*"6 mois"* vs *"six mois"*). Tout rejeter d'un bloc ramène 30–50 % des dossiers en texte robotique Option A.
   - *Parade* : parsing Pydantic tolérant (nettoyage Markdown, champs optionnels `T | null`) + **repli granulaire champ par champ** (si seule l'accroche échoue, on garde la lettre validée).
4. **Injection de prompt indirecte via `<offre>`** : les offres scrapées sont non fiables ; échapper uniquement `<` et `>` ne bloque pas les instructions en texte brut dans le corps de la lettre.
   - *Parade* : extraire d'abord côté Python ≤ 900 caractères de puces factuelles assainies + vérifier en sortie l'absence d'URL/email/injonctions hors contexte.
5. **Réécriture intégrale du CV inutile** : réécrire toutes les puces du CV par offre augmente le risque d'hallucination et casse l'historique d'entretien. L'IA par offre ne doit générer que **l'accroche CV (1–2 lignes) + le corps de Lettre court**.

### D. Coûts réels BYOK (2025–2026) & Viabilité IA locale CPU

Base de calcul vérifiée : **100 dossiers** × (**2 500 tokens entrée + 800 tokens sortie**) = 0,25 M in + 0,08 M out *(doubler si CV et LM sont deux appels séparés)*.

| Fournisseur / Modèle | Prix $/1M (In / Out) | **Coût / 100 dossiers** | Quota gratuit | `json_schema` strict | Français & Confidentialité |
|---|---|---|---|---|---|
| **Mistral Small 4** (`mistral.ai`) | `$0.15` / `$0.60` *(+10 % EU)* | **`0,086 $`** (~0,08 €) | Free Mode : **0 $** (~1 RPS, cap dynamique) | Oui (natif) | **Excellent français** ; hébergement EU possible (`api.eu.mistral.ai`) |
| **Mistral Large 4** | `$0.70` / `$2.10` | `0,343 $` | PAYG requis | Oui (natif) | Top FR ; surdimensionné pour extraction |
| **Gemini 2.5 Flash-Lite** (`ai.google.dev`) | `$0.10` / `$0.40` | **`0,057 $`** (~0,05 €) | AI Studio Free : **0 $** (~10 RPM / ~250 RPD) | Oui (`response_schema`) | Très bon — **attention : Free Tier autorise entraînement Google** (Paid = non) |
| **OpenAI `gpt-4o-mini` / `4.1-nano`** | `$0.15/$0.60` · `$0.10/$0.40` | **`0,086 $`** · **`0,057 $`** | Aucun | Oui (`strict: true`) | Très fiable sur JSON ; léger style générique sur `nano` |
| **Anthropic Claude Haiku 5.5 / Sonnet 5.5** | `$0.10/$0.50` · `$2/$10` | **`0,065 $`** · `1,30 $` | Aucun | Oui (CFG natif) | Haiku 5.5 très bon ; Sonnet référence rédactionnelle mais 20× plus cher |
| **Groq (`llama-3.3-70b` / Llama 4)** | `$0.59` / `$0.79` | `0,211 $` | **0 $** : 30 RPM, **100K TPD** (~30 dossiers/j) | Sur modèles récents | Rapide mais français parfois anglicisé ; éviter limites 100K TPD en batch |
| **OpenRouter (`:free` / payant)** | Pass-through (+5,5 % frais crédit) | **0,00 $ (`:free`)** | 20 RPM, 50 RPD (<10 $) ou 1 000 RPD | Dépend du routeur | Pratique en endpoint unique ; attention rétention des routes gratuites |

**Verdict Ollama local sur Intel i7-8550U (7,6 Go RAM, sans GPU) — NON VIABLE en moteur principal** :
- La génération CPU est limitée par la bande passante mémoire DDR4 et le TDP 15 W :
  - **3B `Q4_K_M`** (~2,2–2,8 Go RAM) : ~4–9 tok/s → **2,5 à 5 minutes** par dossier + français d'entreprise faible et JSON peu fiable.
  - **7B–8B `Q4_K_M`** (~5,5–6,5 Go RAM) : ~2–4,5 tok/s → **5,5 à 11+ minutes** par dossier + risque élevé de *swap* avec Linux + navigateur + FastAPI sur 7,6 Go RAM.

---

## 5. Moteur PDF & Design CV niveau pro (Typst vs alternatives)

### A. Pourquoi Typst surclasse WeasyPrint, Playwright et LaTeX sur cet hôte

| Critère | **Typst (`typst` 0.14.x)** | **WeasyPrint v63+** | **Playwright / Chromium** | **LaTeX** | **DOCX + LibreOffice** |
|---|---|---|---|---|---|
| **Empreinte RAM / CPU** | **10–50 Mo**, **< 50 ms**, zéro démon | 50–200 Mo, 200–800 ms | 150–400 Mo+, binaire 300–500 Mo | 300 Mo–4 Go TeX Live, 1,5–3 s | 150–300 Mo (LibreOffice) |
| **Plafond visuel** | **Très élevé** (micro-typo, grilles exactes, kerning) | Élevé (CSS Paged Media) | Web élevé, print inférieur | Très élevé, fragile à styler | Faible–Moyen |
| **Fidélité ATS PDF** | **Excellente (v0.14 `krilla`)** : Tagged PDF par défaut, PDF/UA-1, `#pdf.artifact`, `ligatures: false` | Bonne, mais Flexbox/Grid peut casser l'ordre du flux | Moyenne (spans fragmentés, colonnes mélangées) | Fragile sans `cmap`/`glyphtounicode` | `.docx` natif excellent ; PDF LibreOffice instable |

### B. Paramètres exacts d'un CV « niveau agence » 100 % ATS-compatible

Synthèse convergée de **TheLadders 7,4 s**, **Butterick (*Practical Typography*)**, **`r/EngineeringResumes`**, et **`RenderCV v2.x`** :
1. **Proportions A4 1-page** : **30 % à 40 % d'espace blanc** ; marges **14–18 mm** ; largeur de ligne **65–90 caractères**.
2. **Échelle typographique (4 niveaux nets)** :
   - Nom : **18–22 pt** gras ; Titre cible (critique FR : *Stage/Alternance + Rythme + Dates*) : **10,5–11,5 pt** ; Titres de sections : **10,5–11,5 pt** gras majuscules/petites capitales + `tracking: 0.06em` + filet vectoriel `0.6pt` (`#pdf.artifact`) ; Corps : **9,5–10,5 pt** (`leading: 0.55–0.65em` en Typst = inter-lignes réel) ; Métadonnées : **8,5–9,5 pt** gris ardoise (`#4B5563`) en `number-width: "tabular"`.
3. **Discipline chromatique 90 / 8 / 2** : 90 % quasi-noir (`#111827`), 8 % ardoise, **2 % une seule couleur sobre** (bleu marine `#0F3D6E` ou bordeaux ou vert forêt) sur le nom/filets uniquement — zéro barre de progression, zéro jauge, zéro icône PUA dans les coordonnées.
4. **Règle d'extraction ATS (`Typst >= 0.14`)** : activer `#set text(ligatures: false, number-width: "tabular")`, aligner les dates via `#h(1fr)` (ou `#grid` 1 seule ligne sans imbrication), marquer les filets et bordures en `#pdf.artifact`, et conserver **un même modèle JSON** compilable au choix vers :
   - **`ats-executive` (défaut grands groupes/Workday/Taleo)** : 1 colonne strictement linéaire.
   - **`pme-moderne` (optionnel envoi direct PME / Job étudiant)** : en-tête teinté très léger + colonnes ordonnées proprement en code source.

---

## 6. Architecture cible recommandée pour `career-copilot-fr` (Plan v5.5)

```text
[Profil Maître JSON] ──(Optionnel: Polish 1-fois HITL par IA ou Pont Copier-Coller 0-API)──► [Blocs modulaires approuvés (source_id)]
                                                                                                   │
   ┌───────────────────────────────────────────────────────────────────────────────────────────────┴───────────────────────────────┐
   ▼ (Filière = Job étudiant OU DISABLE_AI=1 OU échec API)                                                                         ▼ (Filière = Stage/Alternance + BYOK Opt-In)
[Tier 0 : 100 % Déterministe Python]                                                                                     [Pare-feu Offre (≤900 car.) + Pseudonymiseur Quasi-PII]
 • Classement & sélection des expériences/projets/puces                                                                            │
 • Encadré Disponibilités + message court 5-8 lignes                                                                              ▼
                                                                                                                         [Appel BYOK JSON (Mistral Small 4 / Flash-Lite / Haiku / 4o-mini)]
                                                                                                                          • 1 titre + accroche CV (≤160 car.)
                                                                                                                          • 1 corps LM (200-260 mots) avec source_id PAR bloc
                                                                                                                                   │
                                                                                                                                   ▼
                                                                                                                         [Vérifieur Python Scopé + Anti-Slop FR + Repli par champ]
                                                                                                                          • Nombres & outils vérifiés sur le seul source_id cité
                                                                                                                          • Blocage clichés IA + test spécificité entreprise
                                                                                                                          • Réinjection locale PII + dates/rythme Python
                                                                                                                                   │
   └───────────────────────────────────────────────────────────────┬───────────────────────────────────────────────────────────────┘
                                                                   ▼
                                                     [Typst >=0.14 (Cache SQLite + PDF/UA)]
                                                     • 1 page A4 vérifiée (ats_check.py)
                                                     • Snapshot figé par candidature
```

### Points concrets à implémenter ensuite si validé
1. Mettre à jour `pyproject.toml` vers **`typst>=0.14.0`** pour bénéficier de `#pdf.artifact` et du PDF balisé natif (`krilla`) dans les templates `.typ` + `ligatures: false`.
2. Ajouter un **Pont Copier-Coller Zéro-API** dans l'UI (en 1 clic : copie un prompt déjà pseudonymisé pour ChatGPT/Le Chat gratuit de l'utilisateur et importe son JSON validé) **+** des **préréglages BYOK en 1 clic** (Mistral EU / Gemini / Groq / OpenRouter / Anthropic / OpenAI) avec badge clair de rétention des données (ZDR payant vs entraînement gratuit).
3. Implémenter l'**Assistant de polissage 1-fois du profil** (transforme les faits/puces bruts en formulations chiffrées validées par diff humain, avec `source_id` et tags scopés).
4. Remplacer `polish_letter_draft()` par le **générateur Scoped-C Stage/Alternance** (accroche CV + corps LM 200–260 mots + vérifieur scopé + cache SQLite par hash profil/offre + repli champ par champ), tout en gardant **Job étudiant** sur la voie rapide factuelle Tier 0.

---

## 7. Risques, inconnues explicites & conditions de révision

- **Inconnues vérifiées** :
  1. Les pondérations propriétaires exactes des algorithmes Workday / Welcome AI / Flatchr / Taleez ne sont pas publiques.
  2. Les seuils dynamiques exacts des quotas gratuits Mistral Free Mode / AI Studio changent selon les comptes ; la compatibilité `json_schema` strict varie selon les routeurs OpenRouter `:free`.
  3. Aucune expérimentation aléatoire contrôlée (RCT) française dédiée spécifiquement à l'A/B testing *Stage vs Alternance* n'a été publiée (hors orthographe Martin-Lacroux et enquêtes déclaratives HelloWork/APEC).
  4. Le taux réel de faux positifs du vérifieur numérique/lexical français sur **Mistral Small 4** vs **Haiku 5.5** devra être mesuré empiriquement sur notre persona fictif `Alex Martin` (10–20 offres réelles anonymisées).
- **Ce qui invaliderait ce choix d'architecture** :
  - Si > 85 % des utilisateurs OSS n'entrent jamais de clé API → prioriser le **Pont Copier-Coller + éditeur guidé de blocs preuves** plutôt que les appels API intégrés.
  - Si le pré-tri automatisé par ATS en France passait de 8,5 % à > 35 % → ajouter le ré-anglage lexical scopé sur les puces du CV (toujours via `source_id`).

---

## 8. Sources principales vérifiées (consulté le 2026-12-02)

- **Marché & Produits** : `tealhq.com/pricing`, `jobscan.co/pricing`, `rezi.ai/pricing`, `kickresume.com/en/pricing/`, `enhancv.com/pricing/`, `resume.io/pricing`, `flowcv.com/pricing`, `huntr.co/pricing`, `simplify.jobs/pricing`, `cvdesignr.com`, `doyoubuzz.com`, `hellowork.com`, `welcometothejungle.com`, `europe-consommateurs.eu`, `signal.conso.gouv.fr`
- **Projets OSS** : `github.com/reactive-resume/reactive-resume`, `github.com/rendercv/rendercv` (`docs.rendercv.com`), `github.com/srbhr/Resume-Matcher`, `github.com/career-ops-hq/career-ops`, `github.com/xitanggg/open-resume`, `github.com/speedyapply/JobSpy`, `github.com/feder-cr/Jobs_Applier_AI_Agent`
- **Réglementation Alternance & DARES France** : `dares.travail-emploi.gouv.fr`, `travail-emploi.gouv.fr`, `legifrance.gouv.fr` (Décret n° 2025-174 & Décret n° 2026-168), `service-public.gouv.fr`
- **Études empiriques & Enquêtes recrutement** : Wiles, Munyikwa & Horton (`NBER WP #30886`), Cui et al. / Cowgill et al. (*Management Science*), Kobak et al. (*Science Advances* 2024/2025), Liang et al. (*Patterns* 2023), Martin-Lacroux (`hal.science`), `hellowork-group.com` (17e éd. 2026), `apec.fr`, `cadremploi.fr`, `robertwalters.fr`, `randstad.fr`, `theladders.com`, `resumego.net`, `resumegenius.com`, `greenhouse.com`, `cultivatedculture.com`, `francetravail.org` (ROME 4.0)
- **Tarifs API & Documentation technique** : `mistral.ai/pricing`, `docs.mistral.ai`, `ai.google.dev/gemini-api/docs/pricing`, `ai.google.dev/gemini-api/terms`, `groq.com/pricing`, `openai.com/api/pricing/`, `anthropic.com/pricing`, `api-docs.deepseek.com`, `openrouter.ai/docs`, Tam et al. (EMNLP 2024, `arxiv.org/abs/2408.02442`)
- **Moteurs PDF & Typographie** : `github.com/typst/typst/releases`, `typst.app/docs`, `pypi.org/project/typst/`, `doc.courtbouillon.org/weasyprint/`, `practicaltypography.com/resumes.html`, `typst.app/universe` (`brilliant-cv`, `basic-resume`, `imprecv`, `chicv`, `moderner-cv`)
