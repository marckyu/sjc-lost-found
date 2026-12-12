"""File storage (uploads, thumbnails) and image hashing (port of python-service/app.py)."""
from __future__ import annotations

import logging
import re
import shutil
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Optional

import imagehash
from fastapi import UploadFile
from PIL import Image, ImageOps

from ..core.config import settings
from ..Exceptions import BadRequestError
from .ids import new_id

log = logging.getLogger("sjc.images")

Image.MAX_IMAGE_PIXELS = 200_000_000

UPLOAD_ROOT = Path(settings.upload_dir).resolve()
KINDS = ("items", "avatars")

MAX_ITEM_IMAGE_BYTES = 10 * 1024 * 1024
MAX_AVATAR_BYTES = 5 * 1024 * 1024
MAX_HASH_DIM = 512

_FORMAT_EXT = {"JPEG": ".jpg", "PNG": ".png", "GIF": ".gif", "WEBP": ".webp"}
_OWNER_RE = re.compile(r"^[a-z0-9]{15}$")
_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}$")


# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
def owner_dir(kind: str, owner_id: str) -> Path:
    return UPLOAD_ROOT / kind / owner_id


def resolve_file(kind: str, owner_id: str, filename: str) -> Optional[Path]:
    """Return the path only if the arguments are well-formed and the file exists."""
    if kind not in KINDS or not _OWNER_RE.match(owner_id) or not _FILENAME_RE.match(filename):
        return None
    path = (owner_dir(kind, owner_id) / filename).resolve()
    try:
        path.relative_to(UPLOAD_ROOT)
    except ValueError:
        return None
    return path if path.is_file() else None


# --------------------------------------------------------------------------
# Saving / deleting
# --------------------------------------------------------------------------
def save_upload(kind: str, owner_id: str, upload: UploadFile, max_bytes: int) -> str:
    """Validate an uploaded image and store it. Returns the stored filename."""
    data = upload.file.read(max_bytes + 1)
    if not data:
        raise BadRequestError("Uploaded file is empty.")
    if len(data) > max_bytes:
        raise BadRequestError(f"Image is too large (max {max_bytes // (1024 * 1024)}MB).")

    try:
        with Image.open(BytesIO(data)) as probe:
            fmt = (probe.format or "").upper()
            probe.verify()
    except Exception:
        raise BadRequestError("File is not a valid image.")
    if fmt not in _FORMAT_EXT:
        raise BadRequestError("Only JPEG, PNG, GIF or WebP images are allowed.")

    directory = owner_dir(kind, owner_id)
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{new_id()}{_FORMAT_EXT[fmt]}"
    (directory / filename).write_bytes(data)
    return filename


def delete_file(kind: str, owner_id: str, filename: Optional[str]) -> None:
    if not filename:
        return
    path = resolve_file(kind, owner_id, filename)
    if path:
        try:
            path.unlink()
        except OSError:
            log.warning("Could not delete %s", path)
    thumbs = UPLOAD_ROOT / ".thumbs" / kind / owner_id
    if thumbs.is_dir():
        for t in thumbs.glob(f"*_{filename}"):
            try:
                t.unlink()
            except OSError:
                pass


def delete_owner_dir(kind: str, owner_id: str) -> None:
    if _OWNER_RE.match(owner_id):
        shutil.rmtree(owner_dir(kind, owner_id), ignore_errors=True)
        shutil.rmtree(UPLOAD_ROOT / ".thumbs" / kind / owner_id, ignore_errors=True)


# --------------------------------------------------------------------------
# Thumbnails (replacement for PocketBase's ?thumb=WxH)
# --------------------------------------------------------------------------
def make_thumb(kind: str, owner_id: str, filename: str, source: Path, w: int, h: int) -> Path:
    thumb_dir = UPLOAD_ROOT / ".thumbs" / kind / owner_id
    target = thumb_dir / f"{w}x{h}_{filename}"
    if target.is_file():
        return target
    try:
        thumb_dir.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as img:
            fmt = (img.format or "").upper()
            img = ImageOps.exif_transpose(img)
            img = ImageOps.fit(img, (w, h), method=Image.LANCZOS)
            if fmt == "JPEG":
                img.convert("RGB").save(target, format="JPEG", quality=85, optimize=True)
            elif fmt == "WEBP":
                img.save(target, format="WEBP", quality=85)
            else:
                img.save(target, format="PNG", optimize=True)
        return target
    except Exception:
        log.warning("Thumbnail failed for %s, serving the original", source, exc_info=True)
        return source


# --------------------------------------------------------------------------
# Image similarity (perceptual hashes)
# --------------------------------------------------------------------------
@lru_cache(maxsize=4096)
def _hash_cached(path_str: str, mtime_ns: int):
    with Image.open(path_str) as im:
        img = ImageOps.exif_transpose(im).convert("RGB")
    img.thumbnail((MAX_HASH_DIM, MAX_HASH_DIM), Image.LANCZOS)
    return (imagehash.phash(img), imagehash.dhash(img), imagehash.average_hash(img))


def _hashes(path: Path):
    try:
        return _hash_cached(str(path), path.stat().st_mtime_ns)
    except Exception as exc:
        log.warning("hash failed for %s: %s", path, exc)
        return None


def compare_hashes(h1, h2) -> float:
    if h1 is None or h2 is None:
        return 0.0
    phash_sim = 1 - (h1[0] - h2[0]) / 64
    dhash_sim = 1 - (h1[1] - h2[1]) / 64
    ahash_sim = 1 - (h1[2] - h2[2]) / 64
    combined = phash_sim * 0.5 + dhash_sim * 0.3 + ahash_sim * 0.2
    return max(0.0, min(1.0, combined))


def item_image_paths(item, limit: int = 5) -> list[Path]:
    paths: list[Path] = []
    for img in item.images[:limit]:
        p = resolve_file("items", item.id, img.filename)
        if p:
            paths.append(p)
    return paths


def item_image_similarity(item1, item2) -> float:
    """Best perceptual similarity (0..1) between any image of item1 and any image of item2."""
    paths1, paths2 = item_image_paths(item1), item_image_paths(item2)
    if not paths1 or not paths2:
        return 0.0
    hashes1 = [h for h in (_hashes(p) for p in paths1) if h is not None]
    hashes2 = [h for h in (_hashes(p) for p in paths2) if h is not None]
    best = 0.0
    for h1 in hashes1:
        for h2 in hashes2:
            best = max(best, compare_hashes(h1, h2))
    return round(best, 4)
