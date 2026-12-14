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
