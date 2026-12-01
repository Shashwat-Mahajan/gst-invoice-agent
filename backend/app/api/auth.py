import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy.exc import IntegrityError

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
def register(payload: RegisterRequest, db=Depends(get_db)):
    """
    Creates a new organization plus its first user as OWNER.
    This is the only way to create an org in Phase 1 -- there's no
    super-admin/multi-org-invite flow yet, that's a post-MVP concern.

    An email can belong to one account only: login looks users up by email
    alone. The check below gives a clean 409 in the normal case; the unique
    index ux_users_email (migration b3d9e2a7c4f1) catches two simultaneous
    registrations, which are turned into the same 409.
    """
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
def login(form_data: OAuth2PasswordRequestForm = Depends(), db=Depends(get_db)):
    user = db.query(User).filter(User.email == form_data.username).first()
    if user is None or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )

    token = create_access_token(
        user_id=user.id, organization_id=str(user.organization_id), role=user.role.value
    )
    return TokenResponse(access_token=token)
