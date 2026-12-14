# Hiwar

Messagerie d'équipe (équivalent Slack) : espaces de travail, canaux publics et
privés, messages directs, fils de discussion, réactions, temps réel, recherche,
pièces jointes — et **import d'anciens messages** en conservant leurs dates de
création et de modification d'origine.

Avancement : voir [`backlog.md`](backlog.md).

## Démarrage rapide (dev)

```bash
# Backend (port 8010)
cd backend
pip3 install -r requirements.txt          # Ubuntu 24 : --break-system-packages --ignore-installed
cp .env.exemple .env
python3 -m alembic upgrade head
python3 seed.py                           # admin@hiwar.app / hiwar2026!
python3 -m uvicorn app.main:app --reload --port 8010

# Frontend (port 8080, proxy /api → 8010)
cd frontend
npm install
npm run dev
```

Tests : `cd backend && python3 -m pytest tests -q` — type-check/build front :
`cd frontend && npm run build`.

## Architecture

```
backend/app/
  api/        routes FastAPI minces
  services/   logique métier (errors.py → erreurs de domaine en français)
  importers/  parseurs d'historique (JSON natif, CSV, export Slack)
  models/     ORM SQLAlchemy 2
  schemas/    contrats Pydantic v2
  core/       config, sécurité JWT, utilitaires de dates
frontend/src/
  components/ ui/ (shadcn maison) + composants métier
  pages/ hooks/ lib/ types/
ops/          nginx (WebSocket), systemd, script de redéploiement
```

Modèle de données : [`backend/MODELE_DONNEES.md`](backend/MODELE_DONNEES.md).

## Import d'historique

Les anciens messages (JSON Hiwar, CSV, export Slack `.zip`) s'importent avec
leurs **dates de création et de modification d'origine**, de façon idempotente
et avec un mode simulation. Détails et formats : [`docs/IMPORT.md`](docs/IMPORT.md).

## Endpoints

Tous les endpoints sont préfixés par `/api` et (sauf auth/health) exigent
`Authorization: Bearer <jwt>`.

| Méthode | Chemin | Description |
|---|---|---|
| GET | `/health` | Sonde de vie |
| POST | `/auth/register` | Inscription (réclame un utilisateur importé de même email) → JWT |
| POST | `/auth/login` | Connexion (form OAuth2 `username`/`password`) → JWT |
| GET | `/auth/me` | Profil courant |
| PATCH | `/auth/me` | Mise à jour du profil |
| POST | `/auth/me/password` | Changement de mot de passe |
| POST | `/auth/claim/preview` | Public : auteur visé par un lien de réclamation (`{token}`) |
| POST | `/auth/claim` | Connecté : rattacher l'historique d'un auteur importé à son compte (fusion) |
| GET / POST | `/workspaces` | Mes espaces / créer un espace (crée `#general`) |
| POST | `/workspaces/join` | Rejoindre via code d'invitation |
| GET / PATCH | `/workspaces/{id}` | Détail (code visible des admins) / modifier (admin) |
| POST | `/workspaces/{id}/invite-code` | Régénérer le code (admin) |
| GET / POST | `/workspaces/{id}/members` | Membres / ajouter par email (admin) |
| GET | `/workspaces/{id}/presence` | Membres connectés (`online_user_ids`) — instantané, mis à jour ensuite par `presence.updated` |
| GET | `/workspaces/{id}/saved` | Mes éléments enregistrés dans l'espace (accès perdu ou message supprimé → masqué) |
| GET | `/workspaces/{id}/imported-authors` | Admin : auteurs importés non réclamés + nombre de messages |
| POST | `/workspaces/{id}/imported-authors/{user_id}/claim-link` | Admin : lien de réclamation signé (14 j, usage unique de fait) |
| PATCH / DELETE | `/workspaces/{id}/members/{user_id}` | Changer le rôle / retirer (ou quitter soi-même) |
| GET / POST | `/workspaces/{id}/channels` | Mes canaux + conversations (barre latérale, non-lus `unread_count`, mentions non lues `mention_count`) / créer un canal |
| GET | `/workspaces/{id}/channels/browse` | Canaux publics de l'espace |
| POST | `/workspaces/{id}/dms` | Ouvrir (ou retrouver) un message direct / de groupe |
| GET / PATCH | `/channels/{id}` | Détail / sujet, description, nom |
| POST | `/channels/{id}/archive` | Archiver / désarchiver (`{archived}`) |
| GET | `/channels/{id}/export` | Export de l'historique au format JSON natif (ré-importable sans perte : dates, fils, réactions, mentions) |
| GET | `/channels/{id}/pins` | Messages épinglés du canal (plus récents d'abord) |
| POST | `/channels/{id}/join`, `/channels/{id}/leave` | Rejoindre / quitter |
| GET / POST | `/channels/{id}/members` | Membres / ajouter (`{user_ids}`) |
| POST | `/channels/{id}/read` | Marquer comme lu (`last_read_at = maintenant`) |
| GET / POST | `/channels/{id}/messages` | Messages de premier niveau, ordre chronologique `(created_at, id)`, curseurs `before` / `after`, `limit` ≤ 200 / poster (`{content, attachment_ids}`) |
| PATCH / DELETE | `/messages/{id}` | Modifier (auteur) / supprimer logiquement (auteur ou admin) |
| GET | `/messages/{id}/thread` | Message parent + réponses du fil |
| POST | `/messages/{id}/replies` | Répondre dans le fil |
| POST | `/messages/{id}/reactions` | Ajouter / retirer une réaction (`{emoji}`, bascule) |
| POST / DELETE | `/messages/{id}/pin` | Épingler / désépingler (membre pouvant écrire) — diffuse `message.updated` |
| POST / DELETE | `/messages/{id}/save` | Enregistrer / retirer un élément (personnel, idempotent) |
| POST | `/workspaces/{id}/attachments` | Téléverser une pièce jointe (multipart `file`, 10 Mo max) |
| GET / POST | `/workspaces/{id}/imports` | Journal des imports / **importer d'anciens messages** (admin ; multipart `file`, `format`, `dry_run`) — voir [`docs/IMPORT.md`](docs/IMPORT.md) |
| GET | `/workspaces/{id}/search` | Recherche (`q` : tous les mots, + `channel_id`, `author_id`, `date_from`, `date_to`, `limit`, `offset`) dans les canaux lisibles — index FTS5 : préfixes de mots, insensible à la casse et aux accents |
| WS | `/ws?token=<jwt>` | Flux temps réel : `message.created/updated/deleted`, `reaction.updated`, `channel.updated`, `channel.read`, `workspace.updated`, `presence.updated`, `typing` ; client → serveur : `ping` → `pong`, `{"type":"typing","channel_id","parent_id"}` |

### Temps réel

Le hub WebSocket vit en mémoire du processus : **un seul worker uvicorn**
(voir `ops/conf/hiwar-server.service`). Un canal public notifie tous les
membres de l'espace, un canal privé ou une conversation uniquement ses
membres. Passage à plusieurs workers : bus pub/sub (backlog E8-6).

## CI/CD (GitHub Actions — modèle tikka.io)

`.github/workflows/ci-cd.yml`, à chaque push sur `main` (et sur les PR pour
les tests) :

1. **backend** : `alembic upgrade head` sur base vierge + `pytest`.
2. **frontend** : `npm ci` + `npm run build` (type-check), `dist/` archivé en
   artefact (aucun build sur l'EC2).
3. **deploy** (push sur `main` uniquement, environnement `production`) :
   artefact publié sur S3 (URL présignée), puis
   `ops/PROD/update-last-version.sh` lancé sur l'EC2 via **SSM** (OIDC AWS,
   pas de SSH), attente du résultat, smoke test `/api/health`.

À configurer dans le dépôt GitHub (Settings → Secrets and variables → Actions) :

| Nom | Type | Rôle |
|---|---|---|
| `AWS_DEPLOY_ROLE_ARN` | secret | rôle IAM assumé par OIDC (droits S3 + SSM) |
| `DEPLOY_ARTIFACT_BUCKET` | secret | bucket S3 des artefacts frontend |
| `EC2_INSTANCE_ID` | secret | instance cible (dépôt cloné dans `/root/projects/hiwar`) |
| `HIWAR_PUBLIC_URL` | variable | URL publique pour le smoke test (optionnel) |

Au premier déploiement, le script crée `backend/.env` avec une **clé JWT
aléatoire** et un mot de passe admin aléatoire (`admin@hiwar.app`, lisible
en root dans `/root/hiwar-admin-password.txt`) : jamais les valeurs de dev.

Tant que les trois secrets sont absents, le job deploy est **ignoré avec un
avertissement** (la CI reste verte). Premier déploiement : voir l'en-tête de
`ops/PROD/update-last-version.sh` (clone, `/var/www/hiwar`, nginx, `.env`).
