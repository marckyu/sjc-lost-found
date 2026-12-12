from datetime import datetime
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..core.models import OtpCode


class OtpRepository:
    def __init__(self, db: Session):
        self.db = db

    def latest(self, email: str, purpose: str) -> Optional[OtpCode]:
        return self.db.scalars(
            select(OtpCode)
            .where(OtpCode.email == email, OtpCode.purpose == purpose)
            .order_by(OtpCode.created_at.desc())
        ).first()

    def replace(self, email: str, purpose: str, code_hash: str, expires_at: datetime) -> OtpCode:
        """Only one active code per email and purpose."""
        self.db.execute(delete(OtpCode).where(OtpCode.email == email, OtpCode.purpose == purpose))
        otp = OtpCode(email=email, purpose=purpose, code_hash=code_hash, expires_at=expires_at)
        self.db.add(otp)
        self.db.flush()
        return otp

    def delete(self, otp: OtpCode) -> None:
        self.db.delete(otp)
