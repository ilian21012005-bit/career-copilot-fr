# Runbook — career-copilot-fr

## 1. Installation locale (`uv`)

```bash
cd career-copilot-fr
uv sync
```

Pour recompiler le frontend React 19 + Tailwind v4 après modification dans `frontend/` :

```bash
cd frontend && npm ci && npm run build
```

## 2. Variables d'environnement

| Variable | Défaut | Rôle |
|---|---|---|
| `CAREER_COPILOT_DATA_DIR` | `~/.local/share/career-copilot-fr` | Répertoire privé (`0700`) stockant `career-copilot.db`, le jeton API, le profil et les kits PDF |
| `CANDIDATE_PROFILE_PATH` | `<data_dir>/candidate-profile.json` | Chemin du profil candidat v2 (`0600`) |
| `CAREER_COPILOT_TOKEN` | auto-généré en `0600` | Jeton Bearer/Basic (minimum 32 caractères) |
| `CAREER_COPILOT_HOST` | `127.0.0.1` | Interface d'écoute HTTP (loopback uniquement) |
| `CAREER_COPILOT_PORT` | `8765` | Port d'écoute HTTP |
| `DISABLE_AI` | `1` | `1` = 100 % déterministe sans appel IA ; `0` = active Ollama / BYOK |
| `CAREER_COPILOT_AI_PROVIDER` | `none` | `none` \| `ollama` (loopback) \| `openai_compat` \| `anthropic` |
| `FT_CLIENT_ID` / `FT_CLIENT_SECRET` | vide | Identifiants OAuth2 partenaires France Travail (optionnels) |
| `COMMERCIAL_SAFE` | `0` | `1` = coupe les connecteurs non commerciaux (ex. LBA) |
| `AUTOPILOT_SEND` | `0` | Doit rester à `0` (aucun envoi autonome non sollicité) |

## 3. Exploitation quotidienne

```bash
# 0. Essayer sans toucher à tes données (bac à sable fictif Alex Martin)
uv run career-copilot demo

# 1. Lancer ton espace personnel en 1 commande (migrations + veille locale + navigateur)
uv run career-copilot start

# 2. Contrôler la santé locale (WAL + schéma + profil)
uv run career-copilot --data-dir ~/.local/share/career-copilot-fr health

# 3. Lancer une collecte multi-sources légale (ajouter --prepare-kits pour pré-générer les lettres)
uv run career-copilot --data-dir ~/.local/share/career-copilot-fr discover

# 3b. Après changement de contrats/zones, recalculer les scores des offres déjà stockées
uv run career-copilot --data-dir ~/.local/share/career-copilot-fr rescore

# 4. Démarrer manuellement le serveur HTTP seul sur 127.0.0.1:8765
uv run career-copilot --data-dir ~/.local/share/career-copilot-fr serve --open

# 5. Optionnel : lancer un cycle daemon planifié (ou unique avec --once)
uv run career-copilot --data-dir ~/.local/share/career-copilot-fr daemon --once
```

### Migration depuis un ancien dossier de données

```bash
uv run career-copilot migrate-data --from-dir /chemin/ancien-dossier --to-dir ~/.local/share/career-copilot-fr
```

Cette commande exécute `PRAGMA wal_checkpoint(TRUNCATE)` sur SQLite avant copie sécurisée (`0600`/`0700`).

## 4. Docker standalone (durci)

```bash
docker compose -f docker-compose.yml config
docker compose -f docker-compose.yml up -d
curl -fsS http://127.0.0.1:8765/healthz

# Lire la clé d'accès locale (générée au 1er démarrage) pour se connecter sur http://127.0.0.1:8765
docker compose -f docker-compose.yml exec career-copilot cat /data/career-copilot-token
```

Invariants Docker à ne jamais relâcher : publication `127.0.0.1:8765:8765`, utilisateur non-root `10001`, `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`. Tu peux également définir explicitement `CAREER_COPILOT_TOKEN` (`>= 32` caractères) dans `docker-compose.yml`.

> **Note locale (hors Docker)** : installer `poppler-utils` (`pdftoppm`) est optionnel pour activer les aperçus PNG des CV et lettres PDF (déjà inclus dans le `Dockerfile`).

## 5. Sauvegarde et restauration

Sauvegarder de façon cohérente une base SQLite WAL à chaud :

```bash
sqlite3 "$CAREER_COPILOT_DATA_DIR/career-copilot.db" ".backup '$BACKUP_DIR/career-copilot.db'"
chmod 600 "$BACKUP_DIR/career-copilot.db"
```

Ne jamais copier uniquement `.db` sans `.backup` ni exposer les sauvegardes dans Git.

## 6. Vérification avant publication OSS

```bash
uv run ruff format --check src tests scripts
uv run ruff check src tests scripts
uv run ty check src
DISABLE_AI=1 STANDALONE_CAREER_MODE=1 uv run pytest -q
DISABLE_AI=1 STANDALONE_CAREER_MODE=1 uv run python scripts/verify_oss_export.py --source .
```
