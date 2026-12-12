from typing import Optional

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..core.models import User
from ..core.security import decode_token, pw_version
from ..Exceptions import ForbiddenError, UnauthorizedError
from ..repositories.user_repository import UserRepository
from .database import get_db

_bearer = HTTPBearer(auto_error=False)


def user_from_token(db: Session, token: str) -> Optional[User]:
    """Resolve a JWT to its user. Tokens issued before a password change stop working."""
    claims = decode_token(token)
    if not claims or not isinstance(claims.get("sub"), str):
        return None
    user = UserRepository(db).get(claims["sub"])
    if user is None or claims.get("pv") != pw_version(user.password_hash):
        return None
    return user


def get_optional_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: Session = Depends(get_db),
) -> Optional[User]:
    if creds is None:
        return None
    return user_from_token(db, creds.credentials)


def get_current_user(user: Optional[User] = Depends(get_optional_user)) -> User:
    if user is None:
        raise UnauthorizedError("Please sign in.")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise ForbiddenError("Admins only.")
    return user
