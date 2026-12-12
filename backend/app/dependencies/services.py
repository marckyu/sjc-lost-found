"""Providers that build a service for the current request (all share the request's DB session)."""
from fastapi import Depends
from sqlalchemy.orm import Session

from ..services.admin_message_service import AdminMessageService
from ..services.auth_service import AuthService
from ..services.claim_service import ClaimService
from ..services.conversation_service import ConversationService
from ..services.item_service import ItemService
from ..services.match_service import MatchService
from ..services.notification_service import NotificationService
from ..services.user_service import UserService
from .database import get_db


def get_auth_service(db: Session = Depends(get_db)) -> AuthService:
    return AuthService(db)


def get_user_service(db: Session = Depends(get_db)) -> UserService:
    return UserService(db)


def get_item_service(db: Session = Depends(get_db)) -> ItemService:
    return ItemService(db)


def get_notification_service(db: Session = Depends(get_db)) -> NotificationService:
    return NotificationService(db)


def get_claim_service(db: Session = Depends(get_db)) -> ClaimService:
    return ClaimService(db)


def get_conversation_service(db: Session = Depends(get_db)) -> ConversationService:
    return ConversationService(db)


def get_admin_message_service(db: Session = Depends(get_db)) -> AdminMessageService:
    return AdminMessageService(db)


def get_match_service(db: Session = Depends(get_db)) -> MatchService:
    return MatchService(db)
