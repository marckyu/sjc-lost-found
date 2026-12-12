from fastapi import APIRouter, Depends, File, Query, Request, UploadFile

from ..core.models import User
from ..dependencies.auth import get_current_user
from ..dependencies.common import base_url
from ..dependencies.services import get_user_service
from ..schemas.serializers import avatar_url, user_public
from ..services.user_service import UserService

router = APIRouter(tags=["users"])


@router.get("/users")
def list_users(
    request: Request,
    ids: str = Query("", max_length=2000),
    service: UserService = Depends(get_user_service),
    _user: User = Depends(get_current_user),
):
    """Public profile info (name + avatar only) for a list of user ids."""
    base = base_url(request)
    return [user_public(u, base) for u in service.list_public(ids)]


@router.put("/users/me/avatar")
def set_avatar(
    request: Request,
    avatar: UploadFile = File(...),
    service: UserService = Depends(get_user_service),
    user: User = Depends(get_current_user),
):
    service.set_avatar(user, avatar)
    return {"id": user.id, "avatar": avatar_url(base_url(request), user)}


@router.delete("/users/me/avatar")
def remove_avatar(
    service: UserService = Depends(get_user_service),
    user: User = Depends(get_current_user),
):
    service.remove_avatar(user)
    return {"id": user.id, "avatar": ""}


@router.get("/users/{user_id}")
def get_user(
    user_id: str,
    request: Request,
    service: UserService = Depends(get_user_service),
    _user: User = Depends(get_current_user),
):
    return user_public(service.get(user_id), base_url(request))
