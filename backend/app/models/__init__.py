"""ORM models package — importing it registers every table on Base.metadata."""
from app.models.user import User

__all__ = ["User"]
