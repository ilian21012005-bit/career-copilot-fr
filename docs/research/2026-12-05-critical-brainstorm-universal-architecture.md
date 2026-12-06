# Critical Brainstorm & Adversarial Architecture Decision Record (ADR)

**Date :** 5 décembre 2026  
**Méthode :** Délibération contradictoire (`critical-brainstorm`) — reformulation neutre, 4 options orthogonales anonymisées (incluant l'hypothèse nulle), revue Red-Team indépendante (`challenger`), stress-test faisabilité/sécurité sur le code réel (`architect`), et sondes HTTP empiriques en direct.

---

## 1. Reformulation neutre du problème

Un développeur solo maintient une application open source locale mature (`career-copilot-fr v6.0.0`, 145 fichiers Python, FastAPI, SQLite WAL/FTS5, Typst 0.14, React 19/Vite/Tailwind, 172 tests verts, AGPL-3.0 + CLA, budget cible **0–10 €/mois**). Elle fonctionne bien pour des profils IT/Paris à l'aise en CLI, mais échoue aujourd'hui comme outil **universel** pour les 3,05 millions d'étudiants français (> 90 % hors IT, toutes régions, stages + alternances + jobs étudiants) à cause de :
1. Contraintes légales/API réelles en France (accès libre `francetravail.io` suspendu, LBA `job/v1` strictement non lucratif, > 70 % des employeurs hors IT derrière portails fermés).
2. Verrous internes du dépôt (5 presets figés, exclusions job étudiant héritées du fondateur, biais IT dans IA/entretien/LBA, SIRENE fermé aux EI et mono-commune, CV parser cassé hors preset).
3. Barrière d'adoption hors CS (`uvx`/terminal, clés API manuelles, absence mobile).

**Question centrale :** *Quel périmètre produit, quelle taxonomie, quel modèle de collecte et quelle architecture de distribution maximisent l'utilité réelle, l'adoption hors IT, la conformité juridique FR/UE et la maintenabilité par un développeur solo sous 10 €/mois ?*

---

## 2. Falsifications empiriques réalisées pendant le brainstorm

Quatre hypothèses séduisantes de la recherche initiale ont été **réfutées par des tests en direct et la revue Red-Team** :

1. **« Le CSV hebdo DGAFP `Choisir le Service Public` remplace directement `csp.py` en local » → RÉFUTÉ.**
   - *Preuve en direct (`data.gouv.fr/api/1/datasets/les-offres-diffusees-sur-choisir-le-service-public/`)* : le fichier `offres-datagouv-20261122.csv` pèse **151,9 Mo** (incompatible avec un client local plafonné à 6 Mo) ; `pass.fonction-publique.gouv.fr` a timé-out en TCP direct ; et le flux RSS CSP global ne retourne que **20 offres** majoritairement titulaires/contractuels.
   - *Conséquence* : le CSV DGAFP 151 Mo n'est exploitable que via un **job périodique pré-filtré** (ex. GitHub Action produisant un mini-index stage+alternance < 1 Mo), jamais téléchargé à chaud par le client.
2. **« On peut couvrir les grands employeurs hors IT en élargissant la liste de slugs SmartRecruiters/Teamtailor » → RÉFUTÉ.**
   - *Preuve en direct* : 10 sondes HTTP sur `Veolia`, `Sodexo`, `SocieteGenerale`, `LeroyMerlin`, `PublicisGroupe`, `Auchan`, `Danone`, `SchneiderElectric`, `Capgemini` (SmartRecruiters) et `ca-idf` (Teamtailor) ont retourné **0 offre / 404**. L'agrégation ATS sans clé est un bonus opportuniste, **jamais** un socle de couverture nationale.
3. **« Injecter les 13 939 compétences ESCO + ROME 4.0 dans `skills_weights` résout l'universalité » → RÉFUTÉ.**
   - *Preuves (`challenger` + `architect`)* : dans `engine.py:127, 282-286, 383-390`, `_GAP_SKILL_MULTIPLIER = 0.55` et les mots transverses (`validation`, `anglais`, `communication`, `recrutement`, `travailler en équipe`) gonflent les scores sans correspondre au CV et neutralisent `out_of_scope_rejected`. ESCO 13 939 détruit la précision et le XAI.
   - *Vainqueur taxonomique (**T2**)* : **Packs domaines + Mode Libre (`general_custom`)** piloté par les mots-clés/titres de l'utilisateur + appellations ROME 4.0 en autocomplétion (sans déverser 13k compétences transversales dans `skills_weights`) + neutralisation des compétences transversales non possédées.
4. **« `demoMockApi.ts` rend facile une réécriture PWA pur navigateur (Option B) » → RÉFUTÉ.**
   - *Preuve (`architect`)* : `demoMockApi.ts` (436 L) est une vitrine statique (4 offres, 6 villes, rescore no-op, 0 PDF/Typst). Option B imposerait **6–12 mois de réécriture** de 145 fichiers Python, casserait CORS/OAuth2 sur les sources FR, déclencherait des OOM WebKit iOS (`typst.ts` WASM + polices 30–80 Mo) et l'éviction Safari `IndexedDB` à 7 jours.

---

## 3. Matrice de décision — 4 Options orthogonales

| Critère | **Option A** *(Null — Local Python + Phase 0 universelle)* | **Option B** *(Réécriture PWA TS/WASM + CF Worker 5 $)* | **Option C-Lite** *(Phase 0 + VPS UE 6 € compute stateless + IndexedDB PWA)* | **Option D** *(Extension 10 portails seule, sans discovery)* |
|---|---|---|---|---|
| **Exactitude & XAI** | **Très élevée** (Python/SQLite/Typst natifs déjà testés) | Moyenne (risque régressions réécriture + WASM) | **Très élevée** (réutilise 100 % du moteur Python sans réécriture) | Moyenne (DOM instable, compute CV/PDF non résolu) |
| **Adoption hors IT & Mobile** | **Très faible (< 1 % hors CS)** : mur `uvx`/CLI + 0 mobile natif | **Forte** (0 install, mobile + desktop) | **Forte** (0 install, mobile + desktop, PC BU/CROUS) | **Faible** (0 mobile iOS/Android, friction CWS) |
| **Effort & Maintenance solo** | **Faible (~5–8 h/mois)**, 0 réécriture | **Critique (35–55 h/mois + 6–12 mois réécriture)** | **Modérée (~10–15 h/mois)** si extensions réduites à capture simple + cron SQLite | **Critique (35–50 h/mois)** : tapis roulant DOM sur 10 portails |
| **Sécurité / RGPD / Légal** | **Maximale** (100 % local `0600`, 0 transit serveur) | Forte (local), mais CF Worker 128 Mo limité + éviction Safari 7j | **Bonne SI durcie** (`tmpfs`, swap off, `ulimit -c 0`, Turnstile, logs anonymisés, DPA Hetzner, notice RGPD Art. 13, LBA isolé du commercial) | Risque CGU/CWS sur badges « arnaque » superposés |
| **Coût mensuel** | **0 €** | 5–15 € + CI | **~6 €/mois** (Hetzner CX23 + CF Free + GH Actions) | 5 $ CWS + backend non résolu |
| **Réversibilité** | **Totale (100 %)** | Très faible (dette double codebase) | **Haute** (même codebase Python local/VPS ; abandon VPS = retour Option A instantané) | Faible |

---

## 4. Recommandation finale & Garde-fous obligatoires

**Verdict (Niveau de confiance : Élevé — 85 %) : Stratégie séquentielle `Phase 0 (Option A universelle sans regret)` → puis `Option C-Lite durcie` uniquement après validation terrain.**

### Étape 1 — Maintenant (`Phase 0`, 100 % sans regret, 0 €, réversibilité totale)
Exécuter immédiatement les corrections structurelles qui profitent à **toutes** les architectures :
1. **Taxonomie T2 (`general_custom` + `custom_stage_titles` en UI)** + neutralisation des compétences transversales dans le scoring.
2. **Jobs étudiants universels opt-in** (catégories *Garde d'enfants/Soutien scolaire*, *Santé/Hôpital/EHPAD/Pharmacie*, retrait des biais personnels `amazon`/`ory4`).
3. **Dé-IT-ification complète** : `cv_parser.py` (CAP, Bac Pro, L1, PASS/LAS, IFSI/DE, Doctorat) + `cv_vault_pdf.py` (auto-fill conservé hors preset), `ai/bridge.py` (exemples contrastifs par domaine), `interview/questions_domain.py` (correction du bug `"soc" in t_lower` qui matchait `"social"`/`"société"` + banque universelle), `lba_nonprofit.py` (suppression du repli silencieux ROME IT).
4. **Capture universelle sans scraper 10 DOM** : parseur **JSON-LD (`schema.org/JobPosting`)** dans `sources/importer.py` + pré-troncature anti-ReDoS dans `strip_html`.
5. **Bouclier légal FR 2026 neutre (zéro risque de diffamation)** : `scoring/legal_checks.py` respectant strictement l'exemption stage ≤ 2 mois / 308 h (Art. L124-6), le plafond 924 h, la gratuité légale de l'apprentissage (Art. L6211-1 + rappel Qualiopi/RNCP, jamais d'accusation « arnaque » sur une entité nommée), et la distinction statut micro-entrepreneur.
6. **Prospection SIRENE élargie sans pollution** : option `include_employing_ei` strictement filtrée (`etat == 'A'`, `statutDiffusion == 'O'`, `trancheEffectifs >= '01'` ou liste blanche NAF cabinets/pharmacies/hôtels/boulangeries) + recherche départementale au lieu du blocage mono-commune.

### Étape 2 — Seulement ensuite (`Option C-Lite durcie` sur VPS UE ~6 €/mois, si validation pilote)
- **Ne pas** réécrire le backend en TypeScript (Option B) ni maintenir 10 scrapers DOM (Option D).
- Pré-calculer les flux ouverts (DGAFP CSV filtré stage/alternance, SIRENE, ATS vérifiés, LBA isolé en mode gratuit) par cron dans un **SQLite FTS5 lecture seule** (< 5 Mo).
- Durcir impérativement les endpoints stateless (`/parse-cv`, `/compile-pdf`) avant toute exposition publique : Cloudflare Turnstile, `tmpfs` (`/dev/shm`), swap/coredumps off, sous-processus bornés (timeout 5–10 s, plafond 3 Mo), logs IP anonymisés, DPA Hetzner, notice RGPD et incitation PWA + export JSON 1-clic (anti-éviction Safari 7 j).
- *Remarque positive vérifiée dans le code* : `letters/pdf_render.py:196-211` utilise **déjà** `sys_inputs` JSON + `root` verrouillé + `ignore_system_fonts=True` + compilation en mémoire (zéro injection Typst, zéro `/tmp`).

### Hypothèses falsifiables & critères qui renverseraient la décision
- **H1** : *Phase 0 suffit à faire passer un test utilisateur réel (Droit, Santé, Hôtellerie, Job étudiant hors retail) avec des scores et des dossiers cohérents.* → **Test immédiat** par tests unitaires + scénario réel multi-filières.
- **H2** : *Aucun étudiant hors IT ne lancera `uvx` en production.* → Si un pilote sur 20 étudiants hors IT (Droit/IFSI/BTS) montre > 80 % d'abandon à l'installation locale, **basculer vers Option C-Lite durcie**. Si à l'inverse les écoles/CFA préfèrent déployer l'image Docker en intranet, **rester sur Option A + Docker** et économiser l'exploitation VPS.
- **H3** : *France Travail accorde une convention partenaire à un projet OSS zero-PII.* → Si refusé, le cœur de valeur repose définitivement sur **Capture URL/JSON-LD + Prospection SIRENE PME/EI + Dossiers Typst + Suivi Relances** (et LBA en édition non lucrative).
