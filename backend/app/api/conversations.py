from fastapi import APIRouter, Depends

from ..core.models import User
from ..dependencies.auth import get_current_user
from ..dependencies.services import get_conversation_service
from ..schemas.requests import MessageCreate
from ..schemas.serializers import conversation_out, message_out
from ..services.conversation_service import ConversationService

router = APIRouter(tags=["conversations"])


@router.get("/conversations")
def list_conversations(
    service: ConversationService = Depends(get_conversation_service),
    user: User = Depends(get_current_user),
):
    return [conversation_out(c) for c in service.list_for_user(user)]


@router.get("/conversations/{conv_id}")
def get_conversation(
    conv_id: str,
    service: ConversationService = Depends(get_conversation_service),
    user: User = Depends(get_current_user),
):
    return conversation_out(service.get_for_user(conv_id, user))


@router.post("/conversations/{conv_id}/hide")
def hide_conversation(
    conv_id: str,
    service: ConversationService = Depends(get_conversation_service),
    user: User = Depends(get_current_user),
):
    return {"deleted": service.hide(conv_id, user)}


@router.post("/conversations/{conv_id}/unhide")
def unhide_conversation(
    conv_id: str,
    service: ConversationService = Depends(get_conversation_service),
    user: User = Depends(get_current_user),
):
    service.unhide(conv_id, user)
    return {"success": True}


@router.get("/conversations/{conv_id}/messages")
def list_messages(
    conv_id: str,
    service: ConversationService = Depends(get_conversation_service),
    user: User = Depends(get_current_user),
):
    return [message_out(m) for m in service.list_messages(conv_id, user)]


@router.post("/conversations/{conv_id}/messages", status_code=201)
def send_message(
    conv_id: str,
    body: MessageCreate,
    service: ConversationService = Depends(get_conversation_service),
    user: User = Depends(get_current_user),
):
    return message_out(service.send_message(conv_id, user, body.text))


@router.post("/conversations/{conv_id}/read")
def mark_read(
    conv_id: str,
    service: ConversationService = Depends(get_conversation_service),
    user: User = Depends(get_current_user),
):
    service.mark_read(conv_id, user)
    return {"success": True}


@router.get("/messages/unread-count")
def unread_messages(
    service: ConversationService = Depends(get_conversation_service),
    user: User = Depends(get_current_user),
):
    return {"count": service.unread_count(user)}
