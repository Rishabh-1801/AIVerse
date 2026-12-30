from __future__ import annotations

import statistics
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import (
    AIModel,
    APIUsage,
    AuditLog,
    Dataset,
    Experiment,
    ExperimentRun,
    HallucinationAnalysis,
    ModelProvider,
    RAGDocument,
    ResearchReport,
    User,
)
from app.providers.registry import resolve_api_key

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/overview")
def get_dashboard_overview(
    filter_type: str = Query(default="all", alias="type"),
    search: str = Query(default=""),
    sort: str = Query(default="latest"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    org_id = user.organization_id

    experiments = db.query(Experiment).filter(Experiment.organization_id == org_id).all()
    runs = (
        db.query(ExperimentRun)
        .join(Experiment, ExperimentRun.experiment_id == Experiment.id)
        .options(joinedload(ExperimentRun.experiment), joinedload(ExperimentRun.model).joinedload(AIModel.provider))
        .filter(Experiment.organization_id == org_id, ExperimentRun.status == "completed")
        .order_by(ExperimentRun.created_at.asc())
        .all()
    )
    usage_rows = db.query(APIUsage).filter(APIUsage.organization_id == org_id).all()

    total_experiments = len(experiments)
    evaluated_model_ids = {r.model_id for r in runs}
    acc_values = [r.accuracy for r in runs if r.accuracy is not None]
    hal_values = [r.hallucination_rate for r in runs if r.hallucination_rate is not None]
    lat_values = [r.avg_latency_ms for r in runs if r.avg_latency_ms is not None]

    total_tokens = sum((u.input_tokens or 0) + (u.output_tokens or 0) for u in usage_rows)
    total_cost = round(sum(u.estimated_cost_usd or 0.0 for u in usage_rows), 5)
    contains_demo = any(r.is_demo for r in runs)
    live_runs = sum(1 for r in runs if not r.is_demo)

    groups: dict[tuple[str, str], list[ExperimentRun]] = {}
    for r in runs:
        if filter_type != "all" and r.experiment and r.experiment.experiment_type != filter_type:
            continue
        if search:
            q = search.lower()
            haystack = f"{r.model.display_name} {r.model.model_id} {r.experiment.benchmark_name} {r.experiment.name}".lower()
            if q not in haystack:
                continue
        groups.setdefault((r.experiment_id, r.model_id), []).append(r)

    series_rows: list[dict[str, Any]] = []
    recent_alert: Optional[dict[str, Any]] = None
    largest_drop = 0.0

    for (exp_id, model_id), gruns in groups.items():
        gruns.sort(key=lambda x: x.created_at)
        latest = gruns[-1]
        prev = gruns[-2] if len(gruns) >= 2 else None
        is_perf = latest.experiment.experiment_type == "perf"
        metric_name = "Throughput (RPS)" if is_perf else "Accuracy"

        def _val(r: ExperimentRun) -> float:
            if is_perf:
                return float(r.throughput_rps or 0.0)
            return float((r.accuracy if r.accuracy is not None else r.semantic_similarity) or 0.0)

        vals = [_val(r) for r in gruns]
        latest_val = vals[-1]
        delta = (latest_val - _val(prev)) if prev else 0.0
        mean_val = statistics.fmean(vals)
        min_val = min(vals)
        max_val = max(vals)
        spread = max_val - min_val
        std_val = statistics.pstdev(vals) if len(vals) > 1 else 0.0

        if not is_perf and prev and delta < largest_drop:
            largest_drop = delta
            recent_alert = {
                "experiment_id": exp_id,
                "experiment_name": latest.experiment.name,
                "benchmark": latest.experiment.benchmark_name,
                "model_name": latest.model.display_name,
                "latest_pct": round(latest_val * 100, 1),
                "delta_pp": round(delta * 100, 1),
                "run_id": latest.id,
                "is_demo": latest.is_demo,
            }

        history = [
            {
                "run_id": r.id,
                "run_number": r.run_number,
                "version_tag": r.version_tag,
                "value": round(_val(r) * (1 if is_perf else 100), 2),
                "hallucination_rate": round((r.hallucination_rate or 0) * 100, 1),
                "latency_ms": r.avg_latency_ms,
                "cost_usd": r.estimated_cost_usd,
                "created_at": r.created_at.isoformat(),
                "is_demo": r.is_demo,
            }
            for r in gruns[-36:]
        ]

        series_rows.append(
            {
                "id": f"{exp_id}:{model_id}",
                "experiment_id": exp_id,
                "experiment_name": latest.experiment.name,
                "experiment_type": latest.experiment.experiment_type,
                "benchmark": latest.experiment.benchmark_name,
                "model_id": model_id,
                "model_name": latest.model.display_name,
                "provider_name": latest.model.provider.name if latest.model.provider else "Unknown",
                "metric_name": metric_name,
                "metric_unit": "rps" if is_perf else "%",
                "latest_run_id": latest.id,
                "latest_value": round(latest_val * (1 if is_perf else 100), 2),
                "delta_value": round(delta * (1 if is_perf else 100), 2) if prev else None,
                "mean_value": round(mean_val * (1 if is_perf else 100), 2),
                "min_value": round(min_val * (1 if is_perf else 100), 2),
                "max_value": round(max_val * (1 if is_perf else 100), 2),
                "spread": round(spread * (1 if is_perf else 100), 2),
                "std_dev": round(std_val * (1 if is_perf else 100), 2),
                "runs_count": len(gruns),
                "avg_latency_ms": latest.avg_latency_ms,
                "hallucination_rate": round((latest.hallucination_rate or 0) * 100, 1),
                "estimated_cost_usd": latest.estimated_cost_usd,
                "last_run_at": latest.created_at.isoformat(),
                "scoring_method": latest.scoring_method,
                "execution_mode": latest.execution_mode,
                "is_demo": latest.is_demo,
                "history": history,
            }
        )

    if sort == "accuracy":
        series_rows.sort(key=lambda x: x["latest_value"], reverse=True)
    elif sort == "runs":
        series_rows.sort(key=lambda x: x["runs_count"], reverse=True)
    else:
        series_rows.sort(key=lambda x: x["last_run_at"], reverse=True)

    audits = (
        db.query(AuditLog)
        .filter(AuditLog.organization_id == org_id)
        .order_by(AuditLog.created_at.desc())
        .limit(10)
        .all()
    )
    activities = [
        {
            "id": a.id,
            "action": a.action,
            "resource_type": a.resource_type,
            "user_email": a.user_email,
            "details": a.details_json,
            "created_at": a.created_at.isoformat(),
        }
        for a in audits
    ]

    latest_run_at = max((r.created_at for r in runs), default=None)
    live_providers = sum(
        1
        for p in db.query(ModelProvider).all()
        if p.provider_type != "demo" and bool(resolve_api_key(p, db=db, organization_id=org_id))
    )

    return {
        "kpis": {
            "total_experiments": total_experiments,
            "total_runs": len(runs),
            "live_runs": live_runs,
            "models_evaluated": len(evaluated_model_ids),
            "avg_accuracy": round(statistics.fmean(acc_values) * 100, 1) if acc_values else None,
            "hallucination_rate": round(statistics.fmean(hal_values) * 100, 1) if hal_values else None,
            "avg_latency_ms": round(statistics.fmean(lat_values), 1) if lat_values else None,
            "total_tokens": total_tokens,
            "estimated_cost_usd": total_cost,
            "datasets_count": db.query(Dataset).filter(Dataset.organization_id == org_id).count(),
            "rag_documents_count": db.query(RAGDocument).filter(RAGDocument.organization_id == org_id).count(),
            "hallucination_checks_count": db.query(HallucinationAnalysis).filter(HallucinationAnalysis.organization_id == org_id).count(),
            "reports_count": db.query(ResearchReport).filter(ResearchReport.organization_id == org_id).count(),
            "latest_run_at": latest_run_at.isoformat() if latest_run_at else None,
        },
        "contains_demo_data": contains_demo,
        "live_providers_configured": live_providers,
        "recent_change": recent_alert,
        "series": series_rows,
        "activities": activities,
    }
