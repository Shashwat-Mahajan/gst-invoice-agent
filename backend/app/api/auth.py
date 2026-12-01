import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy.exc import IntegrityError

from app.api.limits import (
    LOGIN_FAILURES,
    REGISTRATIONS,
    client_ip,
    too_many_requests,
)
from app.core.auth import hash_password, verify_password, create_access_token
from app.core.db import get_db
from app.models.organization import Organization
from app.models.user import User, UserRole

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    organization_name: str
    email: EmailStr
    password: str
    full_name: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post(
    "/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED
)
def register(request: Request, payload: RegisterRequest, db=Depends(get_db)):
    """
    Creates a new organization plus its first user as OWNER.
    This is the only way to create an org in Phase 1 -- there's no
    super-admin/multi-org-invite flow yet, that's a post-MVP concern.

    An email can belong to one account only: login looks users up by email
    alone. The check below gives a clean 409 in the normal case; the unique
    index ux_users_email (migration b3d9e2a7c4f1) catches two simultaneous
    registrations, which are turned into the same 409.

    Rate limited per client address (see api/limits.py).
    """
    wait = REGISTRATIONS.allow(client_ip(request))
    if wait:
        raise too_many_requests(wait)

    duplicate = HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="An account with this email already exists.",
    )
    if db.query(User).filter(User.email == payload.email).first() is not None:
        raise duplicate

    org = Organization(id=str(uuid.uuid4()), name=payload.organization_name)
    db.add(org)
    db.flush()  # get org.id without committing yet

    user = User(
        id=str(uuid.uuid4()),
        organization_id=org.id,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role=UserRole.OWNER,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise duplicate

    token = create_access_token(
        user_id=user.id, organization_id=org.id, role=user.role.value
    )
    return TokenResponse(access_token=token)


@router.post("/login", response_model=TokenResponse)
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db=Depends(get_db),
):
    # Failed attempts are counted per (client address, email); a correct
    # login clears the count. A blocked key is refused before the password
    # is even checked, so guessing gets no feedback while blocked.
    key = f"{client_ip(request)}|{form_data.username.strip().lower()}"
    wait = LOGIN_FAILURES.retry_after(key)
    if wait:
        raise too_many_requests(wait)

    user = db.query(User).filter(User.email == form_data.username).first()
    if user is None or not verify_password(form_data.password, user.hashed_password):
        LOGIN_FAILURES.record(key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )

    LOGIN_FAILURES.reset(key)
    token = create_access_token(
        user_id=user.id, organization_id=str(user.organization_id), role=user.role.value
    )
    return TokenResponse(access_token=token)
