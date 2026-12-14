"""Import old messages into a workspace from the command line (large archives).

Same engine as POST /api/workspaces/{id}/imports (original dates kept,
idempotent, dry-run), without the HTTP upload size limit.

Examples (from backend/):
  python3 scripts/import_messages.py --workspace equipe-produit \
      --as admin@hiwar.app --file ~/slack-export.zip --dry-run
  python3 scripts/import_messages.py --workspace equipe-produit \
      --as admin@hiwar.app --file historique.csv
"""
import argparse
import json
import logging
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import ImportFormat, Workspace  # noqa: E402
from app.services import import_service, user_service, workspace_service  # noqa: E402
from app.services.errors import DomainError  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("import_messages")


def main() -> int:
    parser = argparse.ArgumentParser(description="Import d'historique de messages dans Hiwar.")
    parser.add_argument("--workspace", required=True, help="slug ou id de l'espace de travail")
    parser.add_argument("--as", dest="actor", required=True, help="email d'un admin de l'espace")
    parser.add_argument("--file", required=True, type=Path, help="fichier .json, .csv ou .zip")
    parser.add_argument("--format", choices=[f.value for f in ImportFormat], default=None)
    parser.add_argument("--dry-run", action="store_true", help="simulation sans écriture")
    args = parser.parse_args()

    # The CLI is for archives too big for the HTTP route: lift the size cap.
    get_settings().max_import_size_mb = 10**6

    with SessionLocal() as db:
        ref = args.workspace
        workspace = db.scalar(
            select(Workspace).where(
                (Workspace.slug == ref) | (Workspace.id == (int(ref) if ref.isdigit() else -1))
            )
        )
        actor = user_service.get_by_email(db, args.actor)
        if workspace is None or actor is None:
            logger.error("Espace de travail ou utilisateur introuvable.")
            return 2
        try:
            membership = workspace_service.get_membership(db, workspace.id, actor)
            batch = import_service.run_import(
                db, membership, args.file.read_bytes(), args.file.name,
                ImportFormat(args.format) if args.format else None, args.dry_run,
            )
        except DomainError as exc:
            logger.error("%s", exc.message)
            return 1
        logger.info("Statut : %s", batch.status.value)
        logger.info("Compteurs : %s", batch.stats_json)
        errors = json.loads(batch.errors_json)
        for err in errors[:20]:
            logger.warning("%s", err)
        if len(errors) > 20:
            logger.warning("… %d autres avertissements (voir le journal des imports).", len(errors) - 20)
    return 0


if __name__ == "__main__":
    sys.exit(main())
