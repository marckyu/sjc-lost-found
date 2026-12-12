from fastapi import APIRouter, BackgroundTasks, Depends, Request

from ..core.models import User
from ..dependencies.auth import get_current_user
from ..dependencies.common import base_url, client_ip
from ..dependencies.services import get_auth_service
from ..core.security import create_token
from ..schemas.requests import (
    LoginBody,
    PasswordRequestOtp,
    PasswordVerifyOtp,
    SignupRequestOtp,
    SignupVerify,
)
from ..schemas.serializers import user_me
from ..services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


# Sign up (two steps: email a code, then verify it and create the account)
@router.post("/signup/request-otp")
def signup_request_otp(
    body: SignupRequestOtp,
    request: Request,
    background: BackgroundTasks,
    service: AuthService = Depends(get_auth_service),
):
    service.signup_request_otp(body.fullName, body.email, client_ip(request), background)
    return {"message": "Verification code sent."}


@router.post("/signup/verify")
def signup_verify(body: SignupVerify, service: AuthService = Depends(get_auth_service)):
    user = service.signup_verify(body.fullName, body.email, body.password, body.otp)
    return {"id": user.id, "email": user.email, "fullname": user.fullname, "role": user.role}


# Session
@router.post("/login")
def login(body: LoginBody, request: Request, service: AuthService = Depends(get_auth_service)):
    user = service.login(body.email, body.password, client_ip(request))
    return {"token": create_token(user), "user": user_me(user, base_url(request))}


@router.post("/refresh")
def refresh(request: Request, user: User = Depends(get_current_user)):
    return {"token": create_token(user), "user": user_me(user, base_url(request))}


@router.get("/me")
def me(request: Request, user: User = Depends(get_current_user)):
    return user_me(user, base_url(request))


# Password reset
@router.post("/password/request-otp")
def password_request_otp(
    body: PasswordRequestOtp,
    request: Request,
    background: BackgroundTasks,
    service: AuthService = Depends(get_auth_service),
):
    service.password_request_otp(body.email, client_ip(request), background)
    # Same answer whether or not the account exists.
    return {"message": "If an account exists, an OTP has been sent."}


@router.post("/password/verify-otp")
def password_verify_otp(body: PasswordVerifyOtp, service: AuthService = Depends(get_auth_service)):
    service.password_verify_otp(body.email, body.otp, body.password)
    return {"success": True, "message": "Password successfully reset"}
