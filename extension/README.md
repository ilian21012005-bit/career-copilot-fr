# Extension navigateur Career Copilot FR — Co-pilot ATS

Extension locale (Manifest V3) compatible **Chrome, Brave, Edge et Firefox** pour pré-remplir vos candidatures directement sur les formulaires **SmartRecruiters, Greenhouse, Lever, Ashby, Teamtailor et Recruitee**, sans jamais envoyer automatiquement sans votre accord.

## Fonctionnement

1. Vous ouvrez une offre sur un ATS supporté.
2. L'extension extrait l'annonce, l'envoie uniquement à votre serveur local (`http://127.0.0.1:8765`), associe votre **CV PDF du coffre + lettre de motivation** et pré-remplit les champs + pièce jointe CV du formulaire.
3. **Mode Co-pilot strict** : elle ne clique jamais sur *Envoyer*. Vous relisez les questions éliminatoires, validez, puis cliquez sur **Déclarer envoyée (Suivi J+7)**.

## Installation locale (1 minute)

### Chrome / Brave / Edge (Manifest MV3 `service_worker`)
1. Ouvrez `chrome://extensions` (`brave://extensions` ou `edge://extensions`).
2. Activez le **Mode développeur** en haut à droite.
3. Cliquez sur **Charger l'extension non empaquetée** et sélectionnez le dossier `extension/` (qui contient `manifest.json` dédié Chromium).
4. Cliquez sur l'icône **Career Copilot FR** → *Connexion API locale* → collez votre jeton Bearer local → **Enregistrer & Tester**.

### Firefox (≥ 121 — Manifest MV3 `background.scripts`)
1. Générez l'archive dédiée Firefox (qui embarque `manifest.firefox.json` en tant que `manifest.json`) :
   ```bash
   python3 scripts/package_extension.py --out-dir dist
   ```
   *(Ou téléchargez `career-copilot-fr-extension-firefox-<version>.zip` depuis la page Releases GitHub.)*
2. Ouvrez `about:debugging#/runtime/this-firefox`.
3. Cliquez sur **Charger un module complémentaire temporaire…** et sélectionnez l'archive `.zip` Firefox générée.
