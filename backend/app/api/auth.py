"""Authentication routes: register, login (OAuth2 password flow), me."""
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.security import create_access_token, verify_password
from app.schemas.auth import PasswordChange, ProfileUpdate, RegisterPayload, Token, UserOut
from app.services import user_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register(db: DbSession, payload: RegisterPayload) -> Token:
    """Create an account and return a JWT (direct sign-in)."""
    if not get_settings().allow_registration:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Les inscriptions sont fermées.")
    user = user_service.register(db, payload)
    return Token(access_token=create_access_token(str(user.id)))


@router.post("/login", response_model=Token)
def login(db: DbSession, form: Annotated[OAuth2PasswordRequestForm, Depends()]) -> Token:
    """Authenticate with email (username field) + password, return a JWT."""
    user = user_service.get_by_email(db, form.username)
    if user is None or not verify_password(form.password, user.hashed_password):
        logger.warning("Failed login attempt for %r", form.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email ou mot de passe incorrect.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Compte désactivé.")
    return Token(access_token=create_access_token(str(user.id)))


@router.get("/me", response_model=UserOut)
def me(current_user: CurrentUser) -> UserOut:
    """Return the authenticated user's profile."""
    return current_user


@router.patch("/me", response_model=UserOut)
def update_me(db: DbSession, current_user: CurrentUser, payload: ProfileUpdate) -> UserOut:
    """Update display name, title, status text or avatar color."""
    return user_service.update_profile(db, current_user, payload)


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(db: DbSession, current_user: CurrentUser, payload: PasswordChange) -> None:
    user_service.change_password(db, current_user, payload.current_password, payload.new_password)
