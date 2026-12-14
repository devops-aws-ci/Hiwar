# Hiwar — modèle de données (SQLite via SQLAlchemy 2)

> À mettre à jour à chaque évolution du schéma (avec une migration Alembic).
> Toutes les dates sont stockées en **UTC naïf** et exposées avec un `Z`.

## Tables

### users
| Colonne | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| email | VARCHAR(255) UNIQUE, index | identifiant de connexion (minuscules) |
| hashed_password | VARCHAR(255) NULL | bcrypt ; **NULL = utilisateur importé** (non connectable) |
| display_name | VARCHAR(80) | nom affiché dans les messages |
| full_name | VARCHAR(255) NULL | |
| title | VARCHAR(120) NULL | fonction |
| status_text | VARCHAR(120) NULL | statut libre (« En réunion ») |
| avatar_color | VARCHAR(7) | `#RRGGBB` |
| is_active | BOOLEAN | |
| is_imported | BOOLEAN | créé par un import d'historique ; repasse à false quand le compte est réclamé (`/auth/register`) |
| created_at, updated_at | DATETIME | UTC |

### workspaces
| Colonne | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| name | VARCHAR(80) | |
| slug | VARCHAR(80) UNIQUE | dérivé du nom (ASCII), suffixé `-2`, `-3`… si besoin |
| description | VARCHAR(500) NULL | |
| invite_code | VARCHAR(32) UNIQUE | code pour rejoindre ; régénéré par un admin pour le révoquer |
| created_by_id | FK → users.id, SET NULL | |
| created_at | DATETIME | |

### workspace_members
| Colonne | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| workspace_id | FK → workspaces.id, CASCADE | UNIQUE(workspace_id, user_id) |
| user_id | FK → users.id, CASCADE | |
| role | VARCHAR(16) | `owner` / `admin` / `member` ; au moins un owner par espace |
| joined_at | DATETIME | |

### channels
| Colonne | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| workspace_id | FK → workspaces.id, CASCADE | |
| name | VARCHAR(80) NULL | normalisé `a-z0-9-_` ; NULL pour les messages directs ; UNIQUE(workspace_id, name) |
| kind | VARCHAR(16) | `public` / `private` / `dm` / `group_dm` |
| dm_key | VARCHAR(255) NULL | ids triés des participants (`3-7-12`) ; UNIQUE(workspace_id, dm_key) |
| topic | VARCHAR(250) NULL | |
| description | VARCHAR(1000) NULL | |
| is_default | BOOLEAN | `#general` : rejoint automatiquement, impossible à quitter |
| is_archived | BOOLEAN | lecture seule |
| created_by_id | FK → users.id, SET NULL | |
| created_at | DATETIME | |

### channel_members
| Colonne | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| channel_id | FK → channels.id, CASCADE | UNIQUE(channel_id, user_id) |
| user_id | FK → users.id, CASCADE | |
| joined_at | DATETIME | |
| last_read_at | DATETIME NULL | **marqueur de lecture horodaté** : non lu ⇔ `message.created_at > last_read_at` (jamais un id : les messages importés ont des ids récents mais des dates anciennes) |

### messages
| Colonne | Type | Notes |
|---|---|---|
| id | INTEGER PK | **pas un ordre chronologique** (un message importé a un id récent et une date ancienne) |
| channel_id | FK → channels.id, CASCADE | |
| user_id | FK → users.id, CASCADE | auteur (éventuellement un utilisateur importé) |
| parent_id | FK → messages.id, CASCADE, NULL | fil de discussion : toujours un message de premier niveau du même canal |
| content | TEXT | mentions stockées en jetons `<@user_id>` |
| created_at | DATETIME, index | **date d'origine** pour un message importé |
| updated_at | DATETIME | dernière modification (d'origine pour un import) |
| edited_at | DATETIME NULL | non NULL ⇔ message modifié (« (modifié) » dans l'UI) |
| deleted_at | DATETIME NULL | suppression logique (le fil reste cohérent) |
| reply_count | INTEGER | nombre de réponses non supprimées |
| last_reply_at | DATETIME NULL | |
| pinned_at | DATETIME NULL | épingle du canal (partagée) ; import : date d'origine du message |
| pinned_by_id | FK → users.id, SET NULL, NULL | auteur de l'épingle (NULL si importée) |
| source | VARCHAR(16) | `native` / `imported` |
| external_id | VARCHAR(255) NULL | identifiant d'origine (Slack `ts`, id CSV, empreinte) ; **UNIQUE(channel_id, external_id)** → import idempotent |
| import_batch_id | FK → import_batches.id, SET NULL | lot d'import d'origine |

Index `ix_messages_channel_chrono (channel_id, parent_id, created_at, id)` :
pagination keyset chronologique (curseur = `created_at|id` en base64).

Non-lus d'un canal = messages de premier niveau, non supprimés, d'un autre
auteur, `source = native`, avec `created_at > coalesce(last_read_at, joined_at)`.
L'historique importé n'est jamais compté comme non lu. Mentions non lues
(`mention_count`) : même référence, fils inclus, contenu contenant `<@id>`.

### messages_fts (migration 0005, SQLite FTS5)
Table virtuelle *external content* sur `messages.content` (`rowid = messages.id`),
tokenizer `unicode61 remove_diacritics 2` (insensible à la casse et aux
accents), maintenue par trois triggers (`messages_fts_ai/ad/au`) : routes,
import d'historique et CLI sont indexés sans code applicatif. Recherche :
chaque terme = préfixe de mot, entre guillemets (aucun opérateur FTS
injectable) ; termes sans lettre ni chiffre → `LIKE`. ⚠️ Une migration
*batch* qui recrée `messages` supprime les triggers : rappeler
`app.db.fts.create_fts()`.

### reactions
| Colonne | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| message_id | FK → messages.id, CASCADE | UNIQUE(message_id, user_id, emoji) |
| user_id | FK → users.id, CASCADE | |
| emoji | VARCHAR(64) | emoji unicode ou nom court importé (`:partyparrot:`) |
| created_at | DATETIME | |

### saved_messages (migration 0004)
| Colonne | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| user_id | FK → users.id, CASCADE, index | UNIQUE(user_id, message_id) — élément enregistré personnel |
| message_id | FK → messages.id, CASCADE, index | |
| created_at | DATETIME | date d'enregistrement |

### attachments
| Colonne | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| workspace_id | FK → workspaces.id, CASCADE | |
| uploader_id | FK → users.id, SET NULL | |
| message_id | FK → messages.id, CASCADE, NULL | NULL tant que le message n'est pas posté |
| filename | VARCHAR(255) | nom d'origine |
| stored_path | VARCHAR(255) UNIQUE | `<workspace_id>/<uuid><ext>` sous `uploads/` |
| content_type | VARCHAR(127) | |
| size | INTEGER | octets (10 Mo max) |
| created_at | DATETIME | |

### import_batches
| Colonne | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| workspace_id | FK → workspaces.id, CASCADE | |
| created_by_id | FK → users.id, SET NULL | |
| format | VARCHAR(16) | `hiwar_json` / `csv` / `slack_zip` |
| filename | VARCHAR(255) NULL | |
| status | VARCHAR(16) | `completed` / `failed` / `dry_run` |
| stats_json | TEXT | compteurs (canaux/utilisateurs/messages créés, ignorés…) |
| errors_json | TEXT | erreurs non bloquantes par enregistrement (liste plafonnée) |
| oldest_message_at, newest_message_at | DATETIME NULL | bornes des dates d'origine du fichier |
| created_at | DATETIME | date de l'import (affichée « importé le … ») |
| finished_at | DATETIME NULL | |
