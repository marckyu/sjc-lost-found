"""Create (or promote) an admin account.

Usage (from the backend/ folder):
    python -m app.scripts.create_admin sjc.office@phinmaed.com "SJC Office"
"""
import getpass
import re
import sys

from sqlalchemy import select

from ..core.database import SessionLocal
from ..core.models import User
from ..core.security import hash_password


def main() -> int:
    if len(sys.argv) < 2:
        print('Usage: python -m app.scripts.create_admin <email> ["Full Name"]')
        return 1

    email = sys.argv[1].strip().lower()
    name = sys.argv[2].strip() if len(sys.argv) > 2 else "Administrator"
    if not re.fullmatch(r"[a-z0-9._%+-]+@phinmaed\.com", email):
        print("Email must be a @phinmaed.com address.")
        return 1

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            user.role = "admin"
            db.commit()
            print(f"{email} already existed and is now an admin. Password unchanged.")
            return 0

        password = getpass.getpass("Password (min 6 chars): ")
        if len(password) < 6 or len(password) > 72:
            print("Password must be 6-72 characters.")
            return 1
        if password != getpass.getpass("Repeat password: "):
            print("Passwords do not match.")
            return 1

        db.add(User(email=email, password_hash=hash_password(password), fullname=name, role="admin"))
        db.commit()
        print(f"Admin created: {email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
