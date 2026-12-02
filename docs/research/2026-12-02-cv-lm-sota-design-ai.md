# État de l’art 2025–2026 : Design de CV & Lettres de motivation A4 (Typst, Typographie, ATS France & Workflows IA)

**Date :** 2026-12-02  
**Périmètre :** `career-copilot-fr` (Python `>=3.12`, FastAPI, SQLite WAL, `typst==0.15.2`, A4 France, budget `0 €`, zéro PII, hôte 7,6 GiB RAM)

> **Niveaux de preuve utilisés dans ce rapport :**
> - **[Vérifié — source primaire]** : documentation officielle, dépôt GitHub, note de version, article scientifique ou enquête datée avec URL.
> - **[Consensus / Retour terrain]** : convergence des guides RH français (APEC, France Travail, Welcome to the Jungle, Cadremploi) ou retours d'ingénierie documentés.
> - **[Non vérifié / Incertain]** : donnée non consultable directement ou absente des sources indexées.

---

## 1. TL;DR

Nos précédents CV et lettres de motivation souffraient de **5 défauts structurels identifiés par la littérature typographique, les moteurs OSS de référence et les études 2024–2026** :

1. **Choix typographique daté :** `Open Sans` (conçue en 2011 pour les écrans Android/web, 8–12 % plus large horizontalement, sans axe de taille optique `opsz`) + `Caladea` (clone de Cambria) donnent un rendu « formulaire / Word ». Les références print 2025–2026 (`RenderCV v2.8`, `brilliant-cv`, `modern-cv`, *Practical Typography*) utilisent **`IBM Plex Sans / Serif`**, **`Source Sans 3 / Source Serif 4`**, **`Inter v4.1`** ou **`XCharter`**.
2. **Piège Typst `par.leading` vs CSS `line-height` :** **[Vérifié — source primaire]** dans Typst, `par.leading` désigne l’espace *entre* `bottom-edge` et `top-edge`, et non la distance ligne à ligne (`Baseline = (top-edge - bottom-edge) + leading`). Sans figer `#set text(top-edge: 0.8em, bottom-edge: -0.2em)` ni respecter un ratio **espace avant titre = 2,2× à 3× espace après titre**, le rythme vertical paraît écrasé en haut et disjoint.
3. **Bandeau latéral bleu marine plein (`62–65 mm`) contre-productif :** style « Canva 2016 », texte réduit à ~`50 mm` (24–28 car./ligne → coupures disgracieuses d’URLs et de mots français), halo à l’impression laser et risque de croisement de colonnes dans les parseurs géométriques legacy (Workday/Taleo). Le **1 colonne éditorial** (façon RenderCV Classic / Engineering) est le **meilleur défaut** en France (Tech/IT & grands comptes), complété par une **variante 2 colonnes asymétrique à fond clair très léger** (`#F5F6F8`, `52–56 mm`, encre sombre).
4. **Lettre A4 mal proportionnée :** ~200 mots en `10 pt` avec marges `17 mm` flottent dans la moitié supérieure de la feuille. La géométrie éditoriale française (AFNOR NF Z 11-001 + proportion optique) exige marges **`25 mm` gauche/droite** (`160 mm` = 68–74 CPL), **`22–25 mm` haut/bas**, corps **`10.5–11 pt`** serif/éditorial, interlignage **`142–145 %`** (`leading: 0.42em–0.45em` avec boîte `1.0em`), et normalisation orthotypographique française (`U+202F` avant `; ! ? »` et après `«`, `U+00A0` avant `:`, absente de Typst `lang: "fr"` d’après les issues `#1920` et `#4674`).
5. **Pipeline IA « 1 seul appel JSON (CV + Lettre) » sous-optimal :** **[Vérifié — source primaire]** Tam et al. (EMNLP 2024, `arXiv:2408.02442`) démontrent que contraindre un LLM au format JSON dégrade le raisonnement et la prose ; Indukuri et al. (juil. 2026, `arXiv:2607.01457`) mesurent **2,48 à 5,36 hallucinations par CV** sans garde-fous multi-couches (79–89 % par contamination inter-domaines). Pour l’API comme pour le Pont ChatGPT/Claude/Le Chat, il faut **séparer Sélection/Plan (structuré) de la Rédaction (texte libre)**, utiliser des **substituts cohérents** (`SurrogateShield`, `arXiv:2606.29567`) au lieu de `[ENT_VILLE_1]`, et adopter des **balises simples ou Canvas/Artifact** plutôt qu’un gros JSON à copier-coller.

---

## 2. Contexte & Contraintes

- **Pile technique vérifiée (`pyproject.toml` & environnement) :** Python `>=3.12`, FastAPI/Uvicorn, Pydantic v2, SQLite WAL, **`typst==0.15.2`** (compilateur Rust embarqué, < 50 Mo, 0 daemon).
- **Capacités Typst disponibles dans `0.15.x` [Vérifié — source primaire] :**
  - Depuis Typst `0.14.0` (24 oct. 2025) : backend PDF `krilla` avec **Tagged PDF activé par défaut** (ordre logique `/StructTreeRoot` préservé sur `#columns()` et `#grid()`) et conformité **PDF/UA-1** optionnelle.
  - Depuis Typst `0.15.0` (15 juin 2026) : support natif des **polices variables (`variations`)** et instanciation automatique de l’axe **`opsz`** selon `size`.
- **Contraintes matérielles et produit :** hôte i7-8550U (4C/8T), 7,6 GiB RAM, budget `0 €`, aucun daemon lourd (pas de Chromium/Gotenberg/TeX Live 4–8 Go), export OSS strictement zero-PII, format **A4 (`210 × 297 mm`)** pour la France (stages, alternances, jobs étudiants).

---

## 3. Matrices de comparaison

### 3.1 Moteurs de rendu PDF OSS

| Moteur | Langage / Stack | Empreinte disque & RAM | Contrôle A4 & Pagination | ATS / PDF Tagging | Verdict pour `career-copilot-fr` |
|---|---|---|---|---|---|
| **Typst natif (`>=0.15`, `typst-py`)** **[Vérifié]** | Rust + Python wheel | `< 50 Mo`, quelques dizaines de Mo RAM, compilation en ms, 0 daemon | Précision sub-millimétrique, `breakable: false`, polices variables + `opsz` | **Tagged PDF par défaut** (`krilla`, Typst `>=0.14`) + PDF/UA-1 | **À garder absolument** (le problème venait de nos templates & polices, pas de Typst) |
| **RenderCV `v2.8`** **[Vérifié]** (MIT) | Python + Jinja2 + Typst + `rendercv-fonts` (MIT) | Léger (embarque Typst + 17 familles de polices) | Excellent : 9 thèmes éprouvés, `allow_page_break: false` | Hérite de Typst | **Blueprint de design idéal** (CLI non garantie stable en tant que lib interne ; ne couvre pas nos normes lettres FR) |
| **Awesome-CV** **[Vérifié]** (CC BY 4.0) | LaTeX / LuaLaTeX | **4–8+ Go** (TeX Live), 100–300 Mo RAM, multi-passes lentes | Précision sub-millimétrique | Tagging faible par défaut ; ligatures d’icônes risquées | Trop lourd pour déploiement local léger / Docker |
| **Reactive Resume `v6.x`** **[Vérifié]** (MIT) | Node / TanStack / Postgres / WASM | **1–2 Go RAM** (full-stack web) | Pagination CSS fragile selon navigateur | Correct en HTML/PDF simple | Incompatible avec l’architecture zéro-daemon |
| **JSON Resume (`resume-cli`)** **[Vérifié]** (MIT) | Node + Handlebars + Puppeteer/Chrome | **300–800 Mo RAM** par export Chromium | `@page` CSS fragile, thèmes souvent US Letter | Variable selon thème | Utile uniquement pour s’inspirer du schéma de données |

### 3.2 Polices open-source pour l’impression A4 en français

| Famille | Licence | Graisses clés & Italiques | Variable / `opsz` | Chiffres tabulaires (`tnum`) | Verdict A4 France (CV & Lettre) |
|---|---|---|---|---|---|
| **Source Sans 3 / Source Serif 4** **[Vérifié]** | SIL OFL-1.1 | ExtraLight 200 → Black 900 + vrais italiques | **Oui** (`Source Serif 4` a `opsz` 8–60 ; VF ~584–1000 KB) | Oui (`tnum`) | **Top 1 éditorial / polyvalent** (utilisée par `RenderCV classic`, `brilliant-cv`, `modern-cv`) |
| **IBM Plex Sans / IBM Plex Serif** **[Vérifié]** | SIL OFL-1.1 (`v6.4.0`) | 8 graisses incl. **Text (450)** & **Medium (500)** + italiques | Variable `wght`/`wdth` (pas d’`opsz`) | Oui (`tnum`) | **Top 1 Tech / Ingénieur / Moderne** : Text 450 & Medium 500 évitent l’effet pâle à 300 DPI |
| **Inter (`v4.1`)** **[Vérifié]** | SIL OFL-1.1 | Thin 100 → Black 900 + italiques | **Oui** (`wght` + `opsz` 14–32 ; `InterVariable.ttf` = 880 KB) | Oui (`tnum`, 147+ langues) | **Excellent CV produit/tech dense** ; à associer à une serif (`Source Serif 4` / `Charter`) pour la lettre |
| **Charter / XCharter** **[Vérifié]** | Bitstream / OFL-TeX | 4 styles (+ petites capitales sur XCharter) | Statique | Oui sur XCharter | **Référence print n°1 de Butterick** (`300 DPI`), mais limitée à 4 styles (pas de SemiBold) |
| **Open Sans** **[Vérifié]** | SIL OFL-1.1 | 6 graisses + italiques | Variable (pas d’`opsz`) | Oui | **À éviter** : chasse 8–12 % plus large (retours à la ligne forcés), look générique web 2011 |
| **Carlito** **[Vérifié]** | SIL OFL-1.1 | **2 graisses seulement** (400, 700) | Statique | Oui | **À éviter** : clone de Calibri Word 2007, absence de Medium/SemiBold |

### 3.3 Workflows IA / ChatGPT (CV & Lettre de motivation)

| Approche | Qualité rédactionnelle | Taux d’hallucination / risque | Expérience utilisateur (Pont ChatGPT / API) | Verdict |
|---|---|---|---|---|
| **Appel unique tout-JSON** (actuel) | Dégradée (Tam et al., EMNLP 2024 : le mode JSON pénalise raisonnement et fluidité) | Élevé sans multi-couches (2,48–5,36/CV brut) ; JSON fragile à copier-coller | Pénible pour un étudiant dans ChatGPT/Le Chat | **À remplacer** |
| **Pipeline 4 étapes (Plan JSON → Rédaction libre → Audit déterministe)** **[Vérifié — littérature LLM]** | Naturelle, non-récitée, structurée Vous/Moi/Nous | Chute à **0,04–0,24/CV** avec vérifs temporelles/domaine/chiffres (Indukuri et al., 2026) | API 1-clic haute qualité | **Standard cible API** |
| **Pont 2 tours / Balises simples (`<<<LETTRE>>>`) + Canvas** **[Consensus + Pratique]** | Très élevée (l’IA écrit en prose libre ou Canvas sans contrainte JSON) | Contrôlée par diagnostic préalable + relecture HITL + substituts typés (`SurrogateShield`) | Zéro erreur de syntaxe JSON, édition inline naturelle | **Standard cible Pont gratuit** |
| **Hors-ligne guidé (sélection puces + 3 blocs)** **[Consensus]** | Sobre, 100 % authentique si l’étudiant choisit son angle | **0 % d’hallucination**, 0 clonage IA | Ultra-rapide, 0 € | **Base déterministe saine** |

---

## 4. Analyses approfondies

### 4.1 Ce qui rend un CV Typst « niveau designer » (mesures vérifiées)

L’analyse croisée de **RenderCV `v2.8`** (`classic`, `engineeringresumes`), **Awesome-CV**, **`brilliant-cv` (`v4.1.1`)**, **`modern-cv` (`v0.10.0`)**, **Butterick** et **Bringhurst** converge sur **8 règles chiffrées** :

1. **Échelle typographique stricte à 4 niveaux :**
   - Nom : **`22–30 pt`** Bold (RenderCV `30 pt`, Awesome-CV `32 pt`), `tracking: -0.01em` à `0 pt`.
   - Titre cible / Accroche : **`10.5–11.5 pt`**, Medium (`500`) ou SemiBold (`600`).
   - Titres de section : **`11–14 pt`** Titre Casse SemiBold/Bold (`RenderCV: 1.4em = 14 pt`), **ou** **`9.5–10.5 pt`** MAJUSCULES avec **`tracking: 0.08em–0.10em`** (règle Butterick +5 à +12 %).
   - Corps & puces : **`9.5–10 pt`** (jamais `11–12 pt` façon Word) ; dates/métadonnées : **`8.5–9 pt`** en `number-width: "tabular"`.
2. **Hiérarchie d’encre en 3 gris + 1 accent unique :**
   - Pas de `#000000` brut uniforme ni d’encadrés lourds : `#111827` / `#222222` (titres d’entrées), `#333333` (corps), `#5D5D5D` (dates/lieux), et **1 couleur d’accent sobre** (`#004F90` RenderCV ou `#1E3A5F` ardoise) réservée au nom, aux titres de section, aux filets fins (`0.5 pt`) et aux liens.
3. **Rythme vertical asymétrique (Loi de proximité) :**
   - Espace **avant** un titre de section = **2,2× à 3×** l’espace **après** (`space_above: 12–14 pt`, `space_below: 4–5 pt` ; RenderCV `5 mm` / `3 mm`).
   - Écart entre deux entrées d’expérience : **`7–10 pt`** (`0.8em–1.2em`) ; entre puces d’une même entrée : **`2–3.5 pt`** (`0–0.35em`).
4. **Règle d’interlignage Typst exacte (`par.leading`) :**
   - Dans Typst (`https://typst.app/docs/reference/model/par/`), fixer :
     ```typst
     #set text(top-edge: 0.8em, bottom-edge: -0.2em) // boîte de ligne = exactement 1.0em
     #set par(leading: 0.32em, spacing: 0.55em)        // = 132% baseline-to-baseline
     ```
   - Sur bords par défaut (`cap-height` / `baseline`), viser `leading: 0.56em–0.60em` pour un CV (RenderCV utilise `0.6em`) et ne jamais monter à `1.2em+`.
5. **Marges A4 & Justification / Mesure (CPL) :**
   - Marges A4 : **`15–18 mm`** (RenderCV `0.7in = 17.78 mm`, Awesome-CV `14 mm` latéral). Largeur utile `174–180 mm` → **65–75 car./ligne** (idéal Bringhurst : `66 CPL`).
   - Blocs d’entrée atomiques : `#block(breakable: false)[...]` (`entries.allow_page_break: false` dans RenderCV).
   - Colonne fixe à droite pour dates/lieux (`38–42 mm`, RenderCV `4.15 cm`), jamais de collision avec un intitulé long.
6. **Architecture 1 colonne par défaut + 2 colonnes à fond clair :**
   - Une barre latérale bleu marine foncée (`62–65 mm`) ne laisse que `~50 mm` d’écriture utile (24–28 CPL), provoque un halo blanc sur foncé à l’impression, et expose aux croisements horizontaux dans Workday/Taleo.
   - **Alternative moderne 2 colonnes :** barre latérale étroite **`52–56 mm`** sur fond gris/crème très doux (`#F5F6F8` ou `#F7F6F2`) avec filet `0.5 pt` et **encre sombre** (zéro halo, lisible en N&B, colonne principale `126–132 mm` ≈ `62–66 CPL`).

### 4.2 Géométrie A4 & normes françaises pour la Lettre de Motivation

- **AFNOR NF Z 11-001 (juillet 1982) [Vérifié] :** marges latérales `>= 20 mm` ; bloc destinataire en haut à droite (`105–110 mm` du bord droit, ~`45–50 mm` du haut) ; lieu et date avec mois en minuscule (*Lyon, le 2 décembre 2026*) ; `Objet :` au-dessus de la formule d’appel.
- **Équilibre optique sur A4 (`210 × 297 mm`) pour 180–260 mots [Vérifié — Bringhurst / Butterick / calcul A4] :**
  - **Marges :** `25 mm` gauche/droite (largeur texte **`160 mm`** = **`68–74 CPL`**, idéal éditorial), `22–25 mm` haut/bas (hauteur utile `247–253 mm`).
  - **Corps :** **`10.5–11 pt`** (`IBM Plex Serif` ou `Source Serif 4`), interlignage **`142–145 %`** (`leading: 0.42em–0.45em` avec `top-edge: 0.8em, bottom-edge: -0.2em`), `par(spacing: 1.05em–1.2em)`.
  - **Budget vertical cible (`~216–245 mm` sur `250 mm`, soit ~78–85 % de remplissage optique sans jamais déborder) :**
    - En-tête candidat (écho visuel du CV) : `22–26 mm`
    - Bloc destinataire + date : `28–34 mm` (avec `8–10 mm` d’air au-dessus)
    - Ligne `Objet :` : `24–28 mm` (`10–12 mm` avant et après)
    - Formule d’appel + 3–4 paragraphes (180–260 mots) : `115–140 mm`
    - Formule de politesse + `14–18 mm` d’espace signature + nom : `26–32 mm`
- **Orthotypographie française en Typst [Vérifié — `typst/typst` issues `#1920`, `#4674`] :** Typst `lang: "fr"` gère césure et guillemets, mais n’insère pas automatiquement l’espace fine insécable (`U+202F`) avant `; ! ? »` (et après `«`) ni l’espace insécable (`U+00A0`) avant `:`. À injecter côté Python avant compilation.
- **Références Typst Universe :** `@preview/formalettre:0.3.1` (correspondance formelle FR) et `@preview/letter-pro:3.0.0` (grille DIN 5008).

### 4.3 Réalité recruteurs & ATS en France (2024–2026)

- **Chiffres clés France [Vérifié — HelloWork oct. 2026 & APEC mai 2025 / mai 2026] :**
  - HelloWork (oct. 2026) : **61,8 %** des candidats doutent qu’un humain lise leur CV, mais seuls **8,5 %** des recruteurs utilisent l’IA pour trier les CV (l’usage n°1 à **81,1 %** est la rédaction d’annonces). Côté candidats, **~60–61 %** utilisent l’IA générative (dont **65–73 %** pour les lettres et **37–58 %** pour les CV) ; **~66 %** des recruteurs constatent une standardisation des candidatures ; tri initial **6–10 s**, lecture shortlist **30 s–1 min** ; **~1/3** des recruteurs jugent la lettre importante/très importante.
  - APEC (mai 2026) : **31 %** des cadres utilisent l’IA dans leur recherche (doublé depuis fin 2024 à 15 %). APEC (mai 2025) : **50 %** des grandes entreprises utilisent un ATS/SIRH et **~50 %** demandent encore formellement une lettre.
- **Mythes vs Réalité ATS [Vérifié — docs Workday, Greenhouse, Lever, Teamtailor, Flatchr] :**
  - Les ATS **ne rejettent pas automatiquement par « score secret de mise en page »**. Les vraies causes d’échec sont : (1) questions éliminatoires (permis, dates, niveau), (2) PDF aplatis sans couche texte, (3) taille `> 2,5 Mo` (Greenhouse), (4) contacts placés dans les headers/footers PDF, (5) texte blanc caché (détecté par Teamtailor), (6) **parseurs géométriques legacy (Workday, Taleo)** qui mélangent gauche et droite sur un CV 2 colonnes même si Typst `>=0.14` émet un Tagged PDF.
- **Ce qui sépare une lettre Top 1 % d’une lettre rejetée « ChatGPT » en France [Consensus APEC / WTTJ / France Travail] :**
  - **Longueur :** **200–280 mots** (3–4 paragraphes aérés) pour stage/alternance grands comptes ; **120–160 mots** en pitch direct pour startup ou job étudiant.
  - **Structure `Vous / Moi / Nous` authentique :**
    1. *Vous* : 1 fait réel et spécifique de l’annonce/entreprise (jamais *« C’est avec un vif intérêt… »* ni *« entreprise leader en constante évolution »*).
    2. *Moi* : 1–2 preuves concrètes chiffrées qui **complètent** le CV sans jamais le réciter chronologiquement.
    3. *Nous* : apport dès la semaine 1 + **logistique exacte** (rythme d’alternance, dates/durée de stage, ou créneaux horaires + mobilité pour job étudiant) + appel à l’échange simple (*« Disponible cette semaine pour un échange de 15 minutes »*).

### 4.4 Architecture IA / ChatGPT de pointe (2025–2026)

1. **Pourquoi séparer Plan structuré et Rédaction libre :** Tam et al. (EMNLP 2024, `arXiv:2408.02442`) montrent une baisse nette sur `gpt-4o-mini` GSM8K (`94,57 %` libre → `86,95 %` JSON mode contraint). L’extraction d’exigences et la sélection d’expériences doivent être en JSON/Pydantic, tandis que **la rédaction de la lettre doit se faire en prose libre (SANS `json_mode`)** avec une paire contrastive ❌/✔️ de style français.
2. **Défense anti-hallucination en 5 couches (`arXiv:2607.01457`, Indukuri et al., juil. 2026) :** Réduit les hallucinations de **2,48–5,36** par CV à **0,04–0,24** via : validation temporelle, détection déterministe de contamination inter-domaines, invariants structurels, ancrage prompt et vérificateur final.
3. **Sécurité Prompt Injection (OWASP LLM01:2025 & Zhang et al., USENIX Security mai 2026, `arXiv:2605.28999`) :** Des annonces ou CV peuvent contenir des instructions cachées ; l’extraction de l’offre doit être sans outil (`zero-tool`) et isolée par balises XML (`<untrusted_job_offer>`).
4. **Pseudonymisation sémantique (`SurrogateShield`, `arXiv:2606.29567`, juin 2026) :** Remplacer les entités par des **substituts réalistes typés** (ex. `Entreprise A (PME cloud, Lyon)` au lieu de `[ENT_1]` / `[ENT_VILLE_1]`) préserve le genre grammatical, les prépositions (*à/chez/en*) et la fluidité de la réponse LLM avant réhydratation locale.
5. **Pont ChatGPT / Claude / Le Chat sans friction :** Remplacer le gros prompt JSON par un **flux en 2 tours** (ou un format à **balises simples `<<<CV_TITRE>>>`, `<<<CV_ACCROCHE>>>`, `<<<LETTRE>>>`**) + invite **Canvas / Artifact** pour que l’utilisateur puisse éditer une phrase inline avant de coller.

---

## 5. Risques & Incertitudes ouvertes

- **[Non vérifié]** Tailles exactes en Ko des fichiers statiques individuels pour `IBM Plex`, `Source Sans 3`, `XCharter` et `EB Garamond` (seuls `InterVariable.ttf` = 880 KB et `SourceSerif4Variable` = 584–1000 KB ont été vérifiés directement).
- **[Non vérifié]** Valeurs exactes codées en dur dans `lib.typ` de `brilliant-cv` v4.1.1, `modern-cv` v0.10.0 et `neat-cv` v1.2.0 (non clonés dans cette passe) ainsi que la licence exacte de `@preview/formalettre:0.3.1`.
- **[Non vérifié]** Aucune étude A/B contrôlée publiée en 2025–2026 ne mesure spécifiquement le gain exact de taux d’entretien en stage/alternance en France entre prompt single-shot et multi-étapes ; la recommandation repose sur la synthèse des travaux pair-évalués LLM + enquêtes APEC/HelloWork.
- **Plus petit test de validation recommandé avant refonte :** générer un **prototype côte à côte** sur le profil fictif `Alex Martin` avec : (1) un CV 1-colonne éditorial en `Source Sans 3` + `Source Serif 4` (ou `IBM Plex`), (2) une variante 2-colonnes fond clair `#F5F6F8` (`54 mm`), et (3) une lettre AFNOR `25 mm` / `10.5 pt` / `142 %`, puis comparer les PNG 150 DPI côte à côte avec l’existant.

---

## 6. Prochaine étape recommandée

1. **Valider le virage typographique & géométrique par un prototype visuel comparatif** :
   - Remplacer `Open Sans` + `Caladea` par **`IBM Plex Sans` + `IBM Plex Serif`** ou **`Source Sans 3` + `Source Serif 4`** (licence SIL OFL 1.1, ou via `rendercv-fonts` MIT).
   - Appliquer `#set text(top-edge: 0.8em, bottom-edge: -0.2em)` et les ratios d’espacement RenderCV/Butterick (`space_above = 2.5× space_below`, `breakable: false`).
   - Passer le **1 colonne éditorial** en template par défaut ATS-safe, et transformer le 2 colonnes en **sidebar claire `54 mm`** (`#F5F6F8`, encre sombre).
   - Refondre `letter_fr.typ` sur la géométrie AFNOR (`25 mm`, `10.5–11 pt`, `142–145 %`, remplissage optique ~78–85 %) + normalisation des espaces fines françaises (`U+202F` / `U+00A0`).
2. **Moderniser le pipeline IA & le Pont ChatGPT** :
   - Découpler Sélection/Plan (JSON) de la Rédaction (texte libre) dans `composer.py`.
   - Passer `build_bridge_prompt` à des balises simples (`<<<LETTRE>>>`) / mode 2 tours + substituts cohérents zéro-PII (corriger le masquage `[ENT_VILLE_1]` sur `"Lyon"`).

---

## 7. Sources vérifiées

### Moteurs, Templates & Typographie
- RenderCV (`v2.8`, MIT) & `ClassicTheme` specs : https://github.com/rendercv/rendercv · https://docs.rendercv.com · https://docs.rendercv.com/api_reference/schema/models/design/classic_theme
- `rendercv-fonts` (MIT) : https://github.com/rendercv/rendercv-fonts · https://pypi.org/project/rendercv-fonts/
- Typst docs (`par`, `text`, `list`, `smartquote`), releases (`0.14.0`–`0.15.0`), issues françaises (`#1920`, `#4674`) : https://typst.app/docs/reference/model/par/ · https://typst.app/docs/reference/text/text/ · https://github.com/typst/typst/releases · https://github.com/typst/typst/issues/1920 · https://github.com/typst/typst/issues/4674
- Typst Universe packages : `brilliant-cv` (https://github.com/yunanwg/brilliant-CV), `modern-cv` (https://github.com/ptsouchlos/modern-cv), `neat-cv` (https://github.com/dialvarezs/neat-cv), `basic-resume` (https://github.com/stuxf/basic-typst-resume-template), `chicv` (https://github.com/skyzh/chicv), `formalettre` (https://github.com/Brndan/formalettre), `letter-pro` (https://github.com/Sematre/typst-letter-pro)
- Fondations typographiques : Matthew Butterick, *Practical Typography* (https://practicaltypography.com/) ; Robert Bringhurst, *The Elements of Typographic Style* ; AFNOR NF Z 11-001 (juillet 1982)
- Polices OFL : IBM Plex (https://github.com/IBM/plex), Adobe Source Sans 3 / Serif 4 (https://github.com/adobe-fonts/source-sans, https://github.com/adobe-fonts/source-serif), Inter v4.1 (https://github.com/rsms/inter), Libertinus (https://github.com/alerque/libertinus)

### Recrutement France & ATS
- HelloWork — *17ᵉ enquête annuelle* (oct. 2026) : https://www.helloworkplace.fr/ · https://www.hellowork-group.com/
- APEC — *Les cadres et l’IA* (mai 2026) : [PDF APEC mai 2026](https://corporate.apec.fr/files/live/sites/corporate/files/Nos%20etudes/Nos%20etudes%202026/Cadres-et-IA-mai-2026.pdf)
- APEC — *Pratiques de recrutement de cadres 2025* (mai 2025, étude annuelle APEC sur `corporate.apec.fr`)
- TheLadders Eye-Tracking Study (2018) : https://www.theladders.com/static/images/basicSite/pdfs/TheLadders-EyeTracking-StudyC2.pdf

### IA, Grounding, Sécurité & Pseudonymisation
- Tam et al., *"Let Me Speak Freely?"* (EMNLP 2024) : https://arxiv.org/abs/2408.02442
- Indukuri et al., *"Grounded Optimization"* (juil. 2026) : https://arxiv.org/abs/2607.01457
- Zhang et al., *"Indirect Prompt Injection in Resumes"* (USENIX Security, mai 2026) : https://arxiv.org/abs/2605.28999
- *SurrogateShield* (juin 2026) : https://arxiv.org/abs/2606.29567 · *RedactionBench* (juin 2026) : https://arxiv.org/abs/2606.18782
- Kobak et al. (*Science Advances*, 2025) : https://doi.org/10.1126/sciadv.adt3813 · Doshi & Hauser (*Science Advances*, 2024) : https://doi.org/10.1126/sciadv.adn5290
- Anthropic *Building Effective Agents* (déc. 2024) : https://www.anthropic.com/engineering/building-effective-agents · OWASP LLM01:2025 : https://genai.owasp.org/llmrisk/llm01-prompt-injection/
- Resume-Matcher (architecture locale FastAPI + `uv` + scoring déterministe) : https://github.com/srbhr/Resume-Matcher
