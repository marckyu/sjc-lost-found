from typing import Optional

from sqlalchemy.orm import Session

from ..core.models import Notification, User
from ..core.realtime import emit
from ..Exceptions import NotFoundError
from ..repositories.item_repository import ItemRepository
from ..repositories.notification_repository import NotificationRepository
from ..repositories.user_repository import UserRepository


class NotificationService:
    def __init__(self, db: Session):
        self.db = db
        self.notifications = NotificationRepository(db)
        self.users = UserRepository(db)
        self.items = ItemRepository(db)

    def create(self, user_id: str, item_id: Optional[str], message: str) -> Notification:
        """Adds a notification inside the caller's transaction (the caller commits)."""
        notif = self.notifications.add(
            Notification(user_id=user_id, item_id=item_id, message=message[:1000])
        )
        emit(self.db, "notifications", "create", {"id": notif.id, "userId": user_id}, users=[user_id])
        return notif

    def list_for_user(self, user: User) -> list[Notification]:
        return self.notifications.list_for_user(user.id)

    def unread_count(self, user: User) -> int:
        return self.notifications.count_unread(user.id)

    def send(self, user_id: str, item_id: Optional[str], message: str) -> Notification:
        """Admin: send a custom notification."""
        if self.users.get(user_id) is None:
            raise NotFoundError("User not found.")
        if item_id and self.items.get(item_id) is None:
            raise NotFoundError("Item not found.")
        notif = self.create(user_id, item_id, message.strip())
        self.db.commit()
        return notif

    def _own(self, notif_id: str, user: User) -> Notification:
        notif = self.notifications.get(notif_id)
        if notif is None or notif.user_id != user.id:
            raise NotFoundError("Notification not found.")
        return notif

    def mark_read(self, notif_id: str, user: User) -> Notification:
        notif = self._own(notif_id, user)
        notif.is_read = True
        emit(self.db, "notifications", "update", {"id": notif.id, "userId": user.id}, users=[user.id])
        self.db.commit()
        return notif

    def mark_all_read(self, user: User) -> None:
        self.notifications.mark_all_read(user.id)
        emit(self.db, "notifications", "update", {"userId": user.id}, users=[user.id])
        self.db.commit()

    def delete(self, notif_id: str, user: User) -> None:
        notif = self._own(notif_id, user)
        self.notifications.delete(notif)
        emit(self.db, "notifications", "delete", {"id": notif_id, "userId": user.id}, users=[user.id])
        self.db.commit()
