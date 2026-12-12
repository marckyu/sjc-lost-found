from typing import Optional

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from ..core.database import SessionLocal
from ..core.realtime import hub
from ..dependencies.auth import user_from_token

router = APIRouter(tags=["realtime"])


def _identify(token: str) -> Optional[tuple[str, str]]:
    with SessionLocal() as db:
        user = user_from_token(db, token)
        return (user.id, user.role) if user else None


@router.websocket("/ws")
async def realtime_socket(ws: WebSocket, token: str = Query("")):
    """Pushes {collection, action, record} events. The client refetches what it shows."""
    who = await run_in_threadpool(_identify, token) if token else None
    if who is None:
        await ws.close(code=4401)
        return

    await hub.connect(ws, who[0], who[1])
    try:
        while True:
            text = await ws.receive_text()
            if text == "ping":
                await ws.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        hub.disconnect(ws)
