from typing import Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from app.api.deps import check_origin, client_ip
from app.core.config import settings
from app.core.ratelimit import RateLimiter
from app.schemas.auth import (EmailRequest, LoginRequest, Message, PasswordResetConfirm, RegisterRequest,
                              TokenRequest, TokenResponse, to_public)
from app.services import auth_service as svc

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

REFRESH_COOKIE = "refresh_token"
COOKIE_PATH = "/api/v1/auth"  # the refresh cookie is only ever sent to auth endpoints

register_limit = RateLimiter("register", 10, 3600)
login_limit = RateLimiter("login", 30, 300)
reset_limit = RateLimiter("reset", 5, 3600)
refresh_limit = RateLimiter("refresh", 60, 300)


def _set_cookie(response: Response, raw: str) -> None:
    response.set_cookie(REFRESH_COOKIE, raw, max_age=settings.refresh_token_days * 86400, httponly=True,
                        secure=settings.secure_cookies, samesite="lax", path=COOKIE_PATH)


def _clear_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH, httponly=True,
                           secure=settings.secure_cookies, samesite="lax")


def _session(user: dict, access: str) -> TokenResponse:
    return TokenResponse(access_token=access, expires_in=settings.access_token_minutes * 60, user=to_public(user))


@router.post("/register", status_code=202, response_model=Message, dependencies=[Depends(register_limit)])
def register(body: RegisterRequest, request: Request):
    svc.register(body, client_ip(request))
    return Message(message=svc.GENERIC_REGISTER)  # same answer whether or not the email already exists


@router.post("/verify-email", response_model=Message, dependencies=[Depends(login_limit)])
def verify_email(body: TokenRequest, request: Request):
    svc.verify_email(body.token, client_ip(request))
    return Message(message="Email verified. You can sign in now.")


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(login_limit), Depends(check_origin)])
def login(body: LoginRequest, request: Request, response: Response):
    user, access, refresh = svc.login(body.email, body.password, client_ip(request))
    _set_cookie(response, refresh)
    return _session(user, access)


def _unauthorized_and_clear(detail: str) -> JSONResponse:
    # Headers set on the injected `response` are dropped when an exception is raised,
    # so a failed refresh returns its own response that also clears the stale cookie.
    resp = JSONResponse(status_code=401, content={"detail": detail})
    _clear_cookie(resp)
    return resp


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(refresh_limit), Depends(check_origin)])
def refresh(request: Request, response: Response, refresh_token: Optional[str] = Cookie(default=None)):
    if not refresh_token:
        return _unauthorized_and_clear("Not signed in.")
    try:
        user, access, new_refresh = svc.refresh_session(refresh_token, client_ip(request))
    except HTTPException as exc:
        if exc.status_code == 401:
            return _unauthorized_and_clear(str(exc.detail))
        raise
    _set_cookie(response, new_refresh)
    return _session(user, access)


@router.post("/logout", status_code=204, dependencies=[Depends(check_origin)])
def logout(request: Request, refresh_token: Optional[str] = Cookie(default=None)):
    svc.logout(refresh_token, client_ip(request))
    resp = Response(status_code=204)
    _clear_cookie(resp)
    return resp


@router.post("/password-reset/request", status_code=202, response_model=Message, dependencies=[Depends(reset_limit)])
def password_reset_request(body: EmailRequest, request: Request):
    svc.request_password_reset(body.email, client_ip(request))
    return Message(message=svc.GENERIC_RESET)


@router.post("/password-reset/confirm", response_model=Message, dependencies=[Depends(reset_limit)])
def password_reset_confirm(body: PasswordResetConfirm, request: Request):
    svc.confirm_password_reset(body.token, body.new_password, client_ip(request))
    return Message(message="Password updated. Please sign in again.")
