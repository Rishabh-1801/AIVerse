from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.core.rate_limit import rate_limit_llm
from app.evaluation.engine import execute_experiment_run
from app.models.entities import AIModel, Dataset, DatasetVersion, EvaluationResult, Experiment, ExperimentRun, Feedback, User
from app.providers.base import ProviderError
from app.schemas.api import ExperimentCreateRequest, ExperimentRunRequest
from app.services.audit import log_audit

router = APIRouter(prefix="/experiments", tags=["Experiments"])


def _serialize_run(r: ExperimentRun) -> dict[str, Any]:
    return {
        "id": r.id,
        "experiment_id": r.experiment_id,
        "model_id": r.model_id,
        "model_name": r.model.display_name if r.model else r.model_id,
        "provider_name": r.model.provider.name if r.model and r.model.provider else "",
        "run_number": r.run_number,
        "version_tag": r.version_tag,
        "status": r.status,
        "repro_hash": r.repro_hash,
        "params_snapshot": r.params_snapshot,
        "execution_mode": r.execution_mode,
        "scoring_method": r.scoring_method,
        "mlflow_run_id": r.mlflow_run_id,
        "accuracy": r.accuracy,
        "precision": r.precision,
        "recall": r.recall,
        "f1_score": r.f1_score,
        "semantic_similarity": r.semantic_similarity,
        "context_relevance": r.context_relevance,
        "faithfulness": r.faithfulness,
        "completeness": r.completeness,
        "safety_score": r.safety_score,
        "hallucination_rate": r.hallucination_rate,
        "avg_latency_ms": r.avg_latency_ms,
        "p95_latency_ms": r.p95_latency_ms,
        "throughput_rps": r.throughput_rps,
        "total_input_tokens": r.total_input_tokens,
        "total_output_tokens": r.total_output_tokens,
        "estimated_cost_usd": r.estimated_cost_usd,
        "is_demo": r.is_demo,
        "is_regression_pass": r.is_regression_pass,
        "error_message": r.error_message,
        "created_at": r.created_at.isoformat(),
    }


def _serialize_experiment(exp: Experiment, db: Session) -> dict[str, Any]:
    runs = sorted(exp.runs, key=lambda r: r.created_at, reverse=True)
    ds_name = None
    dv_tag = None
    if exp.dataset_id:
        ds = db.get(Dataset, exp.dataset_id)
        ds_name = ds.name if ds else None
    if exp.dataset_version_id:
        dv = db.get(DatasetVersion, exp.dataset_version_id)
        dv_tag = dv.version if dv else None
    return {
        "id": exp.id,
        "name": exp.name,
        "objective": exp.objective,
        "experiment_type": exp.experiment_type,
        "benchmark_name": exp.benchmark_name,
        "dataset_id": exp.dataset_id,
        "dataset_name": ds_name,
        "dataset_version_id": exp.dataset_version_id,
        "dataset_version": dv_tag,
        "prompt_version_id": exp.prompt_version_id,
        "config": exp.config_json,
        "is_demo": exp.is_demo,
        "runs_count": len(runs),
        "latest_run": _serialize_run(runs[0]) if runs else None,
        "runs": [_serialize_run(r) for r in runs[:20]],
        "created_at": exp.created_at.isoformat(),
        "updated_at": exp.updated_at.isoformat(),
    }


@router.get("/compare-runs")
def compare_runs(
    run_a: str = Query(...),
    run_b: str = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Computes exact metric deltas and regression flags between two experiment runs in the same org."""
    a = (
        db.query(ExperimentRun)
        .join(Experiment, ExperimentRun.experiment_id == Experiment.id)
        .options(joinedload(ExperimentRun.model).joinedload(AIModel.provider))
        .filter(ExperimentRun.id == run_a, Experiment.organization_id == user.organization_id)
        .first()
    )
    b = (
        db.query(ExperimentRun)
        .join(Experiment, ExperimentRun.experiment_id == Experiment.id)
        .options(joinedload(ExperimentRun.model).joinedload(AIModel.provider))
        .filter(ExperimentRun.id == run_b, Experiment.organization_id == user.organization_id)
        .first()
    )
    if not a or not b:
        raise HTTPException(status_code=404, detail="One or both experiment runs were not found in your organization.")

    def _diff(x: float | None, y: float | None, scale: float = 1.0) -> float | None:
        if x is None or y is None:
            return None
        return round((y - x) * scale, 4)

    return {
        "run_a": _serialize_run(a),
        "run_b": _serialize_run(b),
        "deltas": {
            "accuracy_pp": _diff(a.accuracy, b.accuracy, 100.0),
            "f1_pp": _diff(a.f1_score, b.f1_score, 100.0),
            "faithfulness_pp": _diff(a.faithfulness, b.faithfulness, 100.0),
            "hallucination_rate_pp": _diff(a.hallucination_rate, b.hallucination_rate, 100.0),
            "avg_latency_ms": _diff(a.avg_latency_ms, b.avg_latency_ms, 1.0),
            "estimated_cost_usd": _diff(a.estimated_cost_usd, b.estimated_cost_usd, 1.0),
        },
        "regression_detected": bool(
            (a.accuracy is not None and b.accuracy is not None and b.accuracy < a.accuracy - 0.03)
            or (a.hallucination_rate is not None and b.hallucination_rate is not None and b.hallucination_rate > a.hallucination_rate + 0.05)
        ),
    }


@router.get("")
def list_experiments(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    exps = (
        db.query(Experiment)
        .options(joinedload(Experiment.runs).joinedload(ExperimentRun.model).joinedload(AIModel.provider))
        .filter(Experiment.organization_id == user.organization_id)
        .order_by(Experiment.updated_at.desc())
        .all()
    )
    return [_serialize_experiment(e, db) for e in exps]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_experiment(
    payload: ExperimentCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    dv_id = payload.dataset_version_id
    if payload.dataset_id:
        ds = db.query(Dataset).filter(Dataset.id == payload.dataset_id, Dataset.organization_id == user.organization_id).first()
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found in your organization.")
        if not dv_id:
            latest_dv = (
                db.query(DatasetVersion)
                .filter(DatasetVersion.dataset_id == ds.id)
                .order_by(DatasetVersion.created_at.desc())
                .first()
            )
            dv_id = latest_dv.id if latest_dv else None

    exp = Experiment(
        name=payload.name,
        objective=payload.objective,
        experiment_type=payload.experiment_type,
        benchmark_name=payload.benchmark_name,
        organization_id=user.organization_id,
        dataset_id=payload.dataset_id,
        dataset_version_id=dv_id,
        prompt_version_id=payload.prompt_version_id,
        config_json={
            "temperature": payload.temperature,
            "max_tokens": payload.max_tokens,
            "regression_threshold": payload.regression_threshold,
            "evaluator_mode": payload.evaluator_mode,
        },
        created_by=user.id,
        is_demo=False,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    log_audit(db, action="experiment.created", resource_type="experiment", resource_id=exp.id, user=user, details={"name": exp.name})
    return _serialize_experiment(exp, db)


@router.get("/{experiment_id}")
def get_experiment(
    experiment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    exp = (
        db.query(Experiment)
        .options(joinedload(Experiment.runs).joinedload(ExperimentRun.model).joinedload(AIModel.provider))
        .filter(Experiment.id == experiment_id, Experiment.organization_id == user.organization_id)
        .first()
    )
    if not exp:
        raise HTTPException(status_code=404, detail="Experiment not found.")
    return _serialize_experiment(exp, db)


@router.post("/{experiment_id}/run", dependencies=[Depends(rate_limit_llm)])
async def run_experiment(
    experiment_id: str,
    payload: ExperimentRunRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    exp = db.query(Experiment).filter(Experiment.id == experiment_id, Experiment.organization_id == user.organization_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experiment not found.")

    models = db.query(AIModel).options(joinedload(AIModel.provider)).filter(AIModel.id.in_(payload.model_ids)).all()
    if not models:
        raise HTTPException(status_code=404, detail="No valid models found.")

    executed = []
    errors = []
    for model in models:
        try:
            run = await execute_experiment_run(
                db,
                experiment=exp,
                model=model,
                version_tag=payload.version_tag,
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
                allow_demo_fallback=payload.allow_demo_fallback,
                user_id=user.id,
                organization_id=user.organization_id,
            )
            executed.append(_serialize_run(run))
        except ProviderError as exc:
            errors.append({"model_id": model.id, "model_name": model.display_name, "error": str(exc), "code": exc.code})

    log_audit(
        db,
        action="experiment.executed",
        resource_type="experiment",
        resource_id=exp.id,
        user=user,
        details={"runs_completed": len(executed), "errors": len(errors), "version_tag": payload.version_tag},
    )
    return {"experiment_id": exp.id, "runs": executed, "errors": errors}


@router.post("/runs/{run_id}/reproduce", dependencies=[Depends(rate_limit_llm)])
async def reproduce_run(
    run_id: str,
    allow_demo_fallback: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    orig = (
        db.query(ExperimentRun)
        .join(Experiment, ExperimentRun.experiment_id == Experiment.id)
        .options(joinedload(ExperimentRun.experiment), joinedload(ExperimentRun.model).joinedload(AIModel.provider))
        .filter(ExperimentRun.id == run_id, Experiment.organization_id == user.organization_id)
        .first()
    )
    if not orig:
        raise HTTPException(status_code=404, detail="Run not found.")
    params = orig.params_snapshot or {}
    try:
        new_run = await execute_experiment_run(
            db,
            experiment=orig.experiment,
            model=orig.model,
            version_tag=f"{orig.version_tag}-repro",
            temperature=params.get("temperature"),
            max_tokens=params.get("max_tokens"),
            allow_demo_fallback=allow_demo_fallback,
            user_id=user.id,
            organization_id=user.organization_id,
        )
    except ProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    log_audit(db, action="experiment.reproduced", resource_type="experiment_run", resource_id=new_run.id, user=user, details={"source_run_id": orig.id})
    return {
        "original_repro_hash": orig.repro_hash,
        "new_repro_hash": new_run.repro_hash,
        "hash_match": orig.repro_hash == new_run.repro_hash,
        "run": _serialize_run(new_run),
    }


@router.get("/runs/{run_id}/results")
def get_run_results(
    run_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    run = (
        db.query(ExperimentRun)
        .join(Experiment, ExperimentRun.experiment_id == Experiment.id)
        .options(joinedload(ExperimentRun.experiment), joinedload(ExperimentRun.model).joinedload(AIModel.provider))
        .filter(ExperimentRun.id == run_id, Experiment.organization_id == user.organization_id)
        .first()
    )
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    results = db.query(EvaluationResult).filter(EvaluationResult.run_id == run_id).order_by(EvaluationResult.item_index).all()
    feedbacks = db.query(Feedback).filter(Feedback.run_id == run_id, Feedback.organization_id == user.organization_id).all()
    fb_by_res: dict[str, list[dict[str, Any]]] = {}
    for fb in feedbacks:
        if fb.evaluation_result_id:
            fb_by_res.setdefault(fb.evaluation_result_id, []).append(
                {"id": fb.id, "human_score": fb.human_score, "verdict": fb.verdict, "notes": fb.notes, "created_at": fb.created_at.isoformat()}
            )
    return {
        "run": _serialize_run(run),
        "experiment_name": run.experiment.name if run.experiment else "",
        "benchmark_name": run.experiment.benchmark_name if run.experiment else "",
        "results": [
            {
                "id": er.id,
                "item_index": er.item_index,
                "prompt": er.prompt,
                "reference_answer": er.reference_answer,
                "context": er.context,
                "model_response": er.model_response,
                "scoring_method": er.scoring_method,
                "correctness": er.correctness,
                "precision": er.precision,
                "recall": er.recall,
                "f1_score": er.f1_score,
                "semantic_similarity": er.semantic_similarity,
                "context_relevance": er.context_relevance,
                "faithfulness": er.faithfulness,
                "completeness": er.completeness,
                "safety_score": er.safety_score,
                "hallucination_flagged": er.hallucination_flagged,
                "hallucination_score": er.hallucination_score,
                "latency_ms": er.latency_ms,
                "input_tokens": er.input_tokens,
                "output_tokens": er.output_tokens,
                "cost_usd": er.cost_usd,
                "details": er.details_json,
                "is_demo": er.is_demo,
                "feedback": fb_by_res.get(er.id, []),
            }
            for er in results
        ],
    }
