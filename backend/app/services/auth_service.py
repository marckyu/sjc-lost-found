import re
from datetime import timedelta

from fastapi import BackgroundTasks
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.models import User
from ..core.security import (
    DUMMY_HASH,
    generate_otp,
    hash_otp,
    hash_password,
    otp_matches,
    verify_password,
)
from ..Exceptions import BadRequestError, ConflictError, TooManyRequestsError
from ..repositories.otp_repository import OtpRepository
from ..repositories.user_repository import UserRepository
from ..utils.emailer import send_otp_email
from ..utils.ratelimit import RateLimiter
from ..utils.timeutil import utcnow

_PHINMAED = re.compile(r"^[a-z0-9._%+-]+@phinmaed\.com$")
_DIGITS6 = re.compile(r"^\d{6}$")

_INVALID_CODE = "Invalid or expired code. Please try again."

# Kept at module level so the counters survive across requests.
login_limiter = RateLimiter(limit=10, window_seconds=15 * 60)
otp_limiter = RateLimiter(limit=10, window_seconds=60 * 60)


def clean_phinmaed_email(raw: str) -> str:
    email = raw.strip().lower()
    if not _PHINMAED.match(email):
        raise BadRequestError("Please use your PHINMAEd email address.")
    return email


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        self.otps = OtpRepository(db)

    # ------------------------------------------------------------------ OTP helpers
    def _recently_sent(self, email: str, purpose: str) -> bool:
        last = self.otps.latest(email, purpose)
        if last is None:
            return False
        return (utcnow() - last.created_at).total_seconds() < settings.otp_resend_seconds

    def _issue_otp(self, background: BackgroundTasks, email: str, purpose: str, name: str) -> None:
        code = generate_otp()
        self.otps.replace(
            email,
            purpose,
            hash_otp(email, purpose, code),
            utcnow() + timedelta(minutes=settings.otp_ttl_minutes),
        )
        self.db.commit()
        background.add_task(send_otp_email, email, name, code, purpose)

    def _consume_otp(self, email: str, purpose: str, code: str) -> None:
        """Validates the newest code for this email and deletes it (the caller commits)."""
        if not _DIGITS6.match(code):
            raise BadRequestError(_INVALID_CODE)
        row = self.otps.latest(email, purpose)
        if (
            row is None
            or row.expires_at < utcnow()
            or row.attempts >= settings.otp_max_attempts
        ):
            raise BadRequestError(_INVALID_CODE)
        if not otp_matches(email, purpose, code, row.code_hash):
            row.attempts += 1
            self.db.commit()
            raise BadRequestError(_INVALID_CODE)
        self.otps.delete(row)

    # ------------------------------------------------------------------ sign up
    def signup_request_otp(
        self, full_name: str, email_raw: str, ip: str, background: BackgroundTasks
    ) -> None:
        email = clean_phinmaed_email(email_raw)
        name = full_name.strip()
        if not name:
            raise BadRequestError("Full name is required.")

        key = f"signup:{ip}"
        if not otp_limiter.allowed(key):
            raise TooManyRequestsError("Too many requests. Please try again later.")
        otp_limiter.record(key)

        if self.users.email_exists(email):
            raise ConflictError("An account with this email already exists.")
        if self._recently_sent(email, "signup"):
            raise TooManyRequestsError("Please wait a minute before requesting another code.")

        self._issue_otp(background, email, "signup", name)

    def signup_verify(self, full_name: str, email_raw: str, password: str, otp: str) -> User:
        email = clean_phinmaed_email(email_raw)
        name = full_name.strip()
        if not name:
            raise BadRequestError("Full name is required.")
        if self.users.email_exists(email):
            raise ConflictError("An account with this email already exists.")

        self._consume_otp(email, "signup", otp.strip())

        user = User(email=email, password_hash=hash_password(password), fullname=name, role="user")
        try:
            self.users.add(user)
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ConflictError("An account with this email already exists.")
        return user

    # ------------------------------------------------------------------ login
    def login(self, email_raw: str, password: str, ip: str) -> User:
        email = email_raw.strip().lower()
        key = f"{ip}:{email}"
        if not login_limiter.allowed(key):
            raise TooManyRequestsError("Too many failed attempts. Please try again in a few minutes.")

        user = self.users.get_by_email(email)
        # Hash even when the email is unknown so both cases take the same time.
        ok = verify_password(password, user.password_hash if user else DUMMY_HASH)
        if user is None or not ok:
            login_limiter.record(key)
            raise BadRequestError("Invalid email or password.")

        login_limiter.clear(key)
        return user

    # ------------------------------------------------------------------ password reset
    def password_request_otp(self, email_raw: str, ip: str, background: BackgroundTasks) -> None:
        email = email_raw.strip().lower()
        if not email:
            raise BadRequestError("Email required")

        key = f"reset:{ip}"
        if not otp_limiter.allowed(key):
            raise TooManyRequestsError("Too many requests. Please try again later.")
        otp_limiter.record(key)

        user = self.users.get_by_email(email)
        if user is not None and not self._recently_sent(email, "password_reset"):
            self._issue_otp(background, email, "password_reset", user.fullname)
        # The route answers the same way whether or not the account exists.

    def password_verify_otp(self, email_raw: str, otp: str, password: str) -> None:
        email = email_raw.strip().lower()
        user = self.users.get_by_email(email)
        if user is None:
            raise BadRequestError(_INVALID_CODE)

        self._consume_otp(email, "password_reset", otp.strip())
        user.password_hash = hash_password(password)  # also signs out every old token
        self.db.commit()
