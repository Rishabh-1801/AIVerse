from __future__ import annotations

import pytest
from app.core.config import Settings
from app.core.rate_limit import reset_rate_limits
from app.evaluation.hallucination import analyze_hallucinations


def test_production_config_rejects_weak_secrets():
    s = Settings(APP_ENV="production", SECRET_KEY="aiverse-dev-secret-key-change-in-production-9f8e7d6c", ENCRYPTION_KEY="")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        s.validate_production_security()

    s2 = Settings(APP_ENV="production", SECRET_KEY="x" * 40, ENCRYPTION_KEY="")
    with pytest.raises(RuntimeError, match="ENCRYPTION_KEY"):
        s2.validate_production_security()

    s3 = Settings(APP_ENV="production", SECRET_KEY="x" * 40, ENCRYPTION_KEY="k" * 44, ENABLE_DEMO_MODE=True)
    with pytest.raises(RuntimeError, match="DEMO_MODE"):
        s3.validate_production_security()

    s4 = Settings(APP_ENV="production", SECRET_KEY="x" * 40, ENCRYPTION_KEY="k" * 44, CORS_ORIGINS="*")
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        _ = s4.cors_origins_list


def test_hallucination_negation_conflict_detection():
    doc = "The API requires authentication on all private endpoints."
    resp = "The API does not require authentication on all private endpoints."
    out = analyze_hallucinations(reference_document=doc, model_response=resp)
    assert out["flagged_claims"] >= 1
    assert out["claims"][0]["negation_conflict"] is True


def test_auth_rate_limiting_enforced(client):
    reset_rate_limits()
    hit_429 = False
    for _ in range(22):
        r = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrongpassword"})
        if r.status_code == 429:
            hit_429 = True
            break
    reset_rate_limits()
    assert hit_429 is True
