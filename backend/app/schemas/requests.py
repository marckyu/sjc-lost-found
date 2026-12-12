"""Request bodies (JSON). camelCase on purpose so the frontend keeps its existing field names."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class SignupRequestOtp(BaseModel):
    fullName: str = Field(min_length=1, max_length=255)
    email: str = Field(max_length=255)


class SignupVerify(BaseModel):
    fullName: str = Field(min_length=1, max_length=255)
    email: str = Field(max_length=255)
    password: str = Field(min_length=6, max_length=72)
    otp: str = Field(min_length=6, max_length=6)


class LoginBody(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=1, max_length=72)


class PasswordRequestOtp(BaseModel):
    email: str = Field(max_length=255)


class PasswordVerifyOtp(BaseModel):
    email: str = Field(max_length=255)
    otp: str = Field(min_length=6, max_length=6)
    password: str = Field(min_length=6, max_length=72)


class NotificationCreate(BaseModel):
    userId: str = Field(min_length=1, max_length=15)
    itemId: Optional[str] = Field(default=None, max_length=15)
    message: str = Field(min_length=1, max_length=1000)


class ClaimCreate(BaseModel):
    itemId: str = Field(min_length=1, max_length=15)
    contactNumber: str = Field(min_length=1, max_length=30)
    proof: str = Field(min_length=1, max_length=5000)


class ReviewBody(BaseModel):
    adminNote: str = Field(default="", max_length=1000)


class MessageCreate(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class AdminMessageCreate(BaseModel):
    itemId: str = Field(min_length=1, max_length=15)
    text: str = Field(min_length=1, max_length=1000)
    userId: Optional[str] = Field(default=None, max_length=15)


class RunMatchingBody(BaseModel):
    itemId: Optional[str] = Field(default=None, max_length=15)


class CompareBody(BaseModel):
    itemId1: str = Field(min_length=1, max_length=15)
    itemId2: str = Field(min_length=1, max_length=15)
