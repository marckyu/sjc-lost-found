import secrets
import string

_ALPHABET = string.ascii_lowercase + string.digits


def new_id() -> str:
    """15-char lowercase alphanumeric id (same shape PocketBase used)."""
    return "".join(secrets.choice(_ALPHABET) for _ in range(15))
