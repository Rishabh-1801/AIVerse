from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.core.config import get_settings
from app.core.database import get_db
from app.core.redis_client import cache
from app.evaluation.engine import detect_optional_frameworks
from app.models.entities import APIUsage, AuditLog, Organization, Project, User

router = APIRouter(prefix="/admin", tags=["System, Usage & Audit"])


@router.get("/usage")
def get_api_usage(
    limit: int = 100,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    rows = (
        db.query(APIUsage)
        .filter(APIUsage.organization_id == user.organization_id)
        .order_by(APIUsage.created_at.desc())
        .limit(min(500, limit))
        .all()
    )
    by_provider: dict[str, dict[str, Any]] = {}
    for u in rows:
        entry = by_provider.setdefault(
            u.provider_name,
            {"provider": u.provider_name, "calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0},
        )
        entry["calls"] += 1
        entry["input_tokens"] += u.input_tokens or 0
        entry["output_tokens"] += u.output_tokens or 0
        entry["cost_usd"] = round(entry["cost_usd"] + (u.estimated_cost_usd or 0.0), 6)

    return {
        "summary_by_provider": list(by_provider.values()),
        "entries": [
            {
                "id": u.id,
                "provider_name": u.provider_name,
                "model_id": u.model_id,
                "endpoint": u.endpoint,
                "input_tokens": u.input_tokens,
                "output_tokens": u.output_tokens,
                "latency_ms": u.latency_ms,
                "estimated_cost_usd": u.estimated_cost_usd,
                "status": u.status,
                "execution_mode": u.execution_mode,
                "is_demo": u.is_demo,
                "created_at": u.created_at.isoformat(),
            }
            for u in rows
        ],
    }


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = 60,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> list[dict[str, Any]]:
    query = db.query(AuditLog)
    # Admins see all org audit logs only within their org (strict isolation)
    query = query.filter(AuditLog.organization_id == user.organization_id)
    logs = query.order_by(AuditLog.created_at.desc()).limit(min(200, limit)).all()
    return [
        {
            "id": a.id,
            "user_email": a.user_email,
            "action": a.action,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "details": a.details_json,
            "created_at": a.created_at.isoformat(),
        }
        for a in logs
    ]


@router.get("/system-status")
def system_status(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_settings()
    is_admin = user.role == "admin"
    return {
        "app_name": settings.APP_NAME,
        "env": settings.APP_ENV,
        "database_backend": "sqlite" if settings.is_sqlite else "postgresql",
        "cache_backend": cache.backend,
        "demo_mode_enabled": settings.ENABLE_DEMO_MODE,
        "mlflow_configured": bool(settings.MLFLOW_TRACKING_URI),
        "optional_ml_frameworks": detect_optional_frameworks(),
        # Global counts visible only to admins; org-scoped for non-admins
        "organizations": db.query(Organization).count() if is_admin else 1,
        "projects": db.query(Project).filter(Project.organization_id == user.organization_id).count(),
        "users": db.query(User).filter(User.organization_id == user.organization_id).count(),
    }
