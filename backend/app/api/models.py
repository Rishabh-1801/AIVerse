from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_role
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import rate_limit_llm
from app.core.security import encrypt_secret, mask_secret
from app.models.entities import AIModel, ModelProvider, OrgProviderKey, User
from app.providers.base import ProviderError
from app.providers.registry import env_key_is_set, get_adapter, resolve_api_key
from app.schemas.api import AIModelOut, ModelCreateRequest, ModelPricingUpdate, ProviderOut, ProviderUpdateRequest
from app.services.audit import log_audit

router = APIRouter(prefix="/models", tags=["Models & Providers"])


def _provider_out(p: ModelProvider, db: Session, user: User) -> ProviderOut:
    org_id = user.organization_id
    has_org_key = False
    if org_id:
        row = (
            db.query(OrgProviderKey)
            .filter(OrgProviderKey.organization_id == org_id, OrgProviderKey.provider_id == p.id)
            .first()
        )
        has_org_key = bool(row and row.encrypted_api_key)
    effective_key = resolve_api_key(p, db=db, organization_id=org_id)
    settings = get_settings()
    env_set = env_key_is_set(p.provider_type) and (settings.ALLOW_GLOBAL_ENV_KEYS_FOR_ALL_ORGS or not settings.is_production)
    if p.provider_type == "demo":
        availability = "demo_ready"
    elif effective_key:
        availability = "live"
    else:
        availability = "missing_key"

    # Never reveal prefix/suffix characters of a shared server env key to tenant orgs
    if not effective_key:
        masked = ""
    elif has_org_key:
        masked = mask_secret(effective_key)
    else:
        masked = "Shared (server)"

    return ProviderOut(
        id=p.id,
        name=p.name,
        provider_type=p.provider_type,
        base_url=p.base_url,
        is_enabled=p.is_enabled,
        has_api_key=bool(effective_key),
        api_key_masked=masked,
        env_key_configured=env_set,
        availability=availability,
        model_count=len(p.models),
        updated_at=p.updated_at,
    )


def _model_out(m: AIModel, db: Session, user: User) -> AIModelOut:
    key = resolve_api_key(m.provider, db=db, organization_id=user.organization_id)
    settings = get_settings()
    if m.provider.provider_type == "demo":
        availability = "demo_fallback"
    elif key:
        availability = "live"
    elif settings.ENABLE_DEMO_MODE:
        availability = "demo_fallback"
    else:
        availability = "missing_key"

    return AIModelOut(
        id=m.id,
        provider_id=m.provider_id,
        provider_name=m.provider.name,
        provider_type=m.provider.provider_type,
        model_id=m.model_id,
        display_name=m.display_name,
        version=m.version,
        family=m.family,
        context_window=m.context_window,
        input_cost_per_1m=m.input_cost_per_1m,
        output_cost_per_1m=m.output_cost_per_1m,
        best_for=m.best_for,
        is_enabled=m.is_enabled,
        is_demo_only=m.is_demo_only,
        availability=availability,
    )


@router.get("/providers", response_model=list[ProviderOut])
def list_providers(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ProviderOut]:
    providers = db.query(ModelProvider).options(joinedload(ModelProvider.models)).order_by(ModelProvider.name).all()
    return [_provider_out(p, db, user) for p in providers]


@router.patch("/providers/{provider_id}", response_model=ProviderOut)
def update_provider(
    provider_id: str,
    payload: ProviderUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> ProviderOut:
    """
    Updates the caller's ORGANIZATION-SCOPED encrypted API key in org_provider_keys.
    Non-admin users can NEVER overwrite global provider base_url, is_enabled, or another org's key.
    """
    if not user.organization_id:
        raise HTTPException(status_code=400, detail="User is not attached to an organization.")

    provider = db.get(ModelProvider, provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found.")

    # Only global admins may change shared provider base_url or enable/disable flags
    if (payload.base_url is not None or payload.is_enabled is not None) and user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only administrators can modify global provider endpoint or status settings.",
        )

    existing_key = (
        db.query(OrgProviderKey)
        .filter(
            OrgProviderKey.organization_id == user.organization_id,
            OrgProviderKey.provider_id == provider.id,
        )
        .first()
    )

    if payload.clear_api_key:
        if existing_key:
            db.delete(existing_key)
    elif payload.api_key is not None and payload.api_key.strip():
        enc = encrypt_secret(payload.api_key.strip())
        if existing_key:
            existing_key.encrypted_api_key = enc
            existing_key.updated_by = user.id
        else:
            db.add(
                OrgProviderKey(
                    organization_id=user.organization_id,
                    provider_id=provider.id,
                    encrypted_api_key=enc,
                    updated_by=user.id,
                )
            )

    if user.role == "admin":
        if payload.base_url is not None:
            provider.base_url = payload.base_url.strip() or None
        if payload.is_enabled is not None:
            provider.is_enabled = payload.is_enabled

    db.commit()
    db.refresh(provider)
    log_audit(
        db,
        action="provider.key_updated",
        resource_type="org_provider_key",
        resource_id=provider.id,
        user=user,
        details={"provider": provider.name, "key_updated": bool(payload.api_key), "key_cleared": payload.clear_api_key},
    )
    return _provider_out(provider, db, user)


@router.post("/providers/{provider_id}/probe", dependencies=[Depends(rate_limit_llm)])
async def probe_provider(
    provider_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict:
    provider = db.query(ModelProvider).options(joinedload(ModelProvider.models)).filter(ModelProvider.id == provider_id).first()
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found.")
    model = provider.models[0] if provider.models else None
    try:
        adapter, used_demo = get_adapter(
            provider,
            allow_demo_fallback=False,
            db=db,
            organization_id=user.organization_id,
        )
        resp = await adapter.generate(
            model_id=model.model_id if model else "demo",
            prompt="Reply with OK.",
            max_tokens=16,
            temperature=0.0,
        )
        return {"ok": True, "mode": "demo" if used_demo else "live", "latency_ms": resp.latency_ms, "sample": resp.text[:100]}
    except ProviderError as exc:
        return {"ok": False, "code": exc.code, "error": str(exc)}


@router.get("", response_model=list[AIModelOut])
def list_models(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[AIModelOut]:
    models = db.query(AIModel).options(joinedload(AIModel.provider)).order_by(AIModel.display_name).all()
    return [_model_out(m, db, user) for m in models]


@router.post("", response_model=AIModelOut, status_code=status.HTTP_201_CREATED)
def create_model(
    payload: ModelCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin")),
) -> AIModelOut:
    provider = db.get(ModelProvider, payload.provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found.")
    dup = db.query(AIModel).filter(AIModel.provider_id == provider.id, AIModel.model_id == payload.model_id).first()
    if dup:
        raise HTTPException(status_code=400, detail="Model ID already exists for this provider.")

    m = AIModel(**payload.model_dump())
    db.add(m)
    db.commit()
    db.refresh(m)
    log_audit(db, action="model.created", resource_type="ai_model", resource_id=m.id, user=user, details={"model_id": m.model_id})
    return _model_out(m, db, user)


@router.patch("/{model_id}", response_model=AIModelOut)
def update_model(
    model_id: str,
    payload: ModelPricingUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin")),
) -> AIModelOut:
    m = db.query(AIModel).options(joinedload(AIModel.provider)).filter(AIModel.id == model_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Model not found.")
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(m, field, val)
    db.commit()
    db.refresh(m)
    log_audit(db, action="model.pricing_updated", resource_type="ai_model", resource_id=m.id, user=user, details=payload.model_dump(exclude_none=True))
    return _model_out(m, db, user)
