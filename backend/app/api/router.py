from fastapi import APIRouter

from . import (
    admin_messages,
    auth,
    claims,
    conversations,
    files,
    items,
    matches,
    notifications,
    system,
    users,
    ws,
)

api_router = APIRouter(prefix="/api")

for module in (
    auth,
    users,
    files,
    items,
    notifications,
    claims,
    conversations,
    admin_messages,
    matches,
    system,
    ws,
):
    api_router.include_router(module.router)
