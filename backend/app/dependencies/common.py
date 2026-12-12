from fastapi import Request

from ..core.config import settings


def base_url(request: Request) -> str:
    """Public base URL of this API (used to build image links)."""
    if settings.api_public_url:
        return settings.api_public_url.rstrip("/")
    return str(request.base_url).rstrip("/")


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
