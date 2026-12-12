from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.models import Item, ItemImage


class ItemRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, item_id: str) -> Optional[Item]:
        return self.db.get(Item, item_id)

    def search(
        self,
        q: Optional[str] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
    ) -> list[Item]:
        stmt = select(Item).order_by(Item.created_at.desc())
        if status:
            stmt = stmt.where(Item.status == status)
        if category:
            stmt = stmt.where(Item.category == category)
        if q and q.strip():
            term = q.strip()
            stmt = stmt.where(
                Item.item_name.icontains(term, autoescape=True)
                | Item.description.icontains(term, autoescape=True)
            )
        return list(self.db.scalars(stmt).all())

    def list_for_matching(self, only_verified: bool) -> list[Item]:
        stmt = select(Item).where(Item.recovered.is_(False))
        if only_verified:
            stmt = stmt.where(Item.verified.is_(True))
        return list(self.db.scalars(stmt).all())

    def add(self, item: Item) -> Item:
        self.db.add(item)
        self.db.flush()
        return item

    def add_image(self, item_id: str, filename: str, sort_order: int) -> None:
        self.db.add(ItemImage(item_id=item_id, filename=filename, sort_order=sort_order))
