from __future__ import annotations

import hashlib
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.models.entities import PromptTemplate, PromptVersion, User
from app.schemas.api import PromptTemplateCreateRequest, PromptVersionCreateRequest
from app.services.audit import log_audit

router = APIRouter(prefix="/prompts", tags=["Prompt Versioning"])


def _phash(system_prompt: str, user_template: str) -> str:
    return hashlib.sha256(f"{system_prompt}\n---\n{user_template}".encode("utf-8")).hexdigest()[:16]


def _serialize(pt: PromptTemplate) -> dict[str, Any]:
    versions = sorted(pt.versions, key=lambda v: v.created_at, reverse=True)
    return {
        "id": pt.id,
        "name": pt.name,
        "description": pt.description,
        "category": pt.category,
        "is_demo": pt.is_demo,
        "created_at": pt.created_at.isoformat(),
        "version_count": len(versions),
        "versions": [
            {
                "id": v.id,
                "version": v.version,
                "system_prompt": v.system_prompt,
                "user_template": v.user_template,
                "content_hash": v.content_hash,
                "notes": v.notes,
                "created_at": v.created_at.isoformat(),
            }
            for v in versions
        ],
    }


@router.get("")
def list_prompts(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    rows = (
        db.query(PromptTemplate)
        .options(joinedload(PromptTemplate.versions))
        .filter(PromptTemplate.organization_id == user.organization_id)
        .order_by(PromptTemplate.created_at.desc())
        .all()
    )
    return [_serialize(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_prompt_template(
    payload: PromptTemplateCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    pt = PromptTemplate(
        name=payload.name,
        description=payload.description,
        category=payload.category,
        organization_id=user.organization_id,
        is_demo=False,
    )
    db.add(pt)
    db.flush()
    pv = PromptVersion(
        template_id=pt.id,
        version=payload.version,
        system_prompt=payload.system_prompt,
        user_template=payload.user_template,
        content_hash=_phash(payload.system_prompt, payload.user_template),
        notes=payload.notes,
    )
    db.add(pv)
    db.commit()
    db.refresh(pt)
    log_audit(db, action="prompt.created", resource_type="prompt_template", resource_id=pt.id, user=user)
    return _serialize(pt)


@router.post("/{template_id}/versions", status_code=status.HTTP_201_CREATED)
def add_prompt_version(
    template_id: str,
    payload: PromptVersionCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    pt = (
        db.query(PromptTemplate)
        .options(joinedload(PromptTemplate.versions))
        .filter(PromptTemplate.id == template_id, PromptTemplate.organization_id == user.organization_id)
        .first()
    )
    if not pt:
        raise HTTPException(status_code=404, detail="Prompt template not found.")
    pv = PromptVersion(
        template_id=pt.id,
        version=payload.version,
        system_prompt=payload.system_prompt,
        user_template=payload.user_template,
        content_hash=_phash(payload.system_prompt, payload.user_template),
        notes=payload.notes,
    )
    db.add(pv)
    db.commit()
    db.refresh(pt)
    log_audit(db, action="prompt.version_added", resource_type="prompt_template", resource_id=pt.id, user=user, details={"version": payload.version})
    return _serialize(pt)
