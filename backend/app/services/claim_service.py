from typing import Optional

from sqlalchemy.orm import Session

from ..core.models import Claim, User
from ..core.realtime import emit
from ..Exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from ..repositories.claim_repository import ClaimRepository
from ..repositories.item_repository import ItemRepository
from ..utils.timeutil import utcnow
from .conversation_service import ConversationService
from .notification_service import NotificationService


class ClaimService:
    def __init__(self, db: Session):
        self.db = db
        self.claims = ClaimRepository(db)
        self.items = ItemRepository(db)
        self.notifications = NotificationService(db)
        self.conversations = ConversationService(db)

    def _emit_claim(self, claim: Claim, action: str) -> None:
        emit(
            self.db,
            "claims",
            action,
            {"id": claim.id, "userId": claim.user_id, "itemId": claim.item_id},
            users=[claim.user_id],
            admins=True,
        )

    @staticmethod
    def _review(claim: Claim, admin: User, status: str, note: Optional[str]) -> None:
        claim.status = status
        claim.reviewed_by = admin.id
        claim.reviewed_at = utcnow()
        claim.admin_note = note or None

    def _load_pending(self, claim_id: str) -> Claim:
        claim = self.claims.get(claim_id)
        if claim is None:
            raise NotFoundError("Claim not found.")
        if claim.status != "pending":
            raise ConflictError(f"This claim was already {claim.status}.")
        return claim

    # ------------------------------------------------------------------ user
    def create(self, user: User, item_id: str, contact_number: str, proof: str) -> Claim:
        item = self.items.get(item_id)
        if item is None:
            raise NotFoundError("Item not found.")
        if user.role == "admin":
            raise ForbiddenError("Admins cannot submit claims.")
        if item.user_id == user.id:
            raise BadRequestError("You cannot claim an item you reported yourself.")
        if item.status != "found" or not item.verified or item.recovered:
            raise BadRequestError("This item cannot be claimed right now.")
        if self.claims.find_active(item.id, user.id):
            raise ConflictError("You already have an active claim for this item.")

        claim = self.claims.add(
            Claim(
                item_id=item.id,
                user_id=user.id,
                contact_number=contact_number.strip(),
                proof=proof.strip(),
                status="pending",
            )
        )
        self._emit_claim(claim, "create")
        self.db.commit()
        return claim

    def mine(self, user: User) -> list[Claim]:
        return self.claims.list_for_user(user.id)

    # ------------------------------------------------------------------ admin
    def all(self) -> list[Claim]:
        return self.claims.list_all()

    def approve(self, claim_id: str, admin: User, admin_note: str) -> tuple[Claim, str]:
        """Approve in one transaction: notify the claimant, mark the item recovered, open the chat."""
        claim = self._load_pending(claim_id)
        item = claim.item
        note = admin_note.strip()

        self._review(claim, admin, "approved", note)
        self.notifications.create(
            claim.user_id,
            item.id,
            f'Great news! Your claim for "{item.item_name}" has been APPROVED. '
            f"Please visit the SJC office to claim your item.{' Note: ' + note if note else ''}",
        )
        self._emit_claim(claim, "update")

        item.recovered = True
        item.recovered_at = utcnow()
        item.recovered_by = admin.id
        emit(self.db, "items", "update", {"id": item.id})

        # Anyone else still waiting on this item can no longer receive it.
        for other in self.claims.pending_for_item(item.id, claim.id):
            reason = "This item was released to another claimant."
            self._review(other, admin, "rejected", reason)
            self.notifications.create(
                other.user_id,
                item.id,
                f'We\'re sorry, but your claim for "{item.item_name}" was not approved. Reason: {reason}',
            )
            self._emit_claim(other, "update")

        conv = self.conversations.get_or_create(item.id, item.item_name, item.user_id, claim.user_id)
        self.db.commit()
        return claim, conv.id

    def reject(self, claim_id: str, admin: User, admin_note: str) -> Claim:
        claim = self._load_pending(claim_id)
        note = admin_note.strip()

        self._review(claim, admin, "rejected", note)
        self.notifications.create(
            claim.user_id,
            claim.item_id,
            f'We\'re sorry, but your claim for "{claim.item.item_name}" was not approved.'
            f"{' Reason: ' + note if note else ''}",
        )
        self._emit_claim(claim, "update")
        self.db.commit()
        return claim
