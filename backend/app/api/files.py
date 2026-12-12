import re
from typing import Literal, Optional

from fastapi import APIRouter
from fastapi.responses import FileResponse

from ..Exceptions import NotFoundError
from ..utils.images import make_thumb, resolve_file

router = APIRouter(tags=["files"])

_THUMB = re.compile(r"^(\d{2,4})x(\d{2,4})$")


@router.get("/files/{kind}/{owner_id}/{filename}")
def get_file(
    kind: Literal["items", "avatars"],
    owner_id: str,
    filename: str,
    thumb: Optional[str] = None,
):
    """Serves uploaded images. ?thumb=WxH returns a centre-cropped thumbnail (like PocketBase did)."""
    path = resolve_file(kind, owner_id, filename)
    if path is None:
        raise NotFoundError("File not found.")

    if thumb:
        m = _THUMB.match(thumb)
        if m:
            w, h = int(m.group(1)), int(m.group(2))
            if 16 <= w <= 1200 and 16 <= h <= 1200:
                path = make_thumb(kind, owner_id, filename, path, w, h)

    # File names are random and never reused, so they can be cached for a long time.
    return FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable"})
