from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.models import Claim


class ClaimRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, claim_id: str) -> Optional[Claim]:
        return self.db.get(Claim, claim_id)

    def list_for_user(self, user_id: str) -> list[Claim]:
        return list(
            self.db.scalars(
                select(Claim).where(Claim.user_id == user_id).order_by(Claim.created_at.desc())
            ).all()
        )

    def list_all(self) -> list[Claim]:
        return list(self.db.scalars(select(Claim).order_by(Claim.created_at.desc())).all())

    def find_active(self, item_id: str, user_id: str) -> Optional[Claim]:
        """A pending or approved claim by this user for this item."""
        return self.db.scalars(
            select(Claim).where(
                Claim.item_id == item_id,
                Claim.user_id == user_id,
                Claim.status.in_(("pending", "approved")),
            )
        ).first()

    def pending_for_item(self, item_id: str, exclude_id: str) -> list[Claim]:
        return list(
            self.db.scalars(
                select(Claim).where(
                    Claim.item_id == item_id,
                    Claim.id != exclude_id,
                    Claim.status == "pending",
                )
            ).all()
        )

    def add(self, claim: Claim) -> Claim:
        self.db.add(claim)
        self.db.flush()
        return claim
