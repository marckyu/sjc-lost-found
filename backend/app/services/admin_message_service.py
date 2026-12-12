from typing import Optional

from sqlalchemy.orm import Session

from ..core.models import AdminMessage, Item, User
from ..core.realtime import emit
from ..Exceptions import BadRequestError, NotFoundError
from ..repositories.admin_message_repository import AdminMessageRepository
from ..repositories.item_repository import ItemRepository
from ..repositories.user_repository import UserRepository


class AdminMessageService:
    """Private threads between one user and the admins, about one item."""

    def __init__(self, db: Session):
        self.db = db
        self.messages = AdminMessageRepository(db)
        self.users = UserRepository(db)
        self.items = ItemRepository(db)

    def post(self, thread_user: User, item: Item, sender: User, text: str) -> AdminMessage:
        """Adds a message inside the caller's transaction. thread_user is the non-admin side."""
        message = self.messages.add(
            AdminMessage(
                user_id=thread_user.id,
                item_id=item.id,
                sender_id=sender.id,
                sender_role="admin" if sender.role == "admin" else "user",
                body=text[:1000],
            )
        )
        emit(
            self.db,
            "admin_messages",
            "create",
            {"id": message.id, "userId": thread_user.id, "itemId": item.id},
            users=[thread_user.id],
            admins=True,
        )
        return message

    @staticmethod
    def _thread_user_id(user: User, user_id: Optional[str]) -> str:
        """Users only ever see their own threads. Admins must say whose thread they mean."""
        if user.role == "admin":
            if not user_id:
                raise BadRequestError("userId is required.")
            return user_id
        return user.id

    def list_for(self, user: User) -> list[AdminMessage]:
        """Admin: every message (newest first). User: their own messages (oldest first)."""
        if user.role == "admin":
            return self.messages.list_all()
        return self.messages.list_for_user(user.id)

    def thread(self, user: User, item_id: str, user_id: Optional[str]) -> list[AdminMessage]:
        return self.messages.thread(self._thread_user_id(user, user_id), item_id)

    def send(self, user: User, item_id: str, text: str, user_id: Optional[str]) -> AdminMessage:
        item = self.items.get(item_id)
        if item is None:
            raise NotFoundError("Item not found.")

        if user.role == "admin":
            if not user_id:
                raise BadRequestError("userId is required.")
            thread_user = self.users.get(user_id)
            if thread_user is None or thread_user.role == "admin":
                raise NotFoundError("User not found.")
        else:
            thread_user = user

        clean = text.strip()
        if not clean:
            raise BadRequestError("Message cannot be empty.")

        message = self.post(thread_user, item, user, clean)
        self.db.commit()
        return message

    def mark_thread_read(self, user: User, item_id: str, user_id: Optional[str]) -> None:
        uid = self._thread_user_id(user, user_id)
        other_side = "user" if user.role == "admin" else "admin"
        changed = self.messages.mark_thread_read(uid, item_id, other_side)
        if changed:
            emit(
                self.db,
                "admin_messages",
                "update",
                {"userId": uid, "itemId": item_id},
                users=[uid],
                admins=True,
            )
        self.db.commit()
