from typing import Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..core.models import Notification


class NotificationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, notif_id: str) -> Optional[Notification]:
        return self.db.get(Notification, notif_id)

    def list_for_user(self, user_id: str) -> list[Notification]:
        return list(
            self.db.scalars(
                select(Notification)
                .where(Notification.user_id == user_id)
                .order_by(Notification.created_at.desc())
            ).all()
        )

    def count_unread(self, user_id: str) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            )
            or 0
        )

    def add(self, notif: Notification) -> Notification:
        self.db.add(notif)
        self.db.flush()
        return notif

    def mark_all_read(self, user_id: str) -> None:
        self.db.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True)
        )

    def delete(self, notif: Notification) -> None:
        self.db.delete(notif)
