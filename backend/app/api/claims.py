from fastapi import APIRouter, Depends

from ..core.models import User
from ..dependencies.auth import get_current_user, require_admin
from ..dependencies.services import get_claim_service
from ..schemas.requests import ClaimCreate, ReviewBody
from ..schemas.serializers import claim_out
from ..services.claim_service import ClaimService

router = APIRouter(tags=["claims"])


@router.post("/claims", status_code=201)
def create_claim(
    body: ClaimCreate,
    service: ClaimService = Depends(get_claim_service),
    user: User = Depends(get_current_user),
):
    claim = service.create(user, body.itemId, body.contactNumber, body.proof)
    return {"id": claim.id}


@router.get("/claims/mine")
def my_claims(
    service: ClaimService = Depends(get_claim_service),
    user: User = Depends(get_current_user),
):
    return [claim_out(c) for c in service.mine(user)]


@router.get("/claims")
def all_claims(
    service: ClaimService = Depends(get_claim_service),
    _admin: User = Depends(require_admin),
):
    return [claim_out(c) for c in service.all()]


@router.post("/claims/{claim_id}/approve")
def approve_claim(
    claim_id: str,
    body: ReviewBody,
    service: ClaimService = Depends(get_claim_service),
    admin: User = Depends(require_admin),
):
    """Approve in one transaction: notify claimant, mark the item recovered, open the chat."""
    claim, conversation_id = service.approve(claim_id, admin, body.adminNote)
    return {"claim": claim_out(claim), "conversationId": conversation_id}


@router.post("/claims/{claim_id}/reject")
def reject_claim(
    claim_id: str,
    body: ReviewBody,
    service: ClaimService = Depends(get_claim_service),
    admin: User = Depends(require_admin),
):
    return {"claim": claim_out(service.reject(claim_id, admin, body.adminNote))}
