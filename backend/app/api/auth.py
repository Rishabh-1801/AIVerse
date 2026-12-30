from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import rate_limit_auth
from app.core.security import create_access_token, hash_password, verify_password
from app.models.entities import Organization, User
from app.schemas.api import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.services.audit import log_audit

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        organization_id=user.organization_id,
        organization_name=user.organization.name if user.organization else None,
        is_active=user.is_active,
        created_at=user.created_at,
    )


def _unique_org_slug(db: Session, base_name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", base_name.lower()).strip("-")[:80] or "workspace"
    slug = base
    if db.query(Organization).filter(Organization.slug == slug).first():
        slug = f"{base}-{uuid.uuid4().hex[:6]}"
    return slug


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_auth)],
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    # Multi-tenant security guarantee:
    # Public registration ALWAYS creates a brand-new isolated Organization.
    # It NEVER joins another customer's existing Organization and NEVER grants global admin.
    org_name = (payload.organization_name or f"{payload.full_name.strip()}'s Workspace").strip()[:120]
    if db.query(Organization).filter(Organization.name == org_name).first():
        org_name = f"{org_name} ({uuid.uuid4().hex[:4]})"[:120]

    try:
        org = Organization(name=org_name, slug=_unique_org_slug(db, org_name), plan="research")
        db.add(org)
        db.flush()

        # Always assign safe default role 'researcher' (never allow role escalation via registration).
        user = User(
            email=email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            role="researcher",
            organization_id=org.id,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    except Exception:
        db.rollback()
        raise

    log_audit(db, action="auth.register", resource_type="user", resource_id=user.id, user=user)
    token = create_access_token(user.id, user.role, user.organization_id)
    return TokenResponse(access_token=token, user=_user_out(user))


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    log_audit(db, action="auth.login", resource_type="user", resource_id=user.id, user=user)
    token = create_access_token(user.id, user.role, user.organization_id)
    return TokenResponse(access_token=token, user=_user_out(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return _user_out(user)
