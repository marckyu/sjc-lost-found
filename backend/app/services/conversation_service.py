from sqlalchemy.orm import Session

from ..core.models import Conversation, Message, User
from ..core.realtime import emit
from ..Exceptions import BadRequestError, NotFoundError
from ..repositories.conversation_repository import ConversationRepository
from ..utils.timeutil import utcnow


class ConversationService:
    def __init__(self, db: Session):
        self.db = db
        self.conversations = ConversationRepository(db)

    # ---- helpers
    def _mine(self, conv_id: str, user: User) -> Conversation:
        conv = self.conversations.get(conv_id)
        if conv is None or user.id not in (conv.user1_id, conv.user2_id):
            raise NotFoundError("Conversation not found.")
        return conv

    def _emit_conv(self, conv: Conversation, action: str = "update") -> None:
        emit(
            self.db,
            "conversations",
            action,
            {"id": conv.id, "user1Id": conv.user1_id, "user2Id": conv.user2_id},
            users=[conv.user1_id, conv.user2_id],
        )

    # ---- used by other services (no commit)
    def get_or_create(self, item_id: str, item_name: str, user_a: str, user_b: str) -> Conversation:
        existing = self.conversations.find_between(item_id, user_a, user_b)
        if existing:
            return existing
        conv = self.conversations.add(
            Conversation(
                item_id=item_id,
                item_name=item_name[:255],
                user1_id=user_a,
                user2_id=user_b,
                last_message_at=utcnow(),
            )
        )
        self._emit_conv(conv, "create")
        return conv

    # ---- use cases
    def list_for_user(self, user: User) -> list[Conversation]:
        return self.conversations.list_for_user(user.id)

    def get_for_user(self, conv_id: str, user: User) -> Conversation:
        return self._mine(conv_id, user)

    def hide(self, conv_id: str, user: User) -> bool:
        """Hide for this user. When every participant hid it, the conversation is deleted."""
        conv = self._mine(conv_id, user)
        if self.conversations.get_hidden(conv.id, user.id) is None:
            self.conversations.add_hidden(conv.id, user.id)

        hidden = self.conversations.hidden_user_ids(conv.id)
        deleted = {conv.user1_id, conv.user2_id} <= hidden
        self._emit_conv(conv, "delete" if deleted else "update")
        if deleted:
            self.conversations.delete(conv)
        self.db.commit()
        return deleted

    def unhide(self, conv_id: str, user: User) -> None:
        conv = self._mine(conv_id, user)
        row = self.conversations.get_hidden(conv.id, user.id)
        if row is not None:
            self.conversations.remove_hidden(row)
        self._emit_conv(conv)
        self.db.commit()

    def list_messages(self, conv_id: str, user: User) -> list[Message]:
        conv = self._mine(conv_id, user)
        return self.conversations.list_messages(conv.id)

    def send_message(self, conv_id: str, user: User, text: str) -> Message:
        conv = self._mine(conv_id, user)
        clean = text.strip()
        if not clean:
            raise BadRequestError("Message cannot be empty.")

        receiver_id = conv.user2_id if conv.user1_id == user.id else conv.user1_id
        msg = self.conversations.add_message(
            Message(
                conversation_id=conv.id,
                sender_id=user.id,
                receiver_id=receiver_id,
                body=clean,
                is_read=False,
            )
        )
        conv.last_message = clean
        conv.last_message_at = utcnow()

        emit(
            self.db,
            "messages",
            "create",
            {"id": msg.id, "conversationId": conv.id, "senderId": user.id, "receiverId": receiver_id},
            users=[conv.user1_id, conv.user2_id],
        )
        self._emit_conv(conv)
        self.db.commit()
        return msg

    def mark_read(self, conv_id: str, user: User) -> None:
        conv = self._mine(conv_id, user)
        if self.conversations.mark_messages_read(conv.id, user.id):
            emit(
                self.db,
                "messages",
                "update",
                {"conversationId": conv.id, "senderId": conv.user1_id, "receiverId": user.id},
                users=[conv.user1_id, conv.user2_id],
            )
        self.db.commit()

    def unread_count(self, user: User) -> int:
        return self.conversations.count_unread_messages(user.id)
