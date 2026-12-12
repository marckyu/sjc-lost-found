from fastapi import APIRouter, Depends

from ..core.models import User
from ..dependencies.auth import get_current_user, require_admin
from ..dependencies.services import get_notification_service
from ..schemas.requests import NotificationCreate
from ..schemas.serializers import notification_out
from ..services.notification_service import NotificationService

router = APIRouter(tags=["notifications"])


@router.get("/notifications")
def list_notifications(
    service: NotificationService = Depends(get_notification_service),
    user: User = Depends(get_current_user),
):
    return [notification_out(n) for n in service.list_for_user(user)]


@router.get("/notifications/unread-count")
def unread_count(
    service: NotificationService = Depends(get_notification_service),
    user: User = Depends(get_current_user),
):
    return {"count": service.unread_count(user)}


@router.post("/notifications", status_code=201)
def send_notification(
    body: NotificationCreate,
    service: NotificationService = Depends(get_notification_service),
    _admin: User = Depends(require_admin),
):
    return notification_out(service.send(body.userId, body.itemId, body.message))


@router.post("/notifications/read-all")
def mark_all_read(
    service: NotificationService = Depends(get_notification_service),
    user: User = Depends(get_current_user),
):
    service.mark_all_read(user)
    return {"success": True}


@router.patch("/notifications/{notif_id}/read")
def mark_read(
    notif_id: str,
    service: NotificationService = Depends(get_notification_service),
    user: User = Depends(get_current_user),
):
    return notification_out(service.mark_read(notif_id, user))


@router.delete("/notifications/{notif_id}")
def delete_notification(
    notif_id: str,
    service: NotificationService = Depends(get_notification_service),
    user: User = Depends(get_current_user),
):
    service.delete(notif_id, user)
    return {"success": True}
