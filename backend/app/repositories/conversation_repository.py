from typing import Optional

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from ..core.models import Conversation, ConversationHidden, Message


class ConversationRepository:
    def __init__(self, db: Session):
        self.db = db

    # ---- conversations
    def get(self, conv_id: str) -> Optional[Conversation]:
        return self.db.get(Conversation, conv_id)

    def list_for_user(self, user_id: str) -> list[Conversation]:
        return list(
            self.db.scalars(
                select(Conversation)
                .where(or_(Conversation.user1_id == user_id, Conversation.user2_id == user_id))
                .order_by(Conversation.last_message_at.desc(), Conversation.created_at.desc())
            ).all()
        )

    def find_between(self, item_id: str, user_a: str, user_b: str) -> Optional[Conversation]:
        return self.db.scalars(
            select(Conversation).where(
                Conversation.item_id == item_id,
                or_(
                    and_(Conversation.user1_id == user_a, Conversation.user2_id == user_b),
                    and_(Conversation.user1_id == user_b, Conversation.user2_id == user_a),
                ),
            )
        ).first()

    def add(self, conv: Conversation) -> Conversation:
        self.db.add(conv)
        self.db.flush()
        return conv

    def delete(self, conv: Conversation) -> None:
        self.db.delete(conv)  # messages and hidden rows go with it (ON DELETE CASCADE)

    # ---- "hidden for" (per-user delete)
    def get_hidden(self, conv_id: str, user_id: str) -> Optional[ConversationHidden]:
        return self.db.get(ConversationHidden, (conv_id, user_id))

    def add_hidden(self, conv_id: str, user_id: str) -> None:
        self.db.add(ConversationHidden(conversation_id=conv_id, user_id=user_id))
        self.db.flush()

    def remove_hidden(self, row: ConversationHidden) -> None:
        self.db.delete(row)
        self.db.flush()

    def hidden_user_ids(self, conv_id: str) -> set[str]:
        return set(
            self.db.scalars(
                select(ConversationHidden.user_id).where(
                    ConversationHidden.conversation_id == conv_id
                )
            ).all()
        )

    # ---- messages
    def list_messages(self, conv_id: str) -> list[Message]:
        return list(
            self.db.scalars(
                select(Message)
                .where(Message.conversation_id == conv_id)
                .order_by(Message.created_at.asc())
            ).all()
        )

    def add_message(self, msg: Message) -> Message:
        self.db.add(msg)
        self.db.flush()
        return msg

    def mark_messages_read(self, conv_id: str, user_id: str) -> int:
        result = self.db.execute(
            update(Message)
            .where(
                Message.conversation_id == conv_id,
                Message.receiver_id == user_id,
                Message.is_read.is_(False),
            )
            .values(is_read=True)
        )
        return result.rowcount or 0

    def count_unread_messages(self, user_id: str) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Message)
                .where(Message.receiver_id == user_id, Message.is_read.is_(False))
            )
            or 0
        )
