from fastapi import APIRouter, Depends

from ..core.models import User
from ..dependencies.auth import require_admin
from ..dependencies.services import get_item_service
from ..schemas.requests import CompareBody
from ..services.item_service import ItemService
from ..utils.images import item_image_similarity

router = APIRouter(tags=["system"])


@router.post("/images/compare")
def compare_items(
    body: CompareBody,
    service: ItemService = Depends(get_item_service),
    _admin: User = Depends(require_admin),
):
    """Perceptual similarity (0..1) of two items' photos. Matching uses the same function internally."""
    a = service.get(body.itemId1)
    b = service.get(body.itemId2)
    similarity = item_image_similarity(a, b)
    return {"similarity": similarity, "confidence": round(similarity * 100, 2)}
