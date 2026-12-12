from typing import Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Query,
    Request,
    UploadFile,
)

from ..core.models import User
from ..dependencies.auth import get_current_user, get_optional_user, require_admin
from ..dependencies.common import base_url
from ..dependencies.services import get_item_service
from ..schemas.serializers import item_out
from ..services.item_service import ItemService

router = APIRouter(tags=["items"])


@router.get("/items")
def list_items(
    request: Request,
    q: Optional[str] = Query(None, max_length=100),
    status: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    service: ItemService = Depends(get_item_service),
    viewer: Optional[User] = Depends(get_optional_user),
):
    base = base_url(request)
    return [item_out(i, base, viewer) for i in service.search(q, status, category)]


@router.get("/items/{item_id}")
def get_item(
    item_id: str,
    request: Request,
    service: ItemService = Depends(get_item_service),
    viewer: Optional[User] = Depends(get_optional_user),
):
    return item_out(service.get(item_id), base_url(request), viewer)


@router.post("/items", status_code=201)
def create_item(
    itemName: str = Form(...),
    location: str = Form(...),
    description: str = Form(...),
    status: str = Form(...),
    category: str = Form("others"),
    date: Optional[str] = Form(None),
    images: list[UploadFile] = File(default=[]),
    service: ItemService = Depends(get_item_service),
    user: User = Depends(get_current_user),
):
    item = service.create(user, itemName, location, description, status, category, date, images)
    return {"id": item.id}


@router.post("/items/{item_id}/verify")
def verify_item(
    item_id: str,
    request: Request,
    background: BackgroundTasks,
    service: ItemService = Depends(get_item_service),
    admin: User = Depends(require_admin),
):
    """Verify a report, then run AI matching for it, notify the reporter and open an admin thread."""
    item, matches_found, already = service.verify(item_id, admin, background)
    return {
        "item": item_out(item, base_url(request), admin),
        "matchesFound": matches_found,
        "alreadyVerified": already,
    }


@router.post("/items/{item_id}/recover")
def recover_item(
    item_id: str,
    request: Request,
    service: ItemService = Depends(get_item_service),
    admin: User = Depends(require_admin),
):
    item, already = service.recover(item_id, admin)
    return {"item": item_out(item, base_url(request), admin), "alreadyRecovered": already}
