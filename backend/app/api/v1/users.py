from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.api.deps import client_ip, get_current_user
from app.repositories import users
from app.schemas.auth import DeleteAccountRequest, ProfileUpdate, UserPublic, to_public
from app.services import auth_service as svc

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get("/me", response_model=UserPublic)
def me(user: dict = Depends(get_current_user)):
    return to_public(user)


@router.patch("/me", response_model=UserPublic)
def update_me(body: ProfileUpdate, user: dict = Depends(get_current_user)):
    """Only display name and language can be changed. Role, status and email are not editable here."""
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(422, "Nothing to update.")
    users.set_fields(user["_id"], changes)
    return to_public(users.get_by_id(user["_id"]))


@router.delete("/me", status_code=204)
def delete_me(body: DeleteAccountRequest, request: Request, user: dict = Depends(get_current_user)):
    """Starts account deletion: requires the password, ends all sessions, marks the account for erasure."""
    svc.request_deletion(user, body.password, client_ip(request))
    return Response(status_code=204)
