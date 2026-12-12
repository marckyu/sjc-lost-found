"""WebSocket hub: tells connected browsers that something changed (replaces PocketBase realtime).

Services call emit(db, ...) inside a request. Events are only sent after the DB transaction
commits (rolled-back changes are never announced).

Audience rules for emit():
    users=None            -> every signed-in client
    users=[ids], admins   -> those users, plus every admin if admins=True
    users=[], admins=True -> admins only
"""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

from fastapi import WebSocket
from sqlalchemy import event
from sqlalchemy.orm import Session

log = logging.getLogger("sjc.realtime")


class Hub:
    def __init__(self) -> None:
        self.clients: dict[WebSocket, tuple[str, str]] = {}
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    async def connect(self, ws: WebSocket, user_id: str, role: str) -> None:
        await ws.accept()
        self.clients[ws] = (user_id, role)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.pop(ws, None)

    async def _deliver(self, ev: dict) -> None:
        users = ev.get("users")
        admins = ev.get("admins", False)
        payload = {"collection": ev["collection"], "action": ev["action"], "record": ev["record"]}
        for ws, (uid, role) in list(self.clients.items()):
            if users is None or uid in users or (admins and role == "admin"):
                try:
                    await ws.send_json(payload)
                except Exception:
                    self.disconnect(ws)

    def publish(self, ev: dict) -> None:
        """Thread-safe: called from sync request handlers running in the threadpool."""
        if self.loop is not None and self.loop.is_running():
            asyncio.run_coroutine_threadsafe(self._deliver(ev), self.loop)


hub = Hub()


def emit(
    db: Session,
    collection: str,
    action: str,
    record: dict,
    users: Optional[list[str]] = None,
    admins: bool = False,
) -> None:
    db.info.setdefault("events", []).append(
        {
            "collection": collection,
            "action": action,
            "record": record,
            "users": None if users is None else list(dict.fromkeys(users)),
            "admins": admins,
        }
    )


@event.listens_for(Session, "after_commit")
def _publish_after_commit(session: Session) -> None:
    for ev in session.info.pop("events", []):
        hub.publish(ev)


@event.listens_for(Session, "after_rollback")
def _drop_after_rollback(session: Session) -> None:
    session.info.pop("events", None)
