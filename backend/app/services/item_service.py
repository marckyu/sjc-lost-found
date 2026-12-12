from typing import Optional

from fastapi import BackgroundTasks, UploadFile
from sqlalchemy.orm import Session

from ..core.models import CATEGORIES, Item, User
from ..core.realtime import emit
from ..Exceptions import BadRequestError, ConflictError, NotFoundError
from ..repositories.item_repository import ItemRepository
from ..utils.images import MAX_ITEM_IMAGE_BYTES, delete_owner_dir, save_upload
from ..utils.timeutil import parse_dt, utcnow
from .admin_message_service import AdminMessageService
from .match_service import MatchService
from .notification_service import NotificationService

MAX_IMAGES = 5


class ItemService:
    def __init__(self, db: Session):
        self.db = db
        self.items = ItemRepository(db)
        self.notifications = NotificationService(db)
        self.admin_messages = AdminMessageService(db)
        self.matches = MatchService(db)

    def search(
        self, q: Optional[str], status: Optional[str], category: Optional[str]
    ) -> list[Item]:
        if status and status not in ("lost", "found", "pending"):
            raise BadRequestError("Invalid status filter.")
        if category and category not in CATEGORIES:
            raise BadRequestError("Invalid category filter.")
        return self.items.search(q, status, category)

    def get(self, item_id: str) -> Item:
        item = self.items.get(item_id)
        if item is None:
            raise NotFoundError("Item not found.")
        return item

    def create(
        self,
        user: User,
        item_name: str,
        location: str,
        description: str,
        status: str,
        category: str,
        date: Optional[str],
        images: list[UploadFile],
    ) -> Item:
        name = item_name.strip()
        place = location.strip()
        desc = description.strip()
        if not name or len(name) > 150:
            raise BadRequestError("Item name is required (max 150 characters).")
        if not place or len(place) > 255:
            raise BadRequestError("Location is required (max 255 characters).")
        if not desc or len(desc) > 5000:
            raise BadRequestError("Description is required (max 5000 characters).")
        if status not in ("lost", "found"):
            raise BadRequestError("Status must be 'lost' or 'found'.")
        if category not in CATEGORIES:
            raise BadRequestError("Invalid category.")
        files = [f for f in images if f.filename]
        if len(files) > MAX_IMAGES:
            raise BadRequestError(f"You can upload at most {MAX_IMAGES} images.")

        item = self.items.add(
            Item(
                user_id=user.id,
                item_name=name,
                category=category,
                location=place,
                description=desc,
                status=status,
                event_date=parse_dt(date),
                verified=False,
                recovered=False,
            )
        )

        try:
            for index, upload in enumerate(files):
                filename = save_upload("items", item.id, upload, MAX_ITEM_IMAGE_BYTES)
                self.items.add_image(item.id, filename, index)
            emit(self.db, "items", "create", {"id": item.id})
            self.db.commit()
        except Exception:
            self.db.rollback()
            delete_owner_dir("items", item.id)
            raise

        return item

    def verify(
        self, item_id: str, admin: User, background: BackgroundTasks
    ) -> tuple[Item, int, bool]:
        """Verify a report, run AI matching for it, notify the reporter and open an admin thread.

        Returns (item, matches_found, already_verified).
        """
        item = self.get(item_id)
        if item.recovered:
            raise ConflictError("This item is already recovered.")
        if item.verified:
            return item, 0, True

        item.verified = True
        item.verified_at = utcnow()
        self.db.flush()

        result = self.matches.run_matching(background, trigger=item, notify=True)

        message = f'Good news! Your report "{item.item_name}" has been verified by the admin.'
        self.notifications.create(item.user_id, item.id, message)
        self.admin_messages.post(item.user, item, admin, message)
        emit(self.db, "items", "update", {"id": item.id})
        self.db.commit()
        return item, result["found"], False

    def recover(self, item_id: str, admin: User) -> tuple[Item, bool]:
        """Mark as recovered and tell the reporter. Returns (item, already_recovered)."""
        item = self.get(item_id)
        if item.recovered:
            return item, True

        item.recovered = True
        item.recovered_at = utcnow()
        item.recovered_by = admin.id

        message = f'Great news! "{item.item_name}" has been marked as recovered. Thank you for reporting!'
        self.notifications.create(item.user_id, item.id, message)
        self.admin_messages.post(item.user, item, admin, message)
        emit(self.db, "items", "update", {"id": item.id})
        self.db.commit()
        return item, False
