"""Shared API dependencies: database session and authenticated user."""
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

DbSession = Annotated[Session, Depends(get_db)]

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Jeton invalide ou expiré.",
    headers={"WWW-Authenticate": "Bearer"},
)


def user_from_token(db: Session, token: str) -> User | None:
    """Resolve a JWT into an active, login-capable user (None if invalid).

    Shared by the HTTP dependency below and the WebSocket endpoint, which
    receives its token as a query parameter.
    """
    sub = decode_access_token(token)
    if sub is None:
        return None
    try:
        user_id = int(sub)
    except ValueError:
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.is_imported:
        return None
    return user


def get_current_user(
    db: DbSession,
    token: Annotated[str, Depends(oauth2_scheme)],
) -> User:
    """Resolve the bearer JWT into an active User."""
    user = user_from_token(db, token)
    if user is None:
        raise CREDENTIALS_ERROR
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
