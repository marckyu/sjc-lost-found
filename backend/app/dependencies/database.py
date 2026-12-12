from typing import Iterator

from sqlalchemy.orm import Session

from ..core.database import SessionLocal


def get_db() -> Iterator[Session]:
    """One database session per request (shared by every dependency in that request)."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
