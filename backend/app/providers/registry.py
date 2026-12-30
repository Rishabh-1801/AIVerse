from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decrypt_secret
from app.models.entities import ModelProvider, OrgProviderKey
from app.providers.base import BaseProviderAdapter, ProviderError
from app.providers.demo import DemoProviderAdapter
from app.providers.gemini import GeminiProviderAdapter
from app.providers.huggingface import HuggingFaceProviderAdapter
from app.providers.openai_adapter import OpenAIProviderAdapter

logger = logging.getLogger("aiverse.registry")


def _env_key_for(provider_type: str) -> str:
    settings = get_settings()
    if provider_type == "gemini":
        return settings.GEMINI_API_KEY
    if provider_type == "openrouter":
        return settings.OPENROUTER_API_KEY
    if provider_type == "openai":
        return settings.OPENAI_API_KEY
    if provider_type == "groq":
        return settings.GROQ_API_KEY
    if provider_type == "huggingface":
        return settings.HUGGINGFACE_API_TOKEN
    return ""


def env_key_is_set(provider_type: str) -> bool:
    return bool(_env_key_for(provider_type))


def resolve_org_encrypted_key(db: Session, provider: ModelProvider, organization_id: Optional[str]) -> str:
    """Returns decrypted API key strictly scoped to the requesting organization."""
    if organization_id:
        row = (
            db.query(OrgProviderKey)
            .filter(
                OrgProviderKey.organization_id == organization_id,
                OrgProviderKey.provider_id == provider.id,
            )
            .first()
        )
        if row and row.encrypted_api_key:
            dec = decrypt_secret(row.encrypted_api_key)
            if dec:
                return dec
    # Fallback to global env key ONLY if explicitly permitted (or in single-tenant dev)
    settings = get_settings()
    if settings.ALLOW_GLOBAL_ENV_KEYS_FOR_ALL_ORGS or not settings.is_production:
        env_key = _env_key_for(provider.provider_type)
        if env_key:
            return env_key
    return ""


def resolve_api_key(provider: ModelProvider, *, db: Optional[Session] = None, organization_id: Optional[str] = None) -> str:
    """
    Decrypts org-scoped API key first (when db + organization_id supplied),
    then environment variable if permitted. Never returns another org's key.
    """
    if db is not None and organization_id is not None:
        return resolve_org_encrypted_key(db, provider, organization_id)
    # Legacy fallback when called without org context (e.g. unit tests / single-tenant checks)
    settings = get_settings()
    if not settings.is_production and provider.encrypted_api_key:
        decrypted = decrypt_secret(provider.encrypted_api_key)
        if decrypted:
            return decrypted
    return _env_key_for(provider.provider_type)


def get_adapter(
    provider: ModelProvider,
    *,
    allow_demo_fallback: bool = False,
    db: Optional[Session] = None,
    organization_id: Optional[str] = None,
) -> tuple[BaseProviderAdapter, bool]:
    """
    Returns (adapter, using_demo_fallback).
    Strictly resolves API keys scoped to organization_id to guarantee multi-tenant isolation.
    """
    settings = get_settings()
    if provider.provider_type == "demo":
        if settings.ENABLE_DEMO_MODE:
            return DemoProviderAdapter(), True
        raise ProviderError(
            "Local Demo Mode is disabled. Use a real provider (Gemini, Groq, or OpenRouter) with a configured API key.",
            code="demo_disabled",
            status_code=400,
        )

    key = resolve_api_key(provider, db=db, organization_id=organization_id)

    if provider.provider_type == "gemini":
        if key:
            return GeminiProviderAdapter(api_key=key, base_url=provider.base_url), False
        if allow_demo_fallback and settings.ENABLE_DEMO_MODE:
            return DemoProviderAdapter(), True
        raise ProviderError("Google Gemini API key is missing for your organization. Add it in Settings → Providers.", code="missing_api_key", status_code=400)

    if provider.provider_type == "openrouter":
        if key:
            return OpenAIProviderAdapter(api_key=key, base_url=provider.base_url or "https://openrouter.ai/api/v1"), False
        if allow_demo_fallback and settings.ENABLE_DEMO_MODE:
            return DemoProviderAdapter(), True
        raise ProviderError(
            "OpenRouter API key is missing for your organization. Get a free key at https://openrouter.ai/keys and save it in Settings.",
            code="missing_api_key",
            status_code=400,
        )

    if provider.provider_type == "openai":
        if key:
            return OpenAIProviderAdapter(api_key=key, base_url=provider.base_url), False
        if allow_demo_fallback and settings.ENABLE_DEMO_MODE:
            return DemoProviderAdapter(), True
        raise ProviderError("OpenAI API key is missing for your organization. Add it in Settings → Providers.", code="missing_api_key", status_code=400)

    if provider.provider_type == "groq":
        if key:
            return OpenAIProviderAdapter(api_key=key, base_url=provider.base_url or "https://api.groq.com/openai/v1"), False
        if allow_demo_fallback and settings.ENABLE_DEMO_MODE:
            return DemoProviderAdapter(), True
        raise ProviderError("Groq API key is missing for your organization. Add it in Settings → Providers.", code="missing_api_key", status_code=400)

    if provider.provider_type == "huggingface":
        if key:
            return HuggingFaceProviderAdapter(api_key=key, base_url=provider.base_url), False
        if allow_demo_fallback and settings.ENABLE_DEMO_MODE:
            return DemoProviderAdapter(), True
        return HuggingFaceProviderAdapter(api_key="", base_url=provider.base_url), False

    if allow_demo_fallback and settings.ENABLE_DEMO_MODE:
        return DemoProviderAdapter(), True
    raise ProviderError(f"Unsupported provider type: {provider.provider_type}", code="unsupported_provider", status_code=400)
