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
