from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, Enum, ForeignKey, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base
from ..utils.ids import new_id
from ..utils.timeutil import utcnow

DT = DATETIME(fsp=3)

CATEGORIES = ("gadgets", "books", "ids", "wallets", "keys", "clothing", "documents", "others")


def _pk() -> Mapped[str]:
    return mapped_column(String(15), primary_key=True, default=new_id)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = _pk()
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    fullname: Mapped[str] = mapped_column(String(255), default="")
    avatar: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(Enum("user", "admin", name="user_role"), default="user")
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow)

    @property
    def display_name(self) -> str:
        """Name shown to other people: the full name, or the part of the email before the @."""
        return self.fullname or self.email.split("@")[0]


class Item(Base):
    __tablename__ = "items"

    id: Mapped[str] = _pk()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    item_name: Mapped[str] = mapped_column(String(150))
    category: Mapped[str] = mapped_column(Enum(*CATEGORIES, name="item_category"), default="others")
    location: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Enum("lost", "found", "pending", name="item_status"))
    event_date: Mapped[Optional[datetime]] = mapped_column(DATETIME(fsp=0), nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DT, nullable=True)
    recovered: Mapped[bool] = mapped_column(Boolean, default=False)
    recovered_at: Mapped[Optional[datetime]] = mapped_column(DT, nullable=True)
    recovered_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    returned_at: Mapped[Optional[datetime]] = mapped_column(DT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(foreign_keys=[user_id], lazy="selectin")
    images: Mapped[list[ItemImage]] = relationship(
        order_by="ItemImage.sort_order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class ItemImage(Base):
    __tablename__ = "item_images"
    __table_args__ = (UniqueConstraint("item_id", "sort_order", name="uq_item_image_slot"),)

    id: Mapped[str] = _pk()
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = _pk()
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    contact_number: Mapped[str] = mapped_column(String(30))
    proof: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        Enum("pending", "approved", "rejected", name="claim_status"), default="pending"
    )
    admin_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow)

    item: Mapped[Item] = relationship(foreign_keys=[item_id], lazy="selectin")
    user: Mapped[User] = relationship(foreign_keys=[user_id], lazy="selectin")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = _pk()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    item_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("items.id", ondelete="SET NULL"), nullable=True
    )
    message: Mapped[str] = mapped_column(String(1000))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = _pk()
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    item_name: Mapped[str] = mapped_column(String(255))
    user1_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    user2_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    last_message: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    last_message_at: Mapped[Optional[datetime]] = mapped_column(DT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow)

    user1: Mapped[User] = relationship(foreign_keys=[user1_id], lazy="selectin")
    user2: Mapped[User] = relationship(foreign_keys=[user2_id], lazy="selectin")
    hidden: Mapped[list[ConversationHidden]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )


class ConversationHidden(Base):
    __tablename__ = "conversation_hidden"

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    hidden_at: Mapped[datetime] = mapped_column(DT, default=utcnow)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = _pk()
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    receiver_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(String(1000))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)

    sender: Mapped[User] = relationship(foreign_keys=[sender_id], lazy="selectin")


class AdminMessage(Base):
    __tablename__ = "admin_messages"

    id: Mapped[str] = _pk()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    sender_role: Mapped[str] = mapped_column(Enum("user", "admin", name="admin_msg_role"))
    body: Mapped[str] = mapped_column(String(1000))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)

    user: Mapped[User] = relationship(foreign_keys=[user_id], lazy="selectin")
    item: Mapped[Item] = relationship(foreign_keys=[item_id], lazy="selectin")


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (UniqueConstraint("lost_item_id", "found_item_id", name="uq_match_pair"),)

    id: Mapped[str] = _pk()
    lost_item_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    found_item_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    confidence_score: Mapped[int] = mapped_column(SmallInteger)
    match_reason: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(
        Enum("pending", "confirmed", "rejected", "completed", name="match_status"),
        default="pending",
    )
    notified_at: Mapped[Optional[datetime]] = mapped_column(DT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow)

    lost_item: Mapped[Item] = relationship(foreign_keys=[lost_item_id], lazy="selectin")
    found_item: Mapped[Item] = relationship(foreign_keys=[found_item_id], lazy="selectin")


class OtpCode(Base):
    __tablename__ = "otp_codes"

    id: Mapped[str] = _pk()
    email: Mapped[str] = mapped_column(String(255))
    purpose: Mapped[str] = mapped_column(Enum("signup", "password_reset", name="otp_purpose"))
    code_hash: Mapped[str] = mapped_column(String(255))
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0)
    expires_at: Mapped[datetime] = mapped_column(DT)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
