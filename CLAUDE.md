# Hiwar — instructions projet pour Claude Code

Messagerie d'équipe équivalente à Slack (espaces de travail, canaux, messages
directs, fils, réactions, temps réel, recherche) avec **import d'historique**.
Le suivi de l'avancement se fait dans `backlog.md` (statut de chaque item +
journal) : le mettre à jour à chaque étape livrée.

Stack et conventions reprises du projet modèle **tikka.io**.

## Stack

- `backend/` : Python 3.11+/FastAPI + SQLAlchemy 2 + Alembic + Pydantic v2,
  SQLite (`backend/hiwar.db`), JWT (python-jose + passlib bcrypt), port 8010.
  Temps réel : WebSocket `/api/ws?token=…` (gestionnaire en mémoire →
  **1 seul worker uvicorn**).
- `frontend/` : React 18 + Vite 5 + **TypeScript strict** + Tailwind +
  composants shadcn/ui maison (`src/components/ui/`), port 8080 en dev
  (proxy Vite `/api` (+ ws) et `/uploads` → 8010).
- `ops/` : nginx (avec upgrade WebSocket) + systemd + script de redéploiement.

## Règles à respecter

- Architecture backend en couches : routes minces dans `app/api/`, logique
  métier dans `app/services/` (lèvent `app/services/errors.py`, jamais
  `HTTPException`), import d'historique dans `app/importers/`, ORM dans
  `app/models/` + `app/db/`.
- **Dates** : stockage en UTC naïf (`app/core/time.py`), sérialisation API
  avec suffixe `Z` (`app/schemas/common.py::UtcDatetime`).
- **Règle import d'historique** : `messages.created_at` reprend la date
  d'origine ; l'ordre des messages est **toujours** `(created_at, id)` ;
  les non-lus reposent sur `last_read_at` (horodatage), jamais sur l'id ;
  idempotence via `(channel_id, external_id)` unique.
- Toute évolution de schéma = migration Alembic (`render_as_batch=True`)
  + mise à jour de `backend/MODELE_DONNEES.md` et du tableau des endpoints
  du `README.md`.
- À chaque nouvelle route : tests dans `backend/tests/` (SQLite en mémoire
  via `conftest.py`) et `python3 -m pytest tests -q` vert.
- Python : pas de `print()` (logging), docstrings/commentaires en anglais
  technique. Messages d'erreur API en **français**.
- TypeScript : `strict`, **pas de `any`**. UI en **français**, dates
  JJ/MM/AAAA (`src/lib/format.ts`). Aucun fichier > 1000 lignes.
- Ordre des routes FastAPI : chemins statiques avant les chemins paramétrés.

## Commandes

- Backend : `cd backend && python3 -m uvicorn app.main:app --reload --port 8010`
- Migrations : `python3 -m alembic upgrade head` ; seed : `python3 seed.py`
  (idempotent — admin@hiwar.app / hiwar2026! en dev).
- Tests : `cd backend && python3 -m pytest tests -q`
- Frontend : `cd frontend && npm run dev` → http://localhost:8080 ;
  build/type-check : `npm run build`.
- Import CLI : `python3 scripts/import_messages.py --help`.
- Déploiement prod : `ops/PROD/update-last-version.sh` sur l'EC2 —
  **jamais depuis le poste de dev**.
