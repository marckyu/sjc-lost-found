from typing import Optional

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, aliased

from ..core.models import Item, Match


class MatchRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, match_id: str) -> Optional[Match]:
        return self.db.get(Match, match_id)

    def list_all(self) -> list[Match]:
        return list(self.db.scalars(select(Match).order_by(Match.confidence_score.desc())).all())

    def list_for_user(self, user_id: str) -> list[Match]:
        """Matches where one of the two reports belongs to this user."""
        lost = aliased(Item)
        found = aliased(Item)
        stmt = (
            select(Match)
            .join(lost, Match.lost_item_id == lost.id)
            .join(found, Match.found_item_id == found.id)
            .where(or_(lost.user_id == user_id, found.user_id == user_id))
            .order_by(Match.confidence_score.desc())
        )
        return list(self.db.scalars(stmt).all())

    def find_pair(self, item_a: str, item_b: str) -> Optional[Match]:
        """The match between two items, whichever one is stored as lost/found."""
        return self.db.scalars(
            select(Match).where(
                or_(
                    and_(Match.lost_item_id == item_a, Match.found_item_id == item_b),
                    and_(Match.lost_item_id == item_b, Match.found_item_id == item_a),
                )
            )
        ).first()

    def add(self, match: Match) -> Match:
        self.db.add(match)
        self.db.flush()
        return match

    def pending_for_items(self, exclude_id: str, item_ids: list[str]) -> list[Match]:
        return list(
            self.db.scalars(
                select(Match).where(
                    Match.id != exclude_id,
                    Match.status == "pending",
                    or_(Match.lost_item_id.in_(item_ids), Match.found_item_id.in_(item_ids)),
                )
            ).all()
        )
