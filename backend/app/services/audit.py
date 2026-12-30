from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.entities import AuditLog, User


def log_audit(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    user: Optional[User] = None,
    organization_id: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
) -> None:
    org_id = organization_id or (user.organization_id if user else None)
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=user.id if user else None,
            user_email=user.email if user else "system",
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details_json=details or {},
        )
    )
    db.commit()
