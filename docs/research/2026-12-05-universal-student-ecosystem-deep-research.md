# Deep Research — Transformer Career Copilot FR en copilote universel pour tous les étudiants en France (Stages, Alternances & Jobs Étudiants)

**Date :** 5 décembre 2026  
**Périmètre :** Étude complète de l'écosystème étudiant français (toutes filières, toutes régions, 2025–2026), sources légales d'offres et APIs, taxonomie universelle (ROME 4.0 / RNCP / ESCO), parsing CV, distribution/packaging, cadre juridique FR/UE et plan d'évolution concret pour `career-copilot-fr v6.0.0`.

---

## 1. TL;DR — Verdict stratégique sans complaisance

1. **Plus de 90 % des 3,05 millions d'étudiants français sont hors informatique**, mais `career-copilot-fr v6.0.0` reste architecturalement un outil de *power-user tech* (installation CLI `uvx`, 5 presets figés, 27 portails ATS majoritairement tech/Paris, filtres job étudiant calqués sur les goûts du fondateur, extension limitée à 6 ATS anglo-saxons, prompts/gardes-fous IA câblés IT).
2. **Ne tentez pas de battre Indeed / HelloWork / 1jeune1solution en tant qu'agrégateur d'offres pur.** En 2025–2026, l'accès libre à l'API *Offres d'emploi* de `francetravail.io` est **suspendu** (demande partenaire manuelle obligatoire), l'API *La Bonne Alternance* (`job/v1`) est **strictement non lucrative** (interdite en SaaS payant), *1jeune1solution* et *Jobaviz (CROUS)* n'ont **aucune API publique**, *Indeed* a fermé son API publique, et **>70 % des grands employeurs non-IT** (Carrefour, Decathlon, SNCF, EDF, Sanofi, BNP, L'Oréal, Vinci, AP-HP) sont derrière des portails fermés (Workday, Talentsoft, SuccessFactors, Avature). Tout scraper finit cassé ou attaqué (modèle *JobSpy* / *AIHawk*).
3. **Le seul positionnement universel gagnant est le « Centre de Commande & Bouclier Candidat »** (le pendant français, ouvert et *privacy-first* de **Teal + Huntr + Simplify + Anti-Arnaque CFA + Prospection PME/EI**) :
   - **Sources légales en 4 couches** (Open Data public 101 départements DGAFP CSP CSV + PASS RSS + API Engagement + ATS directs sectoriels + LBA en mode gratuit/non lucratif + **capture 1-clic universelle** sur les sites que l'étudiant visite déjà + prospection cachée SIRENE incluant les EI/professions libérales/commerces).
   - **Fin des 5 presets figés → Moteur taxonomique universel offline ROME 4.0 (1 584 métiers, 14 000+ appellations) + RNCP (diplômes → ROME) + ESCO v1.2.1 FR (13 939 compétences) sur SQLite FTS5** : 0 Mo de PyTorch, `< 50 ms`, 100 % explicable (XAI), compatible toutes filières (Droit, Santé, Hôtellerie, Lettres, BTS, Commerce, Industrie, IT) et natif Windows x64/ARM64.
   - **Fonctionnalités « bouclier étudiant FR 2026 » introuvables ailleurs** : détecteur de **fausses offres d'alternance (écoles/CFA miroirs)**, contrôle légal **stage 4,50 €/h (>308h) et plafond 924h**, calcul exact des **aides apprentissage Décret 2026-168 + reste à charge CFA 750 € (Décret 2025-585)**, **compteur 964h/an** et règles **bourse CROUS** pour les jobs étudiants.
4. **Résoudre le mur de distribution (zéro terminal, zéro clé API utilisateur, zéro taxe de signature OS)** : abandonner l'idée qu'un étudiant de L2 Droit ou d'IFSI lancera `uvx` ou signera un exécutable non certifié bloqué par SmartScreen/Defender (`200–400 €/an` de certificats Apple/Windows). L'architecture gagnante à ~0–5 €/mois est une **PWA 100 % locale dans le navigateur (IndexedDB + Web Share Target mobile + export JSON, zéro PII côté serveur)** adossée à un **micro-proxy de cache anonyme UE (Cloudflare Workers ~5 $/mois ou Hetzner CX23 ~6 €/mois)** + une **extension compagnon desktop** multi-portails français (HelloWork, WTTJ, JobTeaser, Indeed, LinkedIn, 1jeune1solution, France Travail, Workday, Talentsoft, Flatchr, Taleez).

---

## 2. Contexte, contraintes & audit des 8 failles actuelles (`v6.0.0`)

### Contraintes héritées du projet
- **Dépôt** : `career-copilot-fr v6.0.0` (Python ≥ 3.12, FastAPI, SQLite WAL/FTS5, Typst ≥ 0.14, React 19/Vite/Tailwind, 34 969 communes FR offline, extension MV3 Chrome/Firefox).
- **Principes non négociables** : *zero-PII* serveur, contrôle humain strict (HITL, zéro auto-apply/spam), coût d'infrastructure proche de **0 €**, conformité légale stricte (zéro scraping illicite), licence **AGPL-3.0-or-later** + option double licence commerciale (`CLA.md`).

### Les 8 failles structurelles empêchant aujourd'hui l'universalité (vérifiées dans le code)
| # | Faille vérifiée dans `C:\career-copilot-fr` | Impact concret sur un étudiant hors IT (ex. L2 Droit à Brest, IFSI à Marseille, BTS Hôtellerie à Tours) |
|---|---|---|
| **1** | **Verrou rigide sur 5 presets** (`presets.json`, `profile/validation.py:364-366`, `OnboardingWizard.tsx:121-125`) | Impossible de sauvegarder un profil sans choisir un faux domaine ; `stage_candidate_ok` et `engine.py` rejettent ou plafonnent ensuite les vraies offres du domaine. |
| **2** | **Désert d'offres sans clés API hors Paris/Tech** (`catalog.py:126-175`, `csp.py:34-54` limité à **19 départements** + famille IT `3522`, `ats_boards.py` = 27 entreprises surtout tech/Paris) | Brest (29) et Tours (37) absents de `csp.py` ; 0 offre au 1er scan hors grandes métropoles tech. |
| **3** | **Moteur Job étudiant sur-contraint par l'historique perso** (`job_constants.py:5-238` exclut `babysitting`, `soutien scolaire`, `aide-soignant`, `CHU`, `EHPAD`, `pharmacie`, `cuisinier`, `boulanger`, `mairie`, `BTS`, `juriste` ; `JOB_MUST` contient `ory4` ; `francetravail.py:224` force 3 requêtes retail) | Un étudiant IFSI (job ASH/aide-soignant), Lettres (soutien scolaire/garde d'enfants) ou Hôtellerie est rejeté d'office. |
| **4** | **Parser CV aveugle hors 5 presets & cassé sur Canva** (`cv_parser.py:22-31, 115-200`, `cv_vault_pdf.py:85, 130-141`) | Ignore L1/CAP/Bac Pro/IFSI/PASS-LAS ; si 0 skill preset détecté, ne pré-remplit même pas nom/email/ville ; `pypdf` mélange les CV 2 colonnes Canva et échoue en silence sur PDF aplatis. |
| **5** | **Champs libres & ROMEO coupés du frontend** (`profile/model.py:149-154`, `romeo.py`) | `custom_stage_titles`, `custom_stage_queries`, `experiences`, `projects`, `educations` existent en backend mais ont **0 champ UI** ; `POST /api/v1/romeo/predict` n'est jamais appelé par le frontend ni par la collecte d'offres. |
| **6** | **Prospection SIRENE amputée des EI & monoterritoire** (`sirene.py:148-158`, `discovery_service.py:147-148`) | Exclut tous les Entrepreneurs Individuels (`1xxx` : avocats, pharmacies, infirmiers/kinés, petits hôtels/restaurants, artisans) et filtre sur 1 seul code postal de commune au lieu du bassin d'emploi. |
| **7** | **Biais IT résiduel dans l'IA & l'entretien** (`ai/bridge.py:34-39`, `ai/skill_guard.py:8-67`, `interview/questions_domain.py:155-163`) | Exemple contrastif Linux/Ansible/12 VM Debian envoyé à tous les prompts ; `skill_guard.py` ne vérifie que 58 termes IT ; repli entretien IT/Cyber. |
| **8** | **Mur de distribution CLI + Extension tech uniquement** (`pyproject.toml`, `extension/content.js`, `background.js`) | Exige `uvx`/Python + collage manuel d'un token Bearer ; auto-détection limitée à 6 ATS tech (absente de HelloWork, WTTJ, JobTeaser, Indeed, France Travail, 1jeune1solution, Workday, Talentsoft, Flatchr, Taleez) ; aucun créateur de CV. |

---

## 3. Réalité de l'écosystème étudiant français (2025–2026)

### A. Démographie : l'informatique est une niche (< 10 %) *(Vérifié — MESR-SIES, DARES, DREES, OVE, INSEE)*
- **Effectifs totaux 2025–2026 (MESR-SIES)** : **3 049 600 étudiants** (+1,1 % sur un an ; **3 012 800** en 2024–2025), dont **25,8 %** dans le privé (première baisse du privé depuis 2014 : -1,7 %).
- **Répartition par grande filière** :
  - **Universités** : **1 672 900** (55 % du total, dont **150 000 en IUT/BUT**). Répartition disciplinaire universitaire (SIES 2024–2025) : **ALLSHS 30,6 %**, **Sciences & Tech 23,4 %**, **Santé 14,9 %**, **Droit/Sciences Po 13,7 %**, **Éco-Gestion/AES 13,6 %**, **STAPS 3,6 %**.
  - **STS / BTS et assimilés** : **~405 200** (2024–2025 ; en 2025–2026 l'apprentissage en STS recule de **-8,2 %**).
  - **Écoles de commerce / gestion / vente** : **~258 000** (>400 écoles).
  - **Paramédical & Social (DREES/SIES)** : **~180 700** (paramédical) + **~55 900** (social).
  - **Formations d'ingénieurs** : **158 600** en cycle ingénieur, dont seulement **10,9 % (~17 300)** en informatique.
  - **CPGE** : **~87 100**.
- **Volumes annuels des 3 contrats** :
  - **Apprentissage (DARES)** : **889 400** entrées en 2024 → **846 700** en 2025 (**-5 %**) ; **1 017 500** contrats actifs fin 2025 ; **~59 %** dans le supérieur (~658 000 apprentis) ; **~21 450** dans la fonction publique (-11,5 %). **Contrat de pro** : **81 800** entrées en 2025 (-5 % après -25 % en 2024).
  - **Stages (MESR/Céreq/DARES)** : **79 %** des diplômés du supérieur font au moins un stage (**87 %** à Bac+5, **79 %** à Bac+2, **65 %** à Bac+3/4) ; **225 000–300 000** stages longs gratifiés déclarés/an dans le privé (pas de registre national consolidé des stages courts non gratifiés ; repère historique CESE ~1,6 M).
  - **Jobs étudiants (OVE / INSEE)** : **44 %–46 %** des étudiants travaillent durant l'année universitaire (OVE : 27–33 % du budget, jugé « indispensable pour vivre » par **60 %**, impact négatif sur les études pour **19–25 %**) ; **~26 %** hors stages/alternance (INSEE), dont **~146 000** en pur job étudiant temps partiel (commerce, HCR, services).

### B. Règles légales & financières 2025–2026 à intégrer nativement *(Vérifié — Service-Public.fr, Legifrance, URSSAF, BOSS)*
- **Stages (Code de l'éducation L124-1+)** :
  - Gratification minimale obligatoire au-delà de **308 heures** (>2 mois, consécutifs ou non) : **4,35 €/h en 2025** (15 % PHSS 29 €) → **4,50 €/h en 2026** (15 % PHSS 30 €), due dès la 1re heure.
  - Durée maximale : **6 mois / 924 heures** de présence effective par année d'enseignement dans le même organisme.
  - Droits obligatoires (L124-13) : **≥ 50 %** remboursement transports publics / vélo public + accès restaurant d'entreprise ou titres-restaurant aux mêmes conditions que les salariés.
- **Alternance / Apprentissage (Réformes 2025–2026)** :
  - **Aides employeur 1re année (Décret n° 2026-168 du 6 mars 2026, contrats dès le 8 mars 2026)** :
    - PME `< 250 sal.` : **5 000 €** (Niv. 3–4 CAP/Bac), **4 500 €** (Niv. 5 Bac+2), **2 000 €** (Niv. 6–7 Bac+3/Master).
    - Entreprises `≥ 250 sal.` : **2 000 €** (Niv. 3–4), **1 500 €** (Niv. 5), **750 €** (Niv. 6–7).
    - Apprenti RQTH (toutes tailles) : **6 000 €**.
  - **Participation employeur CFA (Décrets n° 2025-585 & 2025-586, dès le 1er juillet 2025)** : reste à charge forfaitaire de **750 €** pour tout contrat ≥ Niveau 6 (Bac+3+), facturé par le CFA après les 45 jours d'essai (**200 €** en cas de reprise après rupture). Conséquence économique majeure : pour une entreprise ≥ 250 sal. recrutant un Bac+3/+5 en 2026, l'aide (750 €) est **intégralement annulée** par le reste à charge (750 €) — les **PME `< 250` conservent un avantage net de 1 250 € à 5 000 €**.
  - **Cotisations apprenti (LFSS 2025 / Décret n° 2025-290, contrats ≥ 1er mars 2025)** : exonération de cotisations salariales et de CSG/CRDS plafonnée à **50 % du SMIC** (contre 79 % / 100 % auparavant).
  - **SMIC 2026** : 1 823,03 € (janv.) → 1 867,02 € (juin) → **1 897,35 € brut / 12,51 €/h** (1er déc. 2026). Barème apprenti : 16–17 ans (27/39/55 %), 18–20 ans (43/51/67 %), 21–25 ans (53/61/78 %), 26+ ans (100 %).
- **Jobs étudiants** :
  - **Étudiants étrangers (VLS-TS / carte étudiant)** et UE : plafond **964 heures/an** (60 % de la durée légale) sans autorisation préalable — **exception** : ressortissants algériens (accord de 1968), autorisation de travail préalable obligatoire.
  - **Bourse CROUS (BCS)** : **cumulable** avec un job étudiant (CDD/CDI/saisonnier/intérim) sous condition stricte d'**assiduité** aux cours/TD/examens ; **incompatible** avec un contrat d'apprentissage/pro, le statut fonctionnaire ou l'inscription France Travail.

### C. Paysage concurrentiel & vraie douleur étudiante en 2025–2026
- **Goulot d'étranglement chiffré** : **69 %** des étudiants jugent la recherche difficile (Seekube/HelloWork), **52 %** envoient **≥ 20 candidatures**, **38–40 %** cherchent **> 3 mois** ; JobTeaser constate **+15 % de candidatures** pour **-2 % d'offres d'alternance** ; HelloWork a subi **-12 % d'offres d'alternance en 2025** ; La Bonne Alternance a vu **+150 % de candidatures** en Q2–Q3 2026.
- **Écosystème fragmenté (18 acteurs, aucun unifié)** : *1jeune1solution* / *France Travail* / *La Bonne Alternance* (~500k utilisateurs/mois, ~389k offres alternance, 0 stage/job) / *Jobaviz (CROUS)* / *PASS* (fonction publique) / *Mon-VIE-VIA* (~11 500 VIE) / *JobTeaser* (>800 écoles, très grands comptes, biais ENT) / *Welcome to the Jungle* (très IDF/tech) / *HelloWork* & *Indeed* (volume massif mais doublons, *ghost jobs*, spam 1-clic) / *LinkedIn* (surchargé) / *StaffMe* (>800k jeunes, micro-entreprise), *Side* (intérim digital Randstad), *Brigad* (HCR/médico-social) / *Studapart* (logement : 2,7 candidats/annonce en juin 2026).
- **Crise vérifiée des « fausses offres d'alternance » (écoles/CFA miroirs)** :
  - **DGCCRF** : sur 170 établissements d'enseignement supérieur privé contrôlés, **> 50 %** présentaient des anomalies (jusqu'à **86 %** en ostéopathie) : 48 % démarchage illégal, 40 % clauses abusives, 21–30 %+ pratiques commerciales trompeuses.
  - **Assemblée nationale** (*Rapport n° 2458*, 10 avril 2024) : documente la captation de leads via annonces miroirs et bascule forcée en cursus initial payant (alors que l'apprentissage est **strictement gratuit** pour l'apprenti).
  - **Cour des comptes (25 novembre 2026)** : dépenses d'apprentissage passées de 5,8 Md€ (2018) à **16,03 Md€ (2024)**, avec **1,5 Md€/an** exposés à la fraude pure et jusqu'à **3 Md€/an** (10–20 %) à la fraude/abus (tuteurs fantômes jusqu'à 20 apprentis pour un plafond légal de 2).
  - **Opportunité produit massive** : aucun outil grand public ne protège l'étudiant en temps réel contre ces pièges.

---

## 4. Matrices comparatives (Sources, Taxonomie, Distribution)

### A. Sources d'offres légales en France (audit CGU/ToS 2025–2026)

| Source | Contrats & Secteurs | Auth & Quotas | Statut commercial / CGU | Verdict d'intégration |
|---|---|---|---|---|
| **DGAFP — Choisir le Service Public (CSV hebdo `data.gouv.fr`) + PASS RSS** | Stage, Alternance · **101 départements**, État + Territoriale + **Hôpitaux/CHU** (Droit, Santé, Social, Lettres, Admin, IT) | 0 clé · Open Data | **Etalab 2.0 (commercial OK)** | **P0 — Indispensable.** Remplace `csp.py` (19 dép. / IT) par la France entière tous métiers. |
| **API Engagement (`api-engagement.beta.gouv.fr`)** | Service Civique & missions indemnisées (SHS, Social, Santé, Culture, Sport) | Clé gratuite · **600 req/min** | Open Data / API publique État | **P1 — Très fort** pour L1–L3 hors tech / césure. |
| **Annuaire Entreprises SIRENE (`recherche-entreprises.api.gouv.fr`)** | Prospection spontanée **tous secteurs + EI** (avocats, pharmacies, commerces, hôtels, PME) | 0 clé · **7 req/s/IP**, 30/ASN | **MIT + Open Data (commercial OK)** | **P0 — À élargir** (inclure EI diffusibles en option + rayon géo + NAF↔ROME). |
| **La Bonne Alternance (`api.apprentissage.beta.gouv.fr` `job/v1`)** | Alternance (389k offres : LBA + FT + HelloWork + Meteojob + Enedis/Engie + marché caché) | Clé API gratuite · ~5–20 req/s (60/min défaut sur search) | **STRICTEMENT NON LUCRATIF** (*usage commercial / facturation candidats interdite* sur `job/v1`) | **P0 en édition 100 % gratuite/OSS** (via proxy cache anonyme). **Interdit dans tout tier payant.** |
| **France Travail Offres v2 + La Bonne Boîte v2 + ROMEO v2** | Alternance, Jobs étudiants, CDD, Marché caché (faible sur stages académiques) | **Accès libre SUSPENDU** sur `francetravail.io` ; convention partenaire manuelle obligatoire (OAuth2, 2–4 req/s) | Pas de sous-licence, cache court uniquement, anti-extraction IA | **P1 — Demande partenaire unique** (ne plus demander de clés dev aux étudiants). |
| **ATS publics sans clé (SmartRecruiters, Teamtailor, Recruitee, Ashby, Greenhouse, Lever, Workable, Personio)** | Grands groupes non-IT vérifiés : **Accor, Veolia, Sodexo, Société Générale, Crédit Agricole IDF, Eurofins, LVMH, Kiabi, Courir, Boulanger, JYSK, Bosch, Alten** | 0 clé (ex. SR : 10 req/s, 8 conc.) | Endpoints carrières publics ; ne pas sur-solliciter (risque ToS sur agrégation massive) | **P1 — Bonus direct propre** (~80–120 entreprises multi-secteurs max), jamais cœur unique. |
| **Grands portails fermés (1jeune1solution, Jobaviz, JobTeaser, WTTJ, HelloWork, Indeed, LinkedIn, Workday, Talentsoft, Avature, SuccessFactors, Flatchr, Taleez)** | **>70 % du volume réel** en stages, jobs locaux et grands comptes (Carrefour, Decathlon, SNCF, EDF, Sanofi, BNP, L'Oréal, Vinci, AP-HP) | Aucune API publique ouverte (ou API retirée/payante) | Scraping **interdit** (CGU + droit *sui generis* BD + Art. 323-1 CP) | **P0 via Capture Utilisateur HITL** (Extension navigateur + Mobile Share Sheet + Import URL/texte). |
| **Agrégateurs tiers (Adzuna, Jooble, Careerjet)** | Multi-secteurs FR | Adzuna (14 j essai puis contrat commercial), Jooble (~100 req/j), Careerjet (1k req/h affilié CPC) | Contraintes commerciales / CPC / attribution | **Éviter par défaut** (faible qualité pour stages, dette contractuelle). |

### B. Taxonomie universelle & moteur de matching local (Python 3.12 / navigateur, 0 € cloud)

| Option | Poids & RAM | Compatibilité Win x64 / ARM64 / Web | Qualité FR toutes filières | Explicabilité (XAI) | Verdict |
|---|---|---|---|---|---|
| **A. Ontologie ROME 4.0 + RNCP + ESCO v1.2.1 FR + SQLite FTS5 (BM25) + Règles dures** | **0 Mo** deps ML ; ~15–40 Mo SQLite compressé ; `< 0,05 s` ; ~30 Mo RAM | **100 % natif** (Python stdlib + portable JS/WASM) | **Excellente** sur les 1 584 métiers FR, 14 000+ appellations, 13 939 compétences FR et tous diplômes RNCP (BTS/BUT/L/M) | **100 % déterministe** (compétences, appellations et règles légales exactes) | **RECOMMANDÉ (Socle P0)** |
| **B1. `model2vec` (`potion-multilingual-128M`) + NumPy** | ~90 Ko wheel + **535 Mo** modèle ; ~600 Mo RAM | Natif Win x64 & ARM64 (**éviter `sqlite-vec`** : pas de wheel `win_arm64`) | Moyenne en retrieval pur (MMTEB Retrieval 37,86 ; MIRACL-fr non publié) | Opaque (cosinus) | **Optionnel secondaire** (lourd pour un étudiant) |
| **B2. `fastembed` (`bge-m3` / `mE5-small` ONNX)** | `onnxruntime` + **450 Mo à 2,27 Go** ; 0,6–2,5 Go RAM | Win x64/ARM64 OK ; **impossible** en PWA légère | Forte en sémantique (MIRACL-fr ~77,6–78,6) | Opaque | **Trop lourd** pour distribution étudiante universelle |
| **C. Hybride A + Pont IA zéro-coût (Copier prompt / BYOK)** | **Identique à A** (0 Mo ML local) | **100 % universel** (Desktop + Mobile + Web) | Précision taxonomique + souplesse sémantique à la demande sur la rédaction LM/CV | **Maximale** | **ARCHITECTURE CIBLE** |

### C. Distribution & Packaging pour un étudiant non-informaticien

| Modèle | Friction d'entrée (L2 Droit / IFSI) | Coût fixe / caché (2025–2026) | Mobile (iOS/Android) | Verdict |
|---|---|---|---|---|
| **CLI (`uvx` / Python)** *(actuel)* | **Bloquante (>95 % d'abandon hors IT)** | 0 € | Non | Garder uniquement pour self-host / devs / écoles. |
| **Desktop 1-clic (Tauri v2 + sidecar / PyWebView / Electron)** | Moyenne (15–150 Mo) + alertes **SmartScreen** & faux positifs **Windows Defender `Wacatac`** sur PyInstaller | **~200–400 €/an** minimum (Apple Dev 99 $/an + Azure Artifact Signing 10 $/mois ou OV 150–300 €/an) | Non | **Piège classique indie** : coût + maintenance OS sans mobile. |
| **PWA Local-First (IndexedDB) + Micro-Proxy Cache Anonyme UE** | **Nulle (1 lien URL, 0 install, 0 clé API, marche sur PC fac/CROUS)** | **0 €** (<1–3k u. Cloudflare Free) → **5–7 €/mois** (10k+ u. Cloudflare Paid 5 $ ou Hetzner CX23 5,99 €) | **Oui (natif + Web Share Target Android + Raccourci iOS)** | **RECOMMANDÉ (Distribution principale)** |
| **Extension navigateur seule** | Moyenne (Chrome/Firefox desktop uniquement) | 5 $ CWS + revue 1–3 sem. | **Non** (Chrome Android/iOS sans extensions CWS) | **Indispensable en compagnon**, insuffisante seule. |

---

## 5. Deep Dives par pilier

### Pilier A — Stratégie de données légale en 4 couches (Fin du désert hors IT)
1. **Couche 1 — Open Data public 101 départements (0 clé, 100 % commercial-safe)** :
   - Remplacer le flux RSS limité à 19 départements de `csp.py` par l'ingestion hebdomadaire du **CSV officiel DGAFP sur `data.gouv.fr`** (*« Les offres diffusées sur Choisir le Service Public »*, couvrant État, Territoriale et **Hospitalière/CHU**) + les flux **RSS PASS** dédiés Stage et Apprentissage.
   - Ajouter **API Engagement (`api-engagement.beta.gouv.fr`, 600 req/min)** pour les missions de **Service Civique** (filières SHS, Social, Droit, Santé, Culture).
   - Élargir `ats_boards.py` de 27 à ~80–100 slugs vérifiés couvrant les grands employeurs non-IT présents sur ATS ouverts (ex. **Accor, Veolia, Sodexo, Société Générale, Crédit Agricole IDF, Eurofins, LVMH, Kiabi, Courir, Boulanger, JYSK, Bosch, Alten**), sans jamais sur-solliciter leurs endpoints.
2. **Couche 2 — APIs d'État mutualisées par proxy anonyme (et séparation juridique stricte)** :
   - Ne **jamais** demander à un étudiant de créer un compte développeur sur `francetravail.io` (accès libre suspendu) ou `api.apprentissage.beta.gouv.fr`.
   - **Édition gratuite / open source non lucrative** : opérer un micro-proxy stateless sans PII cachant (TTL 5–15 min par `(rome, insee, radius)`) **La Bonne Alternance (`job/v1`)** (389k offres d'alternance incluant France Travail, HelloWork, Meteojob, Enedis, Engie + entreprises du marché caché) + déposer **une demande officielle de convention partenaire** auprès de `francetravail.io` pour *Offres d'emploi v2*, *La Bonne Boîte v2* et *ROMEO v2*.
   - **Cloisonnement commercial strict** : si un modèle payant (ex. Pass Saison ou licence CFA) voit le jour, **couper totalement LBA `job/v1`** dans l'édition commerciale (comme le fait déjà `COMMERCIAL_SAFE=1` dans `catalog.py`).
3. **Couche 3 — Capture universelle HITL (le vrai pont vers >70 % du marché caché derrière les portails fermés)** :
   - Étendre l'extension navigateur (`extension/content.js`) des 6 ATS tech actuels aux **10 plateformes où postulent réellement les étudiants français** : **HelloWork, Welcome to the Jungle, JobTeaser, Indeed, LinkedIn, 1jeune1solution, France Travail, Jobaviz (CROUS), Workday, Cegid Talentsoft / Flatchr / Taleez**.
   - Mode **strictement déclenché par l'utilisateur** (lecture DOM de l'onglet actif au clic + pré-remplissage HITL sans jamais cliquer *Envoyer*) : conforme CGU, zéro ban LinkedIn, zéro maintenance de scrapers en arrière-plan.
   - Sur mobile : **Android `Web Share Target`** (partager une offre depuis l'app Indeed/LinkedIn/1jeune1solution directement vers la PWA) + **Raccourci iOS** + **coller URL/texte** dans l'app.
4. **Couche 4 — Marché caché universel (`sirene.py`)** :
   - Permettre d'inclure en option les **Entrepreneurs Individuels diffusibles** (`est_entrepreneur_individuel=True` hors statut non-diffusible INSEE) pour débloquer cabinets d'avocats, pharmacies, cabinets infirmiers/kinés, commerces, hôtels-restaurants indépendants et artisans.
   - Remplacer le filtre mono-commune (`postal_code` unique) par une requête **rayon kilométrique (`lat`/`long`/`radius`)** de l'API DINUM Recherche d'Entreprises + mappage automatique **ROME → codes NAF** pour toutes les filières.

### Pilier B — Taxonomie universelle ROME 4.0 + RNCP + ESCO & Parsing CV Canva
1. **Architecture « Zero-Preset Lock »** :
   - Embarquer un fichier SQLite/JSON.gz compact généré par script offline à partir de 3 jeux officiels ouverts :
     - **ROME 4.0** (`data.gouv.fr`, Etalab 2.0) : **14 grands domaines (A..N)**, **1 584 fiches métiers**, **14 000+ appellations**, savoir-faire/savoirs/savoir-être.
     - **RNCP / RS** (France Compétences, `data.gouv.fr`, Etalab 2.0) + **Idéo-Métiers (Onisep)** : table de correspondance directe `Diplôme (BUT, BTS, Licence, Master, DE, CAP) → codes ROME`.
     - **ESCO v1.2.1 FR** (`esco.ec.europa.eu`, CC BY 4.0) : **13 939 compétences FR + synonymes (`altLabel`)** pour reconnaître les compétences anglaises/françaises modernes et alimenter le garde-fou anti-hallucination (`ai/skill_guard.py`) hors IT.
   - **Parcours utilisateur universel** : l'étudiant choisit librement **1 à 3 métiers / appellations ROME** (autocomplétion instantanée sur les 14 000+ appellations, ex. *« Juriste droit social »*, *« Infirmier »*, *« Réceptionniste en hôtellerie »*, *« Assistant comptable »*, *« Développeur web »*) **ou** dépose son CV qui infère automatiquement ses codes ROME/RNCP + compétences. Les 5 presets actuels deviennent de simples **raccourcis facultatifs** (jamais obligatoires).
   - **Crosswalk ROME 4.0 ↔ ESCO** : le tableau officiel EURES France (`ec.europa.eu/esco/portal/mapping`) s'appuie historiquement sur ROME v3 (532 codes) / ESCO v1.0.9–1.1 ; la jointure sur ROME 4.0 (1 584 fiches) s'opère proprement hors-ligne par code ROME parent + correspondance lexicale FTS5 des libellés FR.
2. **Parsing CV universel compatible Canva & licence commerciale** :
   - **Ne pas utiliser `pymupdf` (`fitz`)** : licence AGPL-3.0 incompatible avec la double licence commerciale sans payer Artifex.
   - **Remplacer `pypdf` seul** par **`pypdfium2`** (**Apache-2.0 / BSD-3-Clause**, ~4,2 Mo `win_amd64`, ~3,9 Mo `win_arm64`) — ou `pdfplumber` (MIT) — combiné à une **détection déterministe de gouttière verticale (X-gutter)** pour lire proprement la colonne de gauche puis la colonne de droite des CV **Canva** 2 colonnes.
   - **Bonus direct** : `pypdfium2` rend les miniatures PNG en natif sous Windows/macOS/Linux et **supprime définitivement la dépendance externe `poppler` (`pdftoppm`)** !
   - **Garde-fou PDF image/scanné** : si le texte extrait est vide ou corrompu (*ToUnicode* CMap Canva), afficher un avertissement clair + proposer OCR local optionnel (`rapidocr-onnxruntime`, Apache-2.0, ~15 Mo) ou saisie rapide guidée.

### Pilier C — Les fonctionnalités « Bouclier Étudiant FR 2026 » (Différenciation forte)
1. **Bouclier Anti-Arnaque Alternance (CFA / écoles miroirs)** :
   - Signaler automatiquement : offres marquées `is_delegated: true` (LBA), annonces sans nom d'entreprise réel (*« Entreprise partenaire confidentielle »*), noms d'écoles/CFA connus en guise d'employeur, ou mentions de frais d'inscription/bascule payante.
   - Afficher un encart factuel : *« En France, l'apprentissage est 100 % gratuit pour l'apprenti »* + lien direct **SignalConso (DGCCRF)** / DREETS.
2. **Audit légal automatique sur chaque fiche d'offre** :
   - **Stage** : vérifier durée vs plafond **924h / 6 mois**, alerter si durée > 2 mois (308h) sans gratification ≥ **4,50 €/h (2026)**, rappeler transports 50 % + titres-restaurant.
   - **Alternance** : afficher le **salaire minimum estimé** (grille % SMIC 2026 selon l'âge) + côté prospection PME, l'argumentaire **Décret 2026-168 + 750 € CFA** adapté au niveau exact de l'étudiant (CAP/Bac vs Bac+2 vs Bac+3/+5).
   - **Job étudiant** : catégories **activables à la carte** (Vente/Caisse, Restauration/HCR, Garde d'enfants/Soutien scolaire, Logistique/Événementiel, Santé/Médico-social/ASH, Accueil/Mairie/Admin) au lieu d'exclusions en dur ; filtre emploi du temps universitaire ; **compteur annuel 964h** (étudiants étrangers/UE + mention accord algérien) et rappel compatibilité **bourse CROUS**.
3. **Dé-IT-ification complète de la rédaction & du suivi** :
   - Exposer dans l'UI l'édition de `experiences`, `projects`, `educations` et `custom_stage_titles` (déjà présents dans le modèle backend !).
   - Fournir un **générateur de CV A4 1 colonne sobre (Typst)** pour les étudiants L1–M2 qui n'ont qu'un CV Canva cassé pour les ATS (en complément du coffre PDF existant).
   - Rendre les exemples contrastifs (`ai/bridge.py`), les questions d'entretien (`interview/`) et le garde-fou anti-hallucination (`ai/skill_guard.py`) **100 % agnostiques du domaine**.

### Pilier D — Conformité juridique FR/UE & pièges à éviter (2025–2026)
1. **EU AI Act (Règlement UE 2024/1689 + Digital Omnibus UE 2026/1744 du 8 juillet 2026)** :
   - Un copilote **côté candidat** (qui aide l'étudiant à évaluer des offres et rédiger ses documents) **n'est PAS un système à haut risque Annexe III §4** (celui-ci vise les systèmes de tri/recrutement côté employeur/déployeur).
   - **Ligne rouge absolue** : ne jamais ajouter de module « classement/scoring d'étudiants » destiné aux recruteurs ou aux écoles (cela basculerait en Haut Risque — échéance reportée au **2 décembre 2027** par le Règlement 2026/1744).
   - **Déjà en vigueur (depuis le 2 août 2026)** : **Article 50 (transparence)** → mentionner explicitement à l'utilisateur lorsqu'un texte/prompt provient d'une IA.
2. **RGPD & CNIL (Article 82 Loi Informatique et Libertés)** :
   - Même en 100 % local navigateur (`IndexedDB`), le stockage terminal reste soumis à l'Art. 82 (exemption de consentement **uniquement** si strictement nécessaire au service demandé → **0 traceur/analytics non essentiel** sans opt-in).
   - Prévoir : notice transparente (Arts. 12–13), alerte « PC partagé (BU/CROUS) » + bouton 1-clic **« Tout exporter (JSON) »** et **« Tout effacer »** (Arts. 15–22), et nudges anti-perte **Safari/iOS ITP** (éviction `IndexedDB` après **7 jours** hors PWA installée sur l'écran d'accueil !).
   - Ne pas imposer `SQLite WASM + OPFS` si `SharedArrayBuffer` exige des en-têtes `COOP/COEP` contraignants ou verrouille à 1 onglet (`opfs-sahpool`) : **IndexedDB (Dexie.js)** évite ces deux pièges.
3. **Distribution B2B2C (Universités / CFA / CROUS)** :
   - **JobTeaser** domine 55–80 %+ des Career Centers universitaires. Inutile d'affronter JobTeaser sur le terrain du portail d'offres : se positionner en **outil complémentaire zéro-PII** (aide à la prospection PME, bouclier anti-arnaque, dossiers propres Typst, suivi relances) facilement achetable sous le seuil des **marchés publics sans appel d'offres (40 000 € HT/an**, ou 100 000 € HT en *achat innovant*), sans blocage SecNumCloud/DPA puisque **aucune donnée étudiante n'est stockée côté serveur**.
   - **AGPL-3.0 + double licence** : toute distribution binaire ou sur le Chrome Web Store déclenche l'obligation de divulgation de code source ; conserver `CLA.md` + zéro dépendance tierce GPL/AGPL (pas de `pymupdf`) pour garder l'option commerciale propre.

---

## 6. Risques, échecs documentés & incertitudes ouvertes

### Top 4 des cimetières à éviter (retours terrain 2024–2026)
1. **L'auto-apply IA (`AIHawk`, 32,7k★)** : bans de comptes LinkedIn, CAPTCHAs, taux de réponse catastrophique (1,5–2,5 %). **Ne jamais réintroduire d'envoi automatique.**
2. **Les scrapers multi-jobboards (`JobSpy`, 5k★)** : maintenance sans fin contre les protections anti-bot, `429` constants, risque juridique (droit *sui generis* + Art. 323-1 CP).
3. **L'exécutable desktop non signé pour grand public** : bloqué par SmartScreen/Defender + taxe certificats (~200–400 €/an) + aveugle sur mobile.
4. **L'abonnement mensuel B2C étudiant (9,99 €/mois)** : churn structurel élevé (recherche saisonnière de 2–4 mois, budget étudiant très contraint). Si monétisation ultérieure : **B2B CFA/Universités** (modèle *Huntr Advisor*) ou **Pass Saison ponctuel sans abonnement** (hors données LBA).

### Points non vérifiés / incertitudes à lever par test direct
1. **Délai & critères d'approbation partenaire `francetravail.io`** suite à la suspension de l'accès libre à l'API *Offres d'emploi v2* → *Test minimal* : soumettre dès maintenant 1 demande officielle via le formulaire partenaire `francetravail.io` en tant que projet open source non lucratif zero-PII.
2. **Couverture exacte du crosswalk EURES France (ROME ↔ ESCO)** sur les 1 584 fiches ROME 4.0 vs 532 fiches ROME v3 → *Test minimal* : télécharger les CSV `data.gouv.fr` (ROME 4.0 + RNCP) et le pack FR ESCO v1.2.1 et mesurer en script Python le taux de couverture sur 20 CV réels multi-filières (Droit, Santé, Hôtellerie, Lettres, BTS, Industrie, IT).
3. **Qualité & fraîcheur réelles du CSV hebdomadaire DGAFP (`data.gouv.fr`) + flux PASS RSS** sur les stages/apprentissages hors IDF (Brest, Tours, Marseille) → *Test minimal* : inspecter un export CSV DGAFP courant (nombre de lignes stage/apprentissage par département).

---

## 7. Plan d'action priorisé (Feuille de route universelle)

### Phase 0 — Débloquer l'universalité dans le socle actuel (1–2 semaines, 0 €)
1. **Casser le verrou des 5 presets** : ajouter un mode **« Métier / Domaine libre »** dans `profile/validation.py` et `OnboardingWizard.tsx`, et **exposer dans l'UI** `custom_stage_titles`, `custom_stage_queries`, `experiences`, `projects`, `educations`.
2. **Dé-biaisage immédiat** :
   - Transformer les exclusions perso de `scoring/job_constants.py` (`babysitting`, `soutien scolaire`, `santé/CHU/EHPAD`, `restauration`, `mairie`, `ory4`) en **catégories de jobs étudiants cochables par l'utilisateur**.
   - Remplacer l'exemple Linux/Ansible dans `ai/bridge.py` par des exemples adaptés au domaine ; désactiver le repli IT/Cyber forcé dans `interview/questions_domain.py`.
   - Fixer `cv_vault_pdf.py` pour qu'un CV hors preset pré-remplisse **toujours** nom, email, téléphone, ville et niveau (ajouter L1, CAP, Bac Pro, IFSI/DE, PASS/LAS dans `cv_parser.py`).
3. **Débloquer la couverture nationale 0-clé** :
   - Remplacer la table des 19 départements IT de `csp.py` par le **CSV officiel DGAFP (`data.gouv.fr`) + PASS RSS** (101 départements, tous métiers dont Santé/Droit/Territorial).
   - Ajouter l'option **inclure Entrepreneurs Individuels diffusibles** + recherche par **rayon géographique** dans `sirene.py` / `discovery_service.py`.
   - Enrichir `ats_boards.py` avec les grands employeurs non-IT vérifiés sur ATS ouverts (Veolia, Sodexo, Société Générale, Crédit Agricole IDF, etc.).

### Phase 1 — Moteur universel ROME 4.0 + RNCP + ESCO & Parsing Canva (2–3 semaines, 0 €)
1. Construire un script de build reproductible générant un index SQLite/JSON.gz offline à partir de **ROME 4.0 (Etalab 2.0)** + **RNCP (Etalab 2.0)** + **ESCO v1.2.1 FR (CC BY 4.0)**.
2. Remplacer le dictionnaire de 58 mots IT de `ai/skill_guard.py` par l'index ESCO/ROME FR et câbler la prédiction offline **Diplôme/CV → codes ROME → scoring FTS5/BM25 explicable**.
3. Migrer l'extraction PDF de `pypdf` seul vers **`pypdfium2` (Apache-2.0/BSD)** + **détection X-gutter 2 colonnes (Canva)** + miniatures natives sans `poppler`.
4. Ajouter le **Bouclier Étudiant FR 2026** dans la fiche offre : alertes anti-fausses offres CFA (`is_delegated`, employeur anonyme, lien SignalConso), contrôle gratification **4,50 €/h (>308h)** et plafond **924h**, compteur **964h** / rappel CROUS.

### Phase 2 — Capture Universelle (Extension FR + Mobile Share) & Boucle Candidat complète (2–3 semaines)
1. Étendre `extension/content.js` aux **10 portails majeurs en France** (HelloWork, WTTJ, JobTeaser, Indeed, LinkedIn, 1jeune1solution, France Travail, Workday, Talentsoft/Flatchr/Taleez) en capture 1-clic + pré-remplissage HITL strict.
2. Ajouter un **générateur de CV A4 1 colonne sobre (Typst)** à partir des `experiences`/`educations`/`skills` du profil.
3. Intégrer **API Engagement** (Service Civique) et déposer la demande de convention partenaire `francetravail.io`.

### Phase 3 — Supprimer le mur `uvx` : PWA Local-First + Micro-Proxy Cache Anonyme UE (~5 €/mois)
1. Porter le stockage frontend sur **IndexedDB (Dexie.js)** avec export/import JSON 1-clic, alerte PC partagé BU/CROUS, invite PWA iOS (anti-éviction 7 jours Safari) et `Web Share Target` Android.
2. Déployer un micro-proxy stateless UE (Cloudflare Workers 5 $/mois ou Hetzner CX23 5,99 €/mois) servant uniquement les recherches publiques anonymisées en cache (DGAFP CSV, PASS, API Engagement, SIRENE, ATS directs, et LBA `job/v1` strictement en mode gratuit/non lucratif) — **0 octet de donnée personnelle sur serveur**.
3. Connecter directement l'extension navigateur à la PWA (suppression du token Bearer manuel) et valider sur un pilote terrain auprès de **2 à 3 associations étudiantes / CFA / IUT hors informatique** avant toute décision d'industrialisation ou de monétisation.

---

## 8. Sources primaires vérifiées

### Marché étudiant & réglementation France (2024–2026)
- **MESR-SIES (Effectifs enseignement supérieur 2024–2025 & 2025–2026, Note Flash SIES)** : `https://www.enseignementsup-recherche.gouv.fr/`
- **DARES (Statistiques apprentissage & contrats de professionnalisation 2024–2025)** : `https://dares.travail-emploi.gouv.fr/`
- **OVE (*Conditions de vie des étudiant·es* — activité rémunérée)** : `https://www.ove-national.education.fr/`
- **Service-Public.fr — Gratification minimale de stage (4,35 €/h 2025 → 4,50 €/h 2026, seuil 308h, plafond 924h)** : `https://www.service-public.fr/professionnels-entreprises/vosdroits/F32131` · `https://www.service-public.fr/simulateur/calcul/gratification-stagiaire`
- **Service-Public.fr & Legifrance — Aides embauche apprenti (Décret n° 2025-174 ; Décret n° 2026-168 du 6 mars 2026 ; Décrets n° 2025-585 & 2025-586 reste à charge 750 € ; Décret n° 2025-290 plafond 50 % SMIC)** : `https://www.service-public.fr/professionnels-entreprises/vosdroits/F2918` · `https://travail-emploi.gouv.fr/` · `https://www.legifrance.gouv.fr/`
- **Service-Public.fr — Travail des étudiants étrangers (964h/an, accord algérien) & bourses CROUS** : `https://www.service-public.fr/particuliers/vosdroits/F2713`
- **DGCCRF (Contrôles enseignement supérieur privé), Assemblée nationale (*Rapport n° 2458*, 10 avr. 2024), Cour des comptes (*Rapport apprentissage*, 25 nov. 2026)** : `https://www.economie.gouv.fr/dgccrf` · `https://www.assemblee-nationale.fr/` · `https://www.ccomptes.fr/`

### Sources de données & APIs officielles France
- **France Travail API Offres d'emploi v2 (avis de suspension d'accès libre) & La Bonne Boîte v2** : `https://www.data.gouv.fr/` · `https://francetravail.io/`
- **La Bonne Alternance / API Apprentissage (DGEFP / beta.gouv.fr — spec OpenAPI & clause non lucrative `job/v1`)** : `https://api.apprentissage.beta.gouv.fr` · `https://api.apprentissage.beta.gouv.fr/api/documentation/json` · `https://github.com/mission-apprentissage/labonnealternance`
- **1jeune1solution (ETL open source confirmant l'absence d'API publique redistribuable)** : `https://github.com/DGEFP-1j1S/1j1s-etl`
- **DGAFP — Choisir le Service Public (CSV hebdomadaire officiel) & PASS (flux RSS)** : `https://www.data.gouv.fr/datasets/les-offres-diffusees-sur-choisir-le-service-public/` · `https://pass.fonction-publique.gouv.fr/`
- **API Engagement (Service Civique / JeVeuxAider — OpenAPI 3.0, 600 req/min)** : `https://api-engagement.beta.gouv.fr` · `https://github.com/betagouv/api-engagement`
- **Annuaire des Entreprises SIRENE (DINUM — MIT, 7 req/s/IP)** : `https://recherche-entreprises.api.gouv.fr/`

### Taxonomie, ML local & Parsing PDF
- **ROME 4.0 (France Travail, Etalab 2.0)** : `https://www.data.gouv.fr/datasets/repertoire-operationnel-des-metiers-et-des-emplois-rome`
- **ESCO v1.2.1 (Commission européenne, déc. 2025, CC BY 4.0) & EURES Mapping** : `https://esco.ec.europa.eu/en/use-esco/download` · `https://ec.europa.eu/esco/portal/mapping`
- **RNCP / RS (France Compétences, Etalab 2.0) & Formacode / Idéo-Métiers (Onisep)** : `https://www.data.gouv.fr/`
- **Moteurs & parsing** : `https://github.com/pypdfium2-team/pypdfium2` · `https://github.com/minishlab/model2vec` · `https://github.com/qdrant/fastembed` · `https://github.com/asg017/sqlite-vec` · `https://github.com/RapidAI/RapidOCR`

### Droit UE/FR, Distribution & Retours terrain OSS
- **EU AI Act (Règlement UE 2024/1689, Annexe III §4 & Art. 50) & Digital Omnibus on AI (Règlement UE 2026/1744, 8 juill. 2026)** : `https://eur-lex.europa.eu/`
- **CNIL & Art. 82 Loi Informatique et Libertés** : `https://www.cnil.fr/`
- **Cloudflare Workers / Hetzner Cloud / Scaleway pricing & Apple Developer / Azure Artifact Signing / Chrome Web Store MV3 policies** : documentations officielles éditeurs (2025–2026)
- **Références OSS / Produit** : `Reactive-Resume` (~46,4k★), `Simplify.jobs`, `Teal`, `Huntr`, `AIHawk` (~32,7k★), `JobSpy` (~5k★)
