from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..core.models import AdminMessage


class AdminMessageRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_all(self) -> list[AdminMessage]:
        return list(
            self.db.scalars(select(AdminMessage).order_by(AdminMessage.created_at.desc())).all()
        )

    def list_for_user(self, user_id: str) -> list[AdminMessage]:
        return list(
            self.db.scalars(
                select(AdminMessage)
                .where(AdminMessage.user_id == user_id)
                .order_by(AdminMessage.created_at.asc())
            ).all()
        )

    def thread(self, user_id: str, item_id: str) -> list[AdminMessage]:
        return list(
            self.db.scalars(
                select(AdminMessage)
                .where(AdminMessage.user_id == user_id, AdminMessage.item_id == item_id)
                .order_by(AdminMessage.created_at.asc())
            ).all()
        )

    def add(self, message: AdminMessage) -> AdminMessage:
        self.db.add(message)
        self.db.flush()
        return message

    def mark_thread_read(self, user_id: str, item_id: str, sender_role: str) -> int:
        """Marks the messages written by `sender_role` as read. Returns how many changed."""
        result = self.db.execute(
            update(AdminMessage)
            .where(
                AdminMessage.user_id == user_id,
                AdminMessage.item_id == item_id,
                AdminMessage.sender_role == sender_role,
                AdminMessage.is_read.is_(False),
            )
            .values(is_read=True)
        )
        return result.rowcount or 0
