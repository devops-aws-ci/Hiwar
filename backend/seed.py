"""Idempotent development seed: admin account (+ demo workspace once E2 exists).

Usage: cd backend && python3 seed.py
"""
import logging
import os

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import User

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("seed")

ADMIN_EMAIL = os.environ.get("SEED_ADMIN_EMAIL", "admin@hiwar.app")
# Dev default; production sets SEED_ADMIN_PASSWORD (see ops/PROD script).
ADMIN_PASSWORD = os.environ.get("SEED_ADMIN_PASSWORD", "hiwar2026!")


def seed() -> None:
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == ADMIN_EMAIL))
        if admin is None:
            admin = User(
                email=ADMIN_EMAIL,
                hashed_password=hash_password(ADMIN_PASSWORD),
                display_name="Admin",
                full_name="Administrateur Hiwar",
            )
            db.add(admin)
            db.commit()
            logger.info("Compte admin créé : %s", ADMIN_EMAIL)
        else:
            logger.info("Compte admin déjà présent.")


if __name__ == "__main__":
    seed()
