from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.core.security import decode_access_token
from app.repositories import users

bearer = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str:
    # Behind a proxy/load balancer this must be replaced with the trusted forwarded address.
    return request.client.host if request.client else "unknown"


def check_origin(request: Request) -> None:
    """CSRF defence for cookie-based endpoints (refresh/logout): browsers always send Origin on POST."""
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origin_list:
        raise HTTPException(403, "Origin not allowed.")


def get_current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> dict:
    unauthorized = HTTPException(401, "Not authenticated.", headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise unauthorized
    claims = decode_access_token(creds.credentials)
    if claims is None:
        raise unauthorized
    user = users.get_by_id(claims["sub"])  # role and status come from the database, not from the token
    if user is None or user.get("status") != "active":
        raise unauthorized
    return user


def require_roles(*roles: str, verified: bool = True):
    """Route guard. By default the role must also be verified (employers/educators after review)."""
    def dep(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in roles or (verified and not user.get("role_verified")):
            raise HTTPException(403, "You do not have permission to do this.")
        return user
    return dep
