"""Password hashing (bcrypt) and JWT creation/validation."""
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import get_settings

# Minimum bcrypt cost under pytest: the suite logs users in hundreds of times.
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=4 if get_settings().testing else 12,
)


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str | None) -> bool:
    """Constant-time verification; imported users (no hash) never match."""
    if not hashed:
        return False
    try:
        return pwd_context.verify(plain, hashed)
    except ValueError:
        return False


def create_access_token(subject: str, expires_minutes: int | None = None) -> str:
    """Create a signed JWT whose `sub` claim is the user identifier."""
    settings = get_settings()
    minutes = expires_minutes or settings.access_token_expire_minutes
    expire = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    payload = {"sub": subject, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> str | None:
    """Return the `sub` claim of a valid token, or None if invalid/expired."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None
    # Purpose tokens (claim links…) must never authenticate API calls.
    if payload.get("typ") is not None:
        return None
    sub = payload.get("sub")
    return str(sub) if sub is not None else None


def create_purpose_token(subject: str, purpose: str, expires_minutes: int) -> tuple[str, datetime]:
    """Signed single-purpose token (e.g. "claim"); rejected as an access token."""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)
    payload = {"sub": subject, "exp": expire, "typ": purpose}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm), expire


def decode_purpose_token(token: str, purpose: str) -> str | None:
    """Return `sub` if the token is valid, unexpired and of the given purpose."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None
    if payload.get("typ") != purpose or payload.get("sub") is None:
        return None
    return str(payload["sub"])
