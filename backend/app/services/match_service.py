from typing import Optional

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.models import Item, Match, User
from ..core.realtime import emit
from ..Exceptions import ConflictError, NotFoundError
from ..repositories.item_repository import ItemRepository
from ..repositories.match_repository import MatchRepository
from ..utils.emailer import send_match_emails
from ..utils.images import item_image_similarity
from ..utils.matching import build_reason, find_matches, js_round
from ..utils.timeutil import utcnow
from .conversation_service import ConversationService
from .notification_service import NotificationService


class MatchService:
    def __init__(self, db: Session):
        self.db = db
        self.matches = MatchRepository(db)
        self.items = ItemRepository(db)
        self.notifications = NotificationService(db)
        self.conversations = ConversationService(db)

    # ------------------------------------------------------------------ helpers
    def _load(self, match_id: str, user: User) -> Match:
        match = self.matches.get(match_id)
        if match is None:
            raise NotFoundError("Match not found.")
        owners = (match.lost_item.user_id, match.found_item.user_id)
        if user.role != "admin" and user.id not in owners:
            raise NotFoundError("Match not found.")
        return match

    def _emit_match(self, match: Match) -> None:
        emit(
            self.db,
            "matches",
            "update",
            {"id": match.id, "lostItemId": match.lost_item_id, "foundItemId": match.found_item_id},
            users=[match.lost_item.user_id, match.found_item.user_id],
            admins=True,
        )

    # ------------------------------------------------------------------ queries
    def list_for(self, user: User) -> list[Match]:
        """Admins see every match. Users only see matches that involve one of their own reports."""
        if user.role == "admin":
            return self.matches.list_all()
        return self.matches.list_for_user(user.id)

    # ------------------------------------------------------------------ AI matching
    def run(self, item_id: Optional[str], background: BackgroundTasks) -> dict:
        """Admin-triggered run (optionally focused on one item)."""
        trigger = None
        if item_id:
            trigger = self.items.get(item_id)
            if trigger is None:
                raise NotFoundError("Item not found.")
        result = self.run_matching(background, trigger=trigger, notify=True)
        self.db.commit()
        return result

    def run_matching(
        self,
        background: BackgroundTasks,
        trigger: Optional[Item] = None,
        notify: bool = True,
    ) -> dict:
        """Score every lost/found pair, store new matches, and alert the owners once per new match.

        Does not commit (the caller does). Returns
        {"matches": [Match...], "found": <pairs over threshold>, "created": <new rows>}.
        """
        items = self.items.list_for_matching(settings.match_only_verified)
        results = find_matches(items, settings.match_threshold)
        if trigger is not None:
            results = [r for r in results if trigger.id in (r.lost.id, r.found.id)]

        matches: list[Match] = []
        created = 0

        for r in results:
            lost: Item = r.lost
            found: Item = r.found

            image_score = item_image_similarity(lost, found)
            final_score = min(100, r.score + js_round(image_score * 15))
            reason = build_reason(r.breakdown, image_score)

            match = self.matches.find_pair(lost.id, found.id)
            if match is None:
                match = self.matches.add(
                    Match(
                        lost_item_id=lost.id,
                        found_item_id=found.id,
                        confidence_score=final_score,
                        match_reason=reason[:500],
                        status="pending",
                    )
                )
                created += 1
                emit(
                    self.db,
                    "matches",
                    "create",
                    {"id": match.id, "lostItemId": lost.id, "foundItemId": found.id},
                    users=[lost.user_id, found.user_id],
                    admins=True,
                )
                if notify:
                    self._notify_new_match(background, match, lost, found, final_score, reason)
            matches.append(match)

        return {"matches": matches, "found": len(results), "created": created}

    def _notify_new_match(
        self,
        background: BackgroundTasks,
        match: Match,
        lost: Item,
        found: Item,
        score: int,
        reason: str,
    ) -> None:
        self.notifications.create(
            lost.user_id,
            found.id,
            f'Potential match found! "{found.item_name}" ({score}% confidence). '
            "Check your items to view the match.",
        )
        if found.user_id != lost.user_id:
            self.notifications.create(
                found.user_id,
                lost.id,
                f'Potential match found! "{lost.item_name}" ({score}% confidence). '
                "Check your items to view the match.",
            )

        match.notified_at = utcnow()

        payload = {
            "score": score,
            "reason": reason,
            "lost_name": lost.item_name,
            "lost_location": lost.location,
            "found_name": found.item_name,
            "found_location": found.location,
            "lost_owner": {"email": lost.user.email, "name": lost.user.display_name},
            "found_owner": {"email": found.user.email, "name": found.user.display_name},
        }
        # Runs after the response is sent (so after the request's commit).
        background.add_task(send_match_emails, payload)

    # ------------------------------------------------------------------ owner / admin actions
    def confirm(self, match_id: str, user: User) -> tuple[Match, Optional[str]]:
        match = self._load(match_id, user)
        if match.status == "pending":
            match.status = "confirmed"
        elif match.status != "confirmed":
            raise ConflictError(f"This match is already {match.status}.")

        lost, found = match.lost_item, match.found_item
        conversation_id = None

        if lost.user_id != found.user_id:
            title = f"{lost.item_name} \u2194 {found.item_name}"
            conv = self.conversations.get_or_create(lost.id, title, lost.user_id, found.user_id)
            conversation_id = conv.id

            # Tell whoever did not press the button.
            for owner_id, item in ((lost.user_id, lost), (found.user_id, found)):
                if owner_id != user.id:
                    self.notifications.create(
                        owner_id,
                        item.id,
                        f'A match was confirmed for your report "{item.item_name}". '
                        "Open Messages to coordinate the return.",
                    )

        self._emit_match(match)
        self.db.commit()
        return match, conversation_id

    def reject(self, match_id: str, user: User) -> Match:
        match = self._load(match_id, user)
        if match.status == "completed":
            raise ConflictError("This match is already completed.")
        if match.status != "rejected":
            match.status = "rejected"
            self._emit_match(match)
            self.db.commit()
        return match

    def mark_returned(self, match_id: str, user: User) -> Match:
        """The item was handed back: close both reports and the match in one step."""
        match = self._load(match_id, user)
        if match.status == "completed":
            return match
        if match.status != "confirmed":
            raise ConflictError("Only a confirmed match can be marked as returned.")

        now = utcnow()
        lost, found = match.lost_item, match.found_item
        for item in {lost.id: lost, found.id: found}.values():
            item.recovered = True
            item.returned_at = now
            emit(self.db, "items", "update", {"id": item.id})
        match.status = "completed"

        # Other suggestions for these two items are now moot.
        for other in self.matches.pending_for_items(match.id, [lost.id, found.id]):
            other.status = "rejected"
            self._emit_match(other)

        self._emit_match(match)
        self.db.commit()
        return match
