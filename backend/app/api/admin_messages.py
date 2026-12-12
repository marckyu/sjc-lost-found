from typing import Optional

from fastapi import APIRouter, Depends, Query

from ..core.models import User
from ..dependencies.auth import get_current_user
from ..dependencies.services import get_admin_message_service
from ..schemas.requests import AdminMessageCreate
from ..schemas.serializers import admin_message_out
from ..services.admin_message_service import AdminMessageService

router = APIRouter(tags=["admin-messages"])


@router.get("/admin-messages")
def list_admin_messages(
    service: AdminMessageService = Depends(get_admin_message_service),
    user: User = Depends(get_current_user),
):
    """Admin: every message (newest first). User: their own messages (oldest first)."""
    return [admin_message_out(m) for m in service.list_for(user)]


@router.get("/admin-messages/threads/{item_id}")
def get_thread(
    item_id: str,
    userId: Optional[str] = Query(None, max_length=15),
    service: AdminMessageService = Depends(get_admin_message_service),
    user: User = Depends(get_current_user),
):
    return [admin_message_out(m) for m in service.thread(user, item_id, userId)]


@router.post("/admin-messages", status_code=201)
def send_admin_message(
    body: AdminMessageCreate,
    service: AdminMessageService = Depends(get_admin_message_service),
    user: User = Depends(get_current_user),
):
    message = service.send(user, body.itemId, body.text, body.userId)
    return {"id": message.id}


@router.post("/admin-messages/threads/{item_id}/read")
def mark_thread_read(
    item_id: str,
    userId: Optional[str] = Query(None, max_length=15),
    service: AdminMessageService = Depends(get_admin_message_service),
    user: User = Depends(get_current_user),
):
    service.mark_thread_read(user, item_id, userId)
    return {"success": True}
