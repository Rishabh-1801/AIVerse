from __future__ import annotations

import asyncio
import csv
import io
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.core.rate_limit import rate_limit_llm
from app.evaluation.metrics import evaluate_response_item
from app.models.entities import AIModel, APIUsage, ComparisonSession, User
from app.providers.base import ProviderError
from app.providers.registry import get_adapter
from app.schemas.api import CompareRequest
from app.services.audit import log_audit

router = APIRouter(prefix="/compare", tags=["Model Comparison Lab"])


async def _run_one(model: AIModel, payload: CompareRequest, db: Session, org_id: str | None) -> dict[str, Any]:
    try:
        adapter, used_demo = get_adapter(
            model.provider,
            allow_demo_fallback=payload.allow_demo_fallback,
            db=db,
            organization_id=org_id,
        )
        resp = await adapter.generate(
            model_id=model.model_id,
            prompt=payload.prompt,
            system_prompt=payload.system_prompt,
            temperature=payload.temperature,
            max_tokens=payload.max_tokens,
            input_cost_per_1m=model.input_cost_per_1m,
            output_cost_per_1m=model.output_cost_per_1m,
        )
        metrics = evaluate_response_item(
            prompt=payload.prompt,
            model_response=resp.text,
            reference_answer=payload.reference_answer,
        )
        return {
            "model_db_id": model.id,
            "model_id": model.model_id,
            "display_name": model.display_name,
            "provider_name": model.provider.name,
            "provider_type": model.provider.provider_type,
            "status": "success",
            "response_text": resp.text,
            "latency_ms": resp.latency_ms,
            "input_tokens": resp.input_tokens,
            "output_tokens": resp.output_tokens,
            "total_tokens": resp.input_tokens + resp.output_tokens,
            "estimated_cost_usd": resp.cost_usd,
            "execution_mode": "demo" if used_demo else resp.execution_mode,
            "is_demo": used_demo or resp.is_demo,
            "metrics": metrics,
            "error": None,
        }
    except ProviderError as exc:
        return {
            "model_db_id": model.id,
            "model_id": model.model_id,
            "display_name": model.display_name,
            "provider_name": model.provider.name,
            "provider_type": model.provider.provider_type,
            "status": "error",
            "response_text": "",
            "latency_ms": 0.0,
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "estimated_cost_usd": 0.0,
            "execution_mode": "error",
            "is_demo": False,
            "metrics": None,
            "error": str(exc),
            "error_code": exc.code,
        }


@router.post("", dependencies=[Depends(rate_limit_llm)])
async def compare_models(
    payload: CompareRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    models = (
        db.query(AIModel)
        .options(joinedload(AIModel.provider))
        .filter(AIModel.id.in_(payload.model_ids))
        .all()
    )
    if not models:
        raise HTTPException(status_code=404, detail="No valid models selected.")

    by_id = {m.id: m for m in models}
    ordered = [by_id[mid] for mid in payload.model_ids if mid in by_id]

    results = await asyncio.gather(*[_run_one(m, payload, db, user.organization_id) for m in ordered])

    for r in results:
        db.add(
            APIUsage(
                organization_id=user.organization_id,
                user_id=user.id,
                provider_name=r["provider_name"],
                model_id=r["model_id"],
                endpoint="compare",
                input_tokens=r["input_tokens"],
                output_tokens=r["output_tokens"],
                latency_ms=r["latency_ms"],
                estimated_cost_usd=r["estimated_cost_usd"],
                status=r["status"],
                execution_mode=r["execution_mode"],
                is_demo=r["is_demo"],
            )
        )

    session = ComparisonSession(
        organization_id=user.organization_id,
        prompt=payload.prompt,
        system_prompt=payload.system_prompt,
        reference_answer=payload.reference_answer,
        parameters_json={"temperature": payload.temperature, "max_tokens": payload.max_tokens},
        results_json=results,
        created_by=user.id,
        is_demo=any(r["is_demo"] for r in results),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    log_audit(
        db,
        action="comparison.executed",
        resource_type="comparison_session",
        resource_id=session.id,
        user=user,
        details={"model_count": len(results), "is_demo": session.is_demo},
    )

    return {
        "id": session.id,
        "prompt": session.prompt,
        "system_prompt": session.system_prompt,
        "reference_answer": session.reference_answer,
        "parameters": session.parameters_json,
        "is_demo": session.is_demo,
        "results": results,
        "created_at": session.created_at.isoformat(),
    }


@router.get("/history")
def get_comparison_history(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    sessions = (
        db.query(ComparisonSession)
        .filter(ComparisonSession.organization_id == user.organization_id)
        .order_by(ComparisonSession.created_at.desc())
        .limit(25)
        .all()
    )
    return [
        {
            "id": s.id,
            "prompt": s.prompt,
            "reference_answer": s.reference_answer,
            "model_count": len(s.results_json or []),
            "models": [r.get("display_name") for r in (s.results_json or [])],
            "is_demo": s.is_demo,
            "results": s.results_json,
            "created_at": s.created_at.isoformat(),
        }
        for s in sessions
    ]


@router.get("/{session_id}/export")
def export_comparison(
    session_id: str,
    fmt: str = "json",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = (
        db.query(ComparisonSession)
        .filter(ComparisonSession.id == session_id, ComparisonSession.organization_id == user.organization_id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Comparison session not found.")

    if fmt.lower() == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Model", "Provider", "Mode", "Status", "Latency (ms)", "Input Tokens", "Output Tokens", "Cost (USD)", "Correctness", "F1", "Semantic Similarity", "Response"])
        for r in session.results_json or []:
            m = r.get("metrics") or {}
            writer.writerow([
                r.get("display_name"),
                r.get("provider_name"),
                r.get("execution_mode"),
                r.get("status"),
                r.get("latency_ms"),
                r.get("input_tokens"),
                r.get("output_tokens"),
                r.get("estimated_cost_usd"),
                m.get("correctness"),
                m.get("f1_score"),
                m.get("semantic_similarity"),
                r.get("response_text", "").replace("\n", " "),
            ])
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="aiverse-compare-{session_id[:8]}.csv"'},
        )

    payload = json.dumps(
        {
            "id": session.id,
            "prompt": session.prompt,
            "reference_answer": session.reference_answer,
            "parameters": session.parameters_json,
            "is_demo": session.is_demo,
            "created_at": session.created_at.isoformat(),
            "results": session.results_json,
        },
        indent=2,
    )
    return StreamingResponse(
        iter([payload]),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="aiverse-compare-{session_id[:8]}.json"'},
    )
