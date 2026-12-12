from datetime import datetime, timezone
from typing import Optional


def utcnow() -> datetime:
    """Naive UTC datetime (what we store in MySQL DATETIME columns)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(dt: Optional[datetime]) -> Optional[str]:
    """Serialize a stored (naive UTC) datetime as ISO-8601 with a Z suffix."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_dt(value: Optional[str]) -> Optional[datetime]:
    """Parse an ISO string from the client into naive UTC. Returns None if invalid/empty."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt
