from __future__ import annotations

import statistics
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import AIModel, Experiment, ExperimentRun, User
from app.schemas.api import RecommendationWeights

router = APIRouter(prefix="/benchmarks", tags=["Benchmarks & Drift"])


def _aggregate_models(db: Session, org_id: str | None) -> list[dict[str, Any]]:
    runs = (
        db.query(ExperimentRun)
        .join(Experiment, ExperimentRun.experiment_id == Experiment.id)
        .options(joinedload(ExperimentRun.model).joinedload(AIModel.provider), joinedload(ExperimentRun.experiment))
        .filter(Experiment.organization_id == org_id, ExperimentRun.status == "completed")
        .order_by(ExperimentRun.created_at.asc())
        .all()
    )
    grouped: dict[str, list[ExperimentRun]] = {}
    for r in runs:
        grouped.setdefault(r.model_id, []).append(r)

    rows = []
    for model_id, mruns in grouped.items():
        model = mruns[-1].model
        acc = [r.accuracy for r in mruns if r.accuracy is not None]
        prec = [r.precision for r in mruns if r.precision is not None]
        rec = [r.recall for r in mruns if r.recall is not None]
        f1 = [r.f1_score for r in mruns if r.f1_score is not None]
        faith = [r.faithfulness for r in mruns if r.faithfulness is not None]
        hal = [r.hallucination_rate for r in mruns if r.hallucination_rate is not None]
        lat = [r.avg_latency_ms for r in mruns if r.avg_latency_ms is not None]
        rps = [r.throughput_rps for r in mruns if r.throughput_rps is not None]
        tokens = sum((r.total_input_tokens or 0) + (r.total_output_tokens or 0) for r in mruns)
        total_cost = sum(r.estimated_cost_usd or 0.0 for r in mruns)
        avg_cost = total_cost / len(mruns)

        drift_delta = None
        drift_status = "stable"
        if len(acc) >= 4:
            recent = statistics.fmean(acc[-2:])
            baseline = statistics.fmean(acc[:-2])
            drift_delta = round((recent - baseline) * 100, 2)
            if drift_delta <= -5.0:
                drift_status = "degrading"
            elif drift_delta >= 4.0:
                drift_status = "improving"

        rows.append(
            {
                "model_db_id": model_id,
                "model_id": model.model_id,
                "model_name": model.display_name,
                "version": model.version,
                "provider_name": model.provider.name if model.provider else "Unknown",
                "provider_type": model.provider.provider_type if model.provider else "unknown",
                "best_for": model.best_for,
                "runs_count": len(mruns),
                "accuracy": round(statistics.fmean(acc) * 100, 1) if acc else None,
                "precision": round(statistics.fmean(prec) * 100, 1) if prec else None,
                "recall": round(statistics.fmean(rec) * 100, 1) if rec else None,
                "f1_score": round(statistics.fmean(f1) * 100, 1) if f1 else None,
                "faithfulness": round(statistics.fmean(faith) * 100, 1) if faith else None,
                "hallucination_rate": round(statistics.fmean(hal) * 100, 1) if hal else None,
                "avg_latency_ms": round(statistics.fmean(lat), 1) if lat else None,
                "throughput_rps": round(statistics.fmean(rps), 2) if rps else None,
                "total_tokens": tokens,
                "avg_cost_usd": round(avg_cost, 6),
                "total_cost_usd": round(total_cost, 5),
                "input_cost_per_1m": model.input_cost_per_1m,
                "output_cost_per_1m": model.output_cost_per_1m,
                "drift_delta_pp": drift_delta,
                "drift_status": drift_status,
                "is_demo": all(r.is_demo for r in mruns),
                "regression_pass_rate": round(
                    sum(1 for r in mruns if r.is_regression_pass) / max(1, sum(1 for r in mruns if r.is_regression_pass is not None)) * 100, 1
                )
                if any(r.is_regression_pass is not None for r in mruns)
                else None,
            }
        )

    rows.sort(key=lambda x: x["accuracy"] or 0.0, reverse=True)
    return rows


@router.get("/leaderboard")
def get_leaderboard(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    org_id = user.organization_id
    models = _aggregate_models(db, org_id)
    runs = (
        db.query(ExperimentRun)
        .join(Experiment, ExperimentRun.experiment_id == Experiment.id)
        .options(joinedload(ExperimentRun.model))
        .filter(Experiment.organization_id == org_id, ExperimentRun.status == "completed", ExperimentRun.accuracy.is_not(None))
        .order_by(ExperimentRun.created_at.asc())
        .all()
    )
    drift_series: dict[str, list[dict[str, Any]]] = {}
    for r in runs:
        name = r.model.display_name
        drift_series.setdefault(name, []).append(
            {
                "date": r.created_at.strftime("%m-%d"),
                "accuracy": round((r.accuracy or 0) * 100, 1),
                "hallucination_rate": round((r.hallucination_rate or 0) * 100, 1),
                "latency_ms": r.avg_latency_ms,
                "cost_usd": r.estimated_cost_usd,
                "is_demo": r.is_demo,
            }
        )

    insights: list[str] = []
    if models:
        top_acc = max(models, key=lambda m: m["accuracy"] or 0)
        fastest = min((m for m in models if m["avg_latency_ms"]), key=lambda m: m["avg_latency_ms"], default=None)
        cheapest = min((m for m in models if m["avg_cost_usd"] is not None), key=lambda m: m["avg_cost_usd"], default=None)
        degrading = [m for m in models if m["drift_status"] == "degrading"]
        insights.append(f"{top_acc['model_name']} leads average accuracy at {top_acc['accuracy']}% across {top_acc['runs_count']} runs.")
        if fastest:
            insights.append(f"{fastest['model_name']} records the lowest average latency ({fastest['avg_latency_ms']:.0f} ms).")
        if cheapest and top_acc["avg_cost_usd"] and cheapest["avg_cost_usd"] > 0:
            ratio = top_acc["avg_cost_usd"] / max(1e-6, cheapest["avg_cost_usd"])
            insights.append(f"{cheapest['model_name']} is ~{ratio:.1f}× lower cost per run than {top_acc['model_name']}.")
        if degrading:
            insights.append(f"Drift alert: {', '.join(d['model_name'] for d in degrading)} shows degrading recent accuracy.")

    return {
        "models": models,
        "contains_demo_data": any(m["is_demo"] for m in models),
        "drift_series": drift_series,
        "insights": insights,
    }


@router.post("/recommend")
def recommend_models(
    weights: RecommendationWeights,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    models = _aggregate_models(db, user.organization_id)
    if not models:
        return []

    max_lat = max((m["avg_latency_ms"] or 1.0) for m in models)
    max_cost = max((m["avg_cost_usd"] or 0.0001) for m in models)
    w_sum = max(1e-6, weights.accuracy + weights.hallucination_safety + weights.latency + weights.cost)

    scored = []
    for m in models:
        acc_n = (m["accuracy"] or 0.0) / 100.0
        hal_n = 1.0 - ((m["hallucination_rate"] or 0.0) / 100.0)
        lat_n = 1.0 - min(1.0, (m["avg_latency_ms"] or max_lat) / max(1.0, max_lat))
        cost_n = 1.0 - min(1.0, (m["avg_cost_usd"] or max_cost) / max(0.0001, max_cost))

        composite = (
            weights.accuracy * acc_n
            + weights.hallucination_safety * hal_n
            + weights.latency * lat_n
            + weights.cost * cost_n
        ) / w_sum

        scored.append(
            {
                **m,
                "composite_score": round(composite * 100, 1),
                "breakdown": {
                    "accuracy_norm": round(acc_n * 100, 1),
                    "safety_norm": round(hal_n * 100, 1),
                    "latency_norm": round(lat_n * 100, 1),
                    "cost_norm": round(cost_n * 100, 1),
                },
            }
        )

    scored.sort(key=lambda x: x["composite_score"], reverse=True)
    for i, item in enumerate(scored):
        item["recommended"] = i == 0
        item["rank"] = i + 1
    return scored
