# Extension navigateur Career Copilot FR — Co-pilot local

Extension locale (Manifest V3) compatible **Chrome, Brave, Edge et Firefox** pour pré-remplir tes candidatures avec ton profil privé, ton **CV PDF du coffre** et ta **lettre de motivation PDF personnalisée (optionnelle)** — sans jamais cliquer sur *Envoyer* à ta place.

## Ce que fait l'extension

- **Détection automatique sur 6 portails carrières** : SmartRecruiters, Greenhouse, Lever, Ashby, Teamtailor et Recruitee (import de l'offre + pré-remplissage + pièce jointe CV PDF).
- **Mode à la demande sur n'importe quel site carrière** : clique sur l'icône de l'extension sur n'importe quelle page `http(s)://` pour pré-remplir tes coordonnées et joindre ton CV PDF (sans permission permanente sur tes sites).
- **Guidage visuel immédiat** : les champs pré-remplis sont surlignés en **vert**, les champs obligatoires restants en **orange** avec un bouton **Aller au 1er**, et les formulaires intégrés dans une iframe externe affichent un bouton d'ouverture plein écran.
- **Lettre PDF opt-in & sécurisée** : coche *Joindre aussi la lettre PDF* si tu as déjà personnalisé ta lettre dans l'app (un brouillon non relu n'est jamais joint automatiquement).
- **Copie express 1 clic** : pastilles *Nom, Email, Tél, Ville, LinkedIn, GitHub, Portfolio, École, Dates, Lettre* pour copier-coller instantanément sur Workday, TalentSoft ou un champ spécifique.
- **Suivi J+7 en 1 clic** : clique sur **Déclarer envoyée (Suivi J+7)** après avoir soumis ta candidature pour activer le suivi dans *Suivi & Relances*.

## Installation locale (1 minute)

### Chrome / Brave / Edge (Manifest MV3 `service_worker`)

1. Télécharge et décompresse `career-copilot-fr-extension-chrome-<version>.zip` depuis la page **Releases GitHub** (ou utilise directement le dossier `extension/` du dépôt).
2. Ouvre `chrome://extensions` (`brave://extensions` ou `edge://extensions`) et active le **Mode développeur**.
3. Clique sur **Charger l'extension non empaquetée** et sélectionne le dossier décompressé (ou `extension/`).
4. Dans Career Copilot (`Mon profil → Réglages avancés`), copie ton **URL locale** et ta **clé d'accès locale**, puis colle-les dans l'extension → **Enregistrer & Tester**.

### Firefox (≥ 121 — Manifest MV3 `background.scripts`)

1. Télécharge `career-copilot-fr-extension-firefox-<version>.zip` depuis les **Releases GitHub** (ou génère l'archive localement) :
   ```bash
   python3 scripts/package_extension.py --out-dir dist
   ```
2. Ouvre `about:debugging#/runtime/this-firefox`.
3. Clique sur **Charger un module complémentaire temporaire…** et sélectionne l'archive `.zip` Firefox.
4. Configure ton **URL locale** et ta **clé d'accès locale** → **Enregistrer & Tester**.
