"""API router for user registration, JWT login, profile inspection, and audit logs."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..api.auth_stub import User, get_current_user
from ..db import get_db
from ..models.user import AuditLog, Organization, UserRecord
from ..services.auth import (
    create_access_token,
    hash_password,
    log_audit_event,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=6)
    organization_name: str = Field("Default Workspace", min_length=2)
    role: str = Field("member")


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    organization_id: int
    role: str


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Register a new user inside an organization workspace and issue a JWT."""
    existing = db.query(UserRecord).filter(UserRecord.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email is already registered.")

    org = db.query(Organization).filter(Organization.name == payload.organization_name).first()
    if not org:
        org = Organization(name=payload.organization_name)
        db.add(org)
        db.commit()
        db.refresh(org)

    allowed_role = payload.role if payload.role in {"admin", "member", "viewer"} else "member"
    user = UserRecord(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role=allowed_role,
        organization_id=org.id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    log_audit_event(
        db,
        action="user.register",
        target_type="user",
        target_id=str(user.id),
        user_id=user.id,
        organization_id=org.id,
        details=f"Registered {user.email} as {user.role}",
    )

    token = create_access_token(
        {"user_id": user.id, "email": user.email, "org_id": org.id, "role": user.role}
    )
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        organization_id=org.id,
        role=user.role,
    )


@router.post("/login", response_model=TokenResponse)
async def login_user(payload: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate user credentials and return a signed JWT access token."""
    user = db.query(UserRecord).filter(UserRecord.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    log_audit_event(
        db,
        action="user.login",
        target_type="user",
        target_id=str(user.id),
        user_id=user.id,
        organization_id=user.organization_id,
    )

    token = create_access_token(
        {"user_id": user.id, "email": user.email, "org_id": user.organization_id, "role": user.role}
    )
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        organization_id=user.organization_id,
        role=user.role,
    )


@router.get("/me", response_model=User)
async def read_current_user(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated user's identity."""
    return current_user


@router.get("/audit-logs")
async def list_audit_logs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    """List recent audit events scoped to the current user's organization."""
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.organization_id == current_user.organization_id)
        .order_by(AuditLog.id.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "organization_id": r.organization_id,
            "action": r.action,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "details": r.details,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
