"""Password hashing, JWT token utilities, and audit logging helpers."""

from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

import bcrypt
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from ..core.config import settings
from ..models.document import Document
from ..models.user import AuditLog


def get_org_document_or_404(doc_id: int, db: Session, organization_id: int) -> Document:
    """Fetch a document scoped to `organization_id` or raise ValueError."""
    doc = (
        db.query(Document)
        .filter(Document.id == doc_id, Document.organization_id == organization_id)
        .first()
    )
    if not doc:
        raise ValueError(f"Document with id {doc_id} not found")
    return doc


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(subject: Dict, expires_minutes: Optional[int] = None) -> str:
    """Create a signed JWT access token."""
    expire_delta = timedelta(
        minutes=expires_minutes if expires_minutes is not None else settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        **subject,
        "exp": datetime.now(timezone.utc) + expire_delta,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[Dict]:
    """Decode and verify a JWT token; return None if invalid or expired."""
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return None


def log_audit_event(
    db: Session,
    action: str,
    target_type: str,
    target_id: Optional[str] = None,
    user_id: Optional[int] = None,
    organization_id: Optional[int] = None,
    details: Optional[str] = None,
) -> AuditLog:
    """Persist an audit log entry."""
    entry = AuditLog(
        user_id=user_id,
        organization_id=organization_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=details,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
