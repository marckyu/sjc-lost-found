from fastapi import APIRouter, BackgroundTasks, Depends

from ..core.models import User
from ..dependencies.auth import get_current_user, require_admin
from ..dependencies.services import get_match_service
from ..schemas.requests import RunMatchingBody
from ..schemas.serializers import match_out
from ..services.match_service import MatchService

router = APIRouter(tags=["matches"])


@router.get("/matches")
def list_matches(
    service: MatchService = Depends(get_match_service),
    user: User = Depends(get_current_user),
):
    return [match_out(m) for m in service.list_for(user)]


@router.post("/matches/run")
def run_matching(
    body: RunMatchingBody,
    background: BackgroundTasks,
    service: MatchService = Depends(get_match_service),
    _admin: User = Depends(require_admin),
):
    result = service.run(body.itemId, background)
    return {
        "matches": [match_out(m) for m in result["matches"]],
        "found": result["found"],
        "created": result["created"],
    }


@router.post("/matches/{match_id}/confirm")
def confirm_match(
    match_id: str,
    service: MatchService = Depends(get_match_service),
    user: User = Depends(get_current_user),
):
    match, conversation_id = service.confirm(match_id, user)
    return {"match": match_out(match), "conversationId": conversation_id}


@router.post("/matches/{match_id}/reject")
def reject_match(
    match_id: str,
    service: MatchService = Depends(get_match_service),
    user: User = Depends(get_current_user),
):
    return {"match": match_out(service.reject(match_id, user))}


@router.post("/matches/{match_id}/return")
def return_match(
    match_id: str,
    service: MatchService = Depends(get_match_service),
    user: User = Depends(get_current_user),
):
    """The item was handed back: close both reports and the match in one step."""
    return {"match": match_out(service.mark_returned(match_id, user))}
