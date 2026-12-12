import re

from sqlalchemy.orm import Session

from ..core.models import User
from ..Exceptions import NotFoundError
from ..repositories.user_repository import UserRepository
from ..utils.images import MAX_AVATAR_BYTES, delete_file, save_upload

_ID = re.compile(r"^[a-z0-9]{15}$")


class UserService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)

    def list_public(self, ids_csv: str) -> list[User]:
        """Users for a comma-separated list of ids (at most 100). Only name + avatar are exposed."""
        wanted = [i for i in dict.fromkeys(ids_csv.split(",")) if _ID.match(i)][:100]
        return self.users.list_by_ids(wanted)

    def get(self, user_id: str) -> User:
        user = self.users.get(user_id) if _ID.match(user_id) else None
        if user is None:
            raise NotFoundError("User not found.")
        return user

    def set_avatar(self, user: User, upload) -> None:
        filename = save_upload("avatars", user.id, upload, MAX_AVATAR_BYTES)
        old = user.avatar
        user.avatar = filename
        self.db.commit()
        delete_file("avatars", user.id, old)

    def remove_avatar(self, user: User) -> None:
        old = user.avatar
        user.avatar = None
        self.db.commit()
        delete_file("avatars", user.id, old)
