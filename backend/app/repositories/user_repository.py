from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.models import User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, user_id: str) -> Optional[User]:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> Optional[User]:
        return self.db.scalar(select(User).where(User.email == email))

    def email_exists(self, email: str) -> bool:
        return self.db.scalar(select(User.id).where(User.email == email)) is not None

    def list_by_ids(self, ids: list[str]) -> list[User]:
        if not ids:
            return []
        return list(self.db.scalars(select(User).where(User.id.in_(ids))).all())

    def add(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user
