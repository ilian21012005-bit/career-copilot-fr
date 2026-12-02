# Deep Research & Challenge Adversaire — Direction Produit `career-copilot-fr` (2025–2026)

*Date : 1er décembre 2026 · Périmètre : Marché français stage / alternance / job étudiant / indépendant, automatisation continue vs batch, envoi auto vs validation humaine, ROI coach entretien, modèles économiques solo/OSS/B2B2C.*

---

## TL;DR — Verdict tranché

1. **Radar continu (toutes les 15–30 min) > Agent de nuit à heure fixe** : validé par les chiffres. Postuler dans les **10 min à 24–48 h** multiplie le taux de réponse par **+30 % à 4×–8×** (Huntr, TalentWorks, LinkedIn). Les API publiques françaises (`France Travail` 10 req/s avec `minCreationDate`, `DINUM Recherche d'Entreprises` 7 req/s sans plafond journalier) supportent le polling continu à **0 €**.
2. **Coach entretien par offre = bloat à supprimer du cœur produit** : validé par les chiffres. **94 % à 97 %** des candidatures n'atteignent jamais l'entretien (Greenhouse 2025–2026 : **3,2 %** ; Huntr : **3,1 %–5,7 %**). Le Q&A texte est gratuit sur ChatGPT/Claude ; le coaching vocal IA coûte **$2,40–$28,80/utilisateur/mois** (détruit toute marge à 5–10 €). Au plus : fiche texte ultra-légère déclenchée *uniquement* quand une candidature passe au statut `Entretien`.
3. **Option « envoi automatique sans clic » = piège fatal en produit public** : à proscrire dans toute version hébergée/commerciale. L'envoi de masse convertit à **1,5 %–2,5 %** (LazyApply **2,1/5** Trustpilot, LoopCV **68 % en spam** sur IP partagée, Piston **~2,5–3,0/5** Trustpilot) contre **8 %–9,25 %** pour **11–20 candidatures ciblées** (Huntr 2025–2026). **90 %** des employeurs déclarent avoir rejeté de vrais candidats suspectés de spam IA (Greenhouse, 19 nov. 2026). De plus, un abus de quelques utilisateurs sur OAuth `gmail.send` menace la suspension du Client ID entier, et SIRENE ne fournit pas d'emails RH (deviner `rh@` dégrade la réputation Gmail ; scraper des emails nominatifs expose à la jurisprudence **CNIL Kaspr, 240 000 €**, déc. 2024).
4. **Ne pas cloner Piston en SaaS B2C à 9,99 €/mois** : économie cassée en France (budget discrétionnaire étudiant ~**50 €/mois** pour **1 300 €/mois** de coût de vie — UNEF/FAGE 2025–2026 ; churn naturel « j'ai trouvé mon stage » en 1–3 mois ; RevenueCat 2026 : **2,1 %** conversion freemium, ~**50 %** d'annulation mois 1 → LTV nette **11–18 €** < CAC payant).
5. **Le vrai créneau gagnant 2026 en France** : le **Décret n° 2026-168 (6 mars 2026)** a réduit l'aide apprentissage Bac+3/+5 à **750 €** pour les entreprises ≥250 salariés — soit **0 € net** après les **750 € obligatoires** de reste à charge CFA (Décret 2025-585) — tout en maintenant **2 000 € à 5 000 €** chez les **PME <250 salariés**. En parallèle, **65 %–74 %** des candidatures sur La Bonne Alternance partent en spontané, les stages ont progressé de **+13 %** (JobTeaser S1 2026), et le seuil d'achat public sans appel d'offres est monté à **60 000 € HT** (Décret 2025-1386, avril 2026).
   - **Cap clair en 3 étapes** : **(1)** Finir une **`v5.0` lean perso + OSS** (Zéro-CLI configurable dans le site + Radar continu 15–30 min + PWA mobile/partage + filtre PME `<250 sal.` Décret 2026-168 + kit Typst 1 page + envoi humain 1 tap, **0 € d'infra**) ; **(2)** Valider sur le terrain **avant de coder du SaaS multi-utilisateurs** (démarcher 15–20 CFA privés/bootcamps pour un pilote placement **1 500–2 500 €/promo** + tester l'organique sur un **Pass Saison unique 19 €/90 jours sans abonnement**) ; **(3)** Ne coder le multi-utilisateurs / facturation qu'après **2 pilotes signés** ou traction organique prouvée.

---

## 1. Contexte & Contraintes du projet

- **Socle vérifié (`v4.1.0`, AGPL-3.0-or-later)** : FastAPI + Pydantic v2 + SQLite WAL + compilation PDF pure-Rust **Typst** (1 page anti-hallucination + vérification ATS `pypdf`) + 34 969 communes françaises offline + connecteurs légaux (`France Travail`, `DINUM SIRENE`, `ATS publics` sans Workday, `CSP`, `La Bonne Alternance` strictement OSS non-commercial) + SPA React 19 responsive (`src/career_copilot/`).
- **Architecture actuelle** : mono-utilisateur local (`127.0.0.1:8765`, un seul `candidate-profile.json`, `AUTOPILOT_SEND=0`). Passer en SaaS hébergé multi-utilisateurs implique une refonte auth/isolation/RGPD et la désactivation commerciale de LBA (`COMMERCIAL_SAFE=1`).
- **Contraintes fondateur** : développeur solo, budget initial **0 €** (VPS EU ~5 €/mois possible uniquement si traction/revenus), besoin d'un outil immédiatement utilisable sur téléphone & PC sans terminal ni lignes `uv`.

---

## 2. Audit factuel des 3 hypothèses produit

### A. Veille continue 24/7 vs Agent de nuit à heure fixe
- **Avantage premier arrivé (vérifié / rapports terrain)** : postuler dans les **24–48 h** apporte **~+30 %** de réponses (Huntr) ; dans les **24–96 h** jusqu'à **8×** vs >10 jours (TalentWorks) ; dans les **10 min** après alerte jusqu'à **4×** (LinkedIn cité par Business Insider). Les recruteurs trient séquentiellement les 10–20 premiers profils qualifiés.
- **Faisabilité API officielles FR (vérifié)** :
  - **France Travail Offres v2** (`francetravail.io`) : **10 req/s** (recommandé ~3 req/s), pas de webhooks mais filtrage incrémental ISO-8601 `minCreationDate` (150 résultats/appel, plafond 3 150/requête).
  - **DINUM API Recherche d'Entreprises** (`recherche-entreprises.api.gouv.fr`) : **7 req/s par IP** (30 req/s par ASN), **aucun plafond journalier**, sans clé API.
  - **INSEE Sirene** (`api.insee.fr`) : **30 req/min** (0,5 req/s) — privilégier DINUM.
- **Décision** : **abandonner le batch nocturne à heure fixe** au profit d'un **radar continu silencieux toutes les 15–30 min** avec alertes prioritaires sur les offres fraîches à fort score.

### B. Envoi automatique (« auto-apply ») vs Validation humaine 1 tap
- **Conversion réelle** :
  - *Mass auto-apply* : LazyApply (**2,1/5** Trustpilot), LoopCV (**~1,5 %** de retours portails, jusqu'à **68 % en spam** sur IP partagée), Piston (**~2,5–3,0/5** Trustpilot sur ~50–60 avis — plaintes sur la reprise d'offres LBA gratuites et faible taux de retour).
  - *Candidatures ciblées avec CV adapté* : **Huntr (2025–2026)** mesure **5,71 %** d'entretiens vs **3,09 %** non adapté (**~1,85×–2×**) ; **11–20 candidatures ciblées** atteignent **8 %–9,25 %** vs **2,5 %** pour 100+ envois génériques.
  - *Mur anti-spam recruteurs* : **Greenhouse (*2026 Future of Hiring*, 19 nov. 2026)** — **90 %** des employeurs pensent avoir rejeté par erreur de vrais candidats jugés « spam IA » ; **86 %** ont durci leurs filtres. **Ashby** : volume ×3 (~300 candidatures/recrutement).
- **Délivrabilité, OAuth & Droit FR/UE (vérifié)** :
  - **Google Gmail API** : `gmail.send` **seul** (envoi uniquement, zéro lecture de boîte) est un scope **Sensitive** (**0 $ d'audit CASA**, mais vérification OAuth obligatoire + suivi des plaintes au niveau du *Client ID*). Ajouter *n'importe quel* scope de lecture/suivi (`gmail.readonly`, `gmail.modify`, `gmail.compose`) bascule en **Restricted** → audit **CASA annuel obligatoire** : **AL1/Tier 2 = $499–$855/an** (1–3 sem.), **AL2/Tier 3 = $3 600–$5 400+/an** (2–6 sem.).
  - **Règles Bulk Sender (Gmail/Yahoo fév. 2024, Outlook.com 5 mai 2025)** : seuil permanent à **5 000 emails/jour** par domaine racine, taux de plainte cible **<0,10 %**, plafond dur **≥0,30 %** → rejets `550 5.7.26` / `550 5.7.515`. Un domaine SaaS partagé est détruit par un seul utilisateur agressif.
  - **Légal FR/UE** : **CNIL Kaspr (5 déc. 2024)** — **240 000 € d'amende** (données publiques ≠ scrapables sans base légale ni information Art. 14 RGPD). **LinkedIn v. Proxycurl** — fermeture définitive le **4 juil. 2025**, injonction permanente le **25 juil. 2025**.
- **Décision** : **aucun envoi automatique sans validation humaine dans un produit public/hébergé**. Modèle cible prouvé (ex. **Simplify Copilot**, 4,9★ Chrome Store) : **préparation automatique continue + validation & envoi humain en 1 tap** (`mailto:` pré-rempli / copie kit / lien ATS direct). 3–5 candidatures ciblées/jour prennent <60 secondes à valider sans risque légal ni ban.

### C. Coach entretien IA par offre
- **Funnel réel** : **Greenhouse (*The Hire Standard*, 2025–2026)** : sur 1 000 candidatures, **32** décrochent un 1er entretien (**3,2 %**), **5** une embauche. **94 %–97 %** des offres consultées ne mènent jamais à un entretien.
- **Économie & concurrence** :
  - Les acteurs spécialisés fuient le B2C emploi : **Yoodli** (valorisation >300 M$) a pivoté vers le B2B Enterprise ; **Big Interview** vit sur les licences annuelles d'universités (700+ campus, $3k–$15k/an) ; **Final Round AI** (~150 $/mois, 2,8/5 Trustpilot) survit grâce à des conditions de remboursement très restrictives contre le churn éclair.
  - Le texte est gratuit via ChatGPT/Claude (~$0,04–$0,05/user/mois en API mini) ; le vocal temps réel coûte **$2,40–$6,00/mois** (`gpt-realtime-mini`) à **$8,40–$28,80/mois** (`gpt-realtime-2.1`) — marge négative sur un prix étudiant.
- **Décision** : **supprimer le coach entretien des cartes offres**. Garder uniquement, en option tardive à coût quasi nul, une fiche texte de révision générée *uniquement* quand l'utilisateur passe manuellement une candidature en statut `Entretien`.

---

## 3. Réalité du marché étudiant & alternance en France (2025–2026)

| Indicateur (Source primaire) | Chiffre vérifié | Impact produit |
|---|---|---|
| **Contrats d'apprentissage (DARES, 21 janv. & 27 fév. 2026)** | 2024 : **889 400** (+4 %) → 2025 : **846 700** (**-5 %**) ; ~59 % dans le supérieur | Première baisse depuis 2019 : la compétition étudiante s'intensifie |
| **Contrats pro (DARES)** | 2024 : **86 400** (-25 %) → 2025 : **81 800** (-5 %) | Marché en contraction |
| **Décret n° 2025-585 (1er juil. 2025)** | Reste à charge obligatoire **750 €** employeur pour Bac+3 à Bac+5 | Freine les recrutements Bac+3/+5 |
| **Décret n° 2026-168 (6 mars 2026, effet 8 mars–31 déc. 2026)** | **<250 sal.** : 5 000 € (CAP/Bac), 4 500 € (Bac+2), **2 000 €** (Bac+3/+5) · **≥250 sal.** : 2 000 €, 1 500 €, **750 € (= 0 € net)** · RQTH : 6 000 € | **Angle différenciant majeur** : cibler les **PME <250 salariés** où l'aide reste réelle |
| **Offres alternance vs stages (HelloWork/LBA 10 juin 2026 ; JobTeaser S1 2026)** | Offres alternance **-12 %** en 2025 (stabilisation S1 2026) ; candidatures **+15 %** ; offres de **stages +13 %** | Le multi-parcours Stage + Alternance est indispensable |
| **Marché caché (La Bonne Alternance T2–T3 2026)** | **3,73 M visites** (+66,6 %), **1,39 M candidatures** (+156,7 %), **65 %–74 %** en candidatures spontanées | Le marché caché PME est le canal #1 en volume et sous-exploité en qualité |
| **Ghosting (HelloWork, 17e enquête)** | **>66 %** des candidats sans aucune réponse | Justifie relances J+7 + qualité anti-hallucination |
| **Pouvoir d'achat étudiant (UNEF / FAGE 2025–2026)** | Coût de vie **1 300 €/mois** ; rentrée **3 240 €** ; ~**50 €/mois** de budget discrétionnaire total | Abonnement récurrent 9,99 €/mois structurellement fragile |
| **Seuil marché public sans appel d'offres (Décret 2025-1386, effet 1er avril 2026)** | Relevé de 40 000 € HT à **60 000 € HT** | Facilite la vente directe de pilotes aux écoles / CFA |

---

## 4. Matrice comparative des 4 options (passe adversariale)

| Critère | Option A : Clone Piston + Auto-Send (9,99 €/mois) | Option B : Radar continu + Kit + Auto-Send optionnel (OSS + Pass + CFA) | Option C : Wedge unique SIRENE <250 sal. + Kit Typst ATS | Option D (Gagnante maintenant) : Outil perso lean + OSS vitrine + Pré-vente terrain Option C |
|---|---|---|---|---|
| **Adéquation solo / budget 0 €** | Impossible (dette scrapers + SaaS + support) | Mauvaise (dispersion 3 business en parallèle) | Bonne si pas de multi-tenant prématuré | **Excellente (0 € burn, immédiat)** |
| **Risque légal & délivrabilité** | **Critique** (spam 0,30 %, CNIL Kaspr, CGU) | **Élevé** (suspension Client ID OAuth `gmail.send` + bounces SIRENE) | **Faible** (APIs officielles + envoi humain 1 tap) | **Minimal** (local-first + APIs officielles) |
| **Économie unitaire (FR)** | **Négative** (LTV 11–18 € < CAC) | Floue (diluée entre B2C et B2B) | **Forte en B2B2C CFA** (1,5k–5k €/an) ; modeste en Pass Saison 19 € | **0 € risque** avant preuve de paiement |
| **Failles critiques identifiées** | Churn 50 % M1, rejet IA 90 %, Trustpilot 2,5★ | Refonte SQLite → multi-tenant prématurée + pas d'emails RH dans SIRENE | Dernier kilomètre contact PME + abandon des offres fraîches (+13 % stages) | Plafond 0 € tant qu'il n'y a pas de démarchage CFA / contenu organique |
| **Verdict Red-Team** | **REJET FERME** | **REJET (trop dispersé + piège auto-send)** | **MEILLEURE THÈSE COMMERCIALE (après pré-vente)** | **#1 MAINTENANT (base d'exécution + tremplin vers C)** |

---

## 5. Risques & incertitudes ouvertes (et plus petit test pour lever chaque doute)

1. **Dernier kilomètre SIRENE (absence d'emails RH)** : DINUM donne SIRET, NAF, effectif, adresse — pas le mail du dirigeant/RH. *Test minimal* : ajouter dans l'app un bouton « Contact rapide PME » (recherche site officiel / page recrutement / dirigeants + script court téléphone/formulaire) et mesurer ton propre taux de réponse sur 20 PME `<250 salariés`.
2. **Appétit réel des CFA privés & bootcamps pour un pilote payant** : pas de données publiques sur les prix réels Grimp/Seekube. *Test minimal (0 ligne de code SaaS)* : envoyer 15–20 démos ciblées à des *Responsables Relations Entreprises* de CFA privés en proposant un pilote 1 promo (liste PME `<250 sal.` éligibles Décret 2026-168 + dossiers CV Typst ATS + export suivi).
3. **Conversion organique B2C d'un Pass Saison unique (19 € / 90 jours)** : aucune étude primaire FR sur ce format précis. *Test minimal* : 1 page de pré-inscription + 5 posts/vidéos sur l'angle « Décret 2026-168 : pourquoi les grands groupes ne prennent plus d'alternants Bac+3/+5 et comment cibler les PME <250 sal. ».
4. **Licence commerciale API La Bonne Alternance** : contradiction mineure entre Licence Ouverte Etalab 2.0 et clauses non-lucratives sur certains services LBA. *Action* : garder `COMMERCIAL_SAFE=1` (sans LBA) sur toute offre payante tant que les CGU verbatim de l'endpoint ne sont pas validées par écrit.

---

## 6. Feuille de route définitive recommandée (pour arrêter de tourner en rond)

### Phase 1 — `v5.0` Lean « Always-On Mobile & Zéro-CLI » (maintenant, 0 €)
Objectif : **zéro terminal au quotidien pour toi (PC + téléphone) ET démo commerciale/OSS irréprochable**, sans coder un seul bloc SaaS multi-utilisateurs prématuré.
1. **Réglages 100 % dans le site** (plus besoin d'éditer `.env` ni de taper des flags `uv`) : profil, parcours en 1 tap (Stage / Alternance / Job étudiant / Indépendant), clés API France Travail/IA stockées en `0600`, réglage du radar continu, + `docker compose up -d` prêt pour accès téléphone (LAN/Tailscale).
2. **Radar continu silencieux (15–30 min)** sur APIs officielles gratuites (France Travail incrémental, ATS publics, CSP, SIRENE) — remplace l'idée d'un batch nocturne à heure fixe.
3. **Filtre natif PME `<250 salariés` & calculateur d'aides Décret 2026-168** + aide au « dernier kilomètre » PME (accès rapide site/carrières/LinkedIn + pitch chiffré adapté au niveau d'études).
4. **PWA mobile installable + Partage natif (`Web Share Target`) + Envoi humain 1 tap** (`mailto:` / copie kit / lien offre — **zéro auto-send aveugle, zéro coach entretien sur les cartes**).

### Phase 2 — Validation marché (3 semaines, 0 € de pub, 0 ligne de code SaaS)
- Démarcher **15–20 CFA privés / bootcamps** avec la démo `v5.0` (objectif : **2 pilotes signés à 1 500–2 500 €**).
- Publier la `v5.0` sur GitHub + contenu organique FR autour du filtre PME `<250 sal.` / CV Typst 1 page gratuit.

### Phase 3 — Déploiement SaaS / B2B2C (uniquement si Phase 2 déclenche)
- **Si 2 CFA signent** → construire le tableau multi-promo CFA (multi-tenant, `COMMERCIAL_SAFE=1`, dual-licensing commercial AGPL).
- **Si traction organique B2C forte** → déployer un **Pass Saison unique 19 €/90 jours** (zéro abonnement, zéro auto-send, zéro OAuth Gmail à risque) sur VPS EU ~5 €/mois.

---

## 7. Sources primaires vérifiées

- **Marché alternance & décrets France (2025–2026)** :
  - DARES Résultats n° 3 (21 janv. 2026 — apprentissage 2024 : 889 400) & séries longues DARES (27 fév. 2026 — apprentissage 2025 : 846 700, -5 %) : `travail-emploi.gouv.fr`
  - Décret n° 2025-174 (22 fév. 2025), Décret n° 2025-585 (27 juin 2025 — reste à charge 750 €), Décret n° 2026-168 (6 mars 2026 — modulation <250 / ≥250 salariés et niveaux 3–7), Décret n° 2025-1386 (29 déc. 2025 — seuil marchés publics 60 000 € HT au 1er avril 2026) : `legifrance.gouv.fr` (`JORFTEXT000050965319`)
  - La Bonne Alternance (statistiques T2–T3 2026 : 3,73 M visites, 1,39 M candidatures, 65–74 % spontanées) : `https://labonnealternance.apprentissage.beta.gouv.fr/statistiques`
  - Baromètre HelloWork / LBA (10 juin 2026) & analyse JobTeaser S1 2026 : `hellowork.com`, `jobteaser.com`
  - Pouvoir d'achat étudiant 2025–2026 : UNEF (`unef.fr`), FAGE ICDR (`fage.org` / `lafinancepourtous.com`)
- **Conversion, auto-apply & employeurs (2025–2026)** :
  - Greenhouse *2026 Future of Hiring Employer Report* (19 nov. 2026) : `https://www.prnewswire.com/news-releases/nine-in-ten-employers-believe-theyve-turned-away-real-candidates-as-ai-floods-job-applications-302313885.html`
  - Greenhouse *The Hire Standard* (2025–2026) : `greenhouse.com`
  - Huntr *Job Search Trends Reports* (2025–2026) : `huntr.co`
  - Ashby Talent Trends (2025–2026) : `ashbyhq.com`
- **OAuth, délivrabilité, droit & APIs publiques** :
  - Google Gmail API Scopes (`gmail.send` Sensitive vs Restricted) : `https://developers.google.com/workspace/gmail/api/auth/scopes`, `https://support.google.com/cloud/answer/13463073`
  - App Defense Alliance CASA (AL1/AL2) : `https://appdefensealliance.dev/casa`
  - Gmail/Yahoo Bulk Sender Guidelines (`support.google.com/mail/answer/81126`) & Microsoft Outlook.com (mai 2025)
  - CNIL Prospection (`cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique`) & décision **Kaspr** (5 déc. 2024, 240 000 €) : `cnil.fr`
  - LinkedIn v. Nubela / Proxycurl (plainte 24 janv. 2025, fermeture 4 juil. 2025, injonction 25 juil. 2025) : `https://dockets.justia.com/docket/california/candce/3:2025cv00828/433145`, `https://ninjapear.com/blog/proxycurl-shuts-down/`
  - France Travail API v2 (`francetravail.io` / `data.gouv.fr`) & DINUM API Recherche d'Entreprises (`recherche-entreprises.api.gouv.fr`)
- **Benchmarks SaaS, churn & acteurs** :
  - RevenueCat *State of Subscription Apps 2026* (`revenuecat.com`), ChartMogul (`chartmogul.com`)
  - Piston (`ton-piston.com` — MCZ HOLD., SIREN `979 926 490`, Trustpilot ~2,5–3,0/5), Wapply (`wapply.io`), Simplify (`ycombinator.com/companies/simplify`), Teal (`refreshmiami.com/teal-raises-7-5m-to-expand-ai-powered-career-platform/`), Huntr (`stripe.com/customers/huntr`), Reactive Resume (`https://github.com/reactive-resume/reactive-resume`), CareerBuilder + Monster Chapter 11 (24 juin 2025, `hrdive.com`), OpenAI / Mistral / Anthropic / Google AI pricing (`openai.com`, `mistral.ai`, `anthropic.com`, `ai.google.dev`).
