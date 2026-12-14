"""User accounts: registration, profile updates, imported placeholders."""
import logging
import random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models import User
from app.schemas.auth import ProfileUpdate, RegisterPayload
from app.services.errors import ConflictError, ValidationError

logger = logging.getLogger(__name__)

# Pleasant, readable avatar background colors (white initials on top).
AVATAR_COLORS = [
    "#4f46e5", "#0891b2", "#059669", "#d97706", "#dc2626",
    "#db2777", "#7c3aed", "#2563eb", "#65a30d", "#ea580c",
]


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == normalize_email(email)))


def register(db: Session, payload: RegisterPayload) -> User:
    """Create a login-capable account.

    If the email belongs to an *imported* placeholder (author of imported
    history), the placeholder is claimed instead of failing: the person
    gets their past messages attached to their new account.
    """
    email = normalize_email(payload.email)
    existing = get_by_email(db, email)
    if payload.claim_token:
        # Claim link: the targeted imported author becomes this account,
        # whatever placeholder email the import gave it.
        from app.services import claim_service  # local import: avoids a cycle

        claimed = claim_service.resolve(db, payload.claim_token)
        if existing is not None and existing.id != claimed.id:
            raise ConflictError("Un compte existe déjà avec cet email : connectez-vous pour rattacher l'historique.")
        claimed.email = email
        existing = claimed
    elif existing is not None and not existing.is_imported:
        raise ConflictError("Un compte existe déjà avec cet email.")

    user = existing or User(email=email, avatar_color=random.choice(AVATAR_COLORS))
    user.hashed_password = hash_password(payload.password)
    user.display_name = payload.display_name.strip()
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip() or None
    user.is_imported = False
    user.is_active = True
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("User %s registered (claimed import: %s)", user.id, existing is not None)
    return user


def get_or_create_imported(
    db: Session, email: str, display_name: str, full_name: str | None = None
) -> tuple[User, bool]:
    """Return the user for `email`, creating a non-login placeholder if needed.

    Does not commit: callers (the importer) control the transaction.
    """
    email = normalize_email(email)
    user = get_by_email(db, email)
    if user is not None:
        return user, False
    user = User(
        email=email,
        hashed_password=None,
        display_name=(display_name.strip() or email.split("@")[0])[:80],
        full_name=full_name,
        avatar_color=random.choice(AVATAR_COLORS),
        is_imported=True,
    )
    db.add(user)
    db.flush()
    return user, True


def update_profile(db: Session, user: User, payload: ProfileUpdate) -> User:
    data = payload.model_dump(exclude_unset=True)
    if "display_name" in data and data["display_name"] is None:
        raise ValidationError("Le nom affiché est obligatoire.")
    for key, value in data.items():
        setattr(user, key, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(user)
    return user


def change_password(db: Session, user: User, current: str, new: str) -> None:
    if not verify_password(current, user.hashed_password):
        raise ValidationError("Mot de passe actuel incorrect.")
    user.hashed_password = hash_password(new)
    db.commit()
