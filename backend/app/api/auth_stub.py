"""Authentication dependency supporting JWT Bearer tokens and dev/test bypass."""

from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..core.config import settings
from ..db import get_db
from ..models.user import UserRecord
from ..services.auth import decode_access_token

_bearer_scheme = HTTPBearer(auto_error=False)


class User(BaseModel):
    id: int
    email: str
    organization_id: int
    role: str = "member"


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve current user from Bearer JWT or dev fallback when configured."""
    if credentials is not None:
        payload = decode_access_token(credentials.credentials)
        if not payload or "user_id" not in payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token.",
            )
        user_rec = db.query(UserRecord).filter(UserRecord.id == int(payload["user_id"])).first()
        if not user_rec:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authenticated user no longer exists.",
            )
        return User(
            id=user_rec.id,
            email=user_rec.email,
            organization_id=user_rec.organization_id,
            role=user_rec.role,
        )

    if settings.ALLOW_DEV_AUTH_BYPASS or settings.TESTING:
        return User(id=1, email="admin@example.com", organization_id=1, role="admin")

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication credentials were not provided.",
    )
