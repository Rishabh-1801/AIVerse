from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.core.rate_limit import rate_limit_llm
from app.evaluation.frameworks import run_deepeval_evaluation, run_ragas_evaluation
from app.evaluation.hallucination import analyze_hallucinations
from app.evaluation.judge import run_llm_judge
from app.evaluation.metrics import evaluate_response_item
from app.models.entities import EvaluationResult, Experiment, ExperimentRun, Feedback, HallucinationAnalysis, User
from app.schemas.api import EvaluateSingleRequest, FeedbackCreateRequest, HallucinationCheckRequest
from app.services.audit import log_audit

router = APIRouter(prefix="/evaluations", tags=["Evaluation Engine & Hallucination Lab"])


@router.post("/score")
def evaluate_single(
    payload: EvaluateSingleRequest,
    _user: User = Depends(get_current_user),
) -> dict[str, Any]:
    metrics = evaluate_response_item(
        prompt=payload.prompt,
        model_response=payload.model_response,
        reference_answer=payload.reference_answer,
        context=payload.context,
    )
    return {
        "model_name": payload.model_name,
        "has_ground_truth": bool(payload.reference_answer and payload.reference_answer.strip()),
        "has_context": bool(payload.context and payload.context.strip()),
        **metrics,
    }


@router.post("/judge", dependencies=[Depends(rate_limit_llm)])
async def evaluate_with_llm_judge(
    payload: EvaluateSingleRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    """Executes real LLM-as-a-Judge grading using the caller's org API key."""
    return await run_llm_judge(
        db,
        prompt=payload.prompt,
        model_response=payload.model_response,
        reference_answer=payload.reference_answer,
        context=payload.context,
        organization_id=user.organization_id,
    )


@router.post("/frameworks")
def evaluate_with_frameworks(
    payload: EvaluateSingleRequest,
    _user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    """Runs native RAGAS and DeepEval integrations when installed (never fabricates scores)."""
    contexts = [payload.context] if payload.context and payload.context.strip() else []
    return {
        "ragas": run_ragas_evaluation(
            prompt=payload.prompt,
            model_response=payload.model_response,
            contexts=contexts,
            reference_answer=payload.reference_answer,
        ),
        "deepeval": run_deepeval_evaluation(
            prompt=payload.prompt,
            model_response=payload.model_response,
            contexts=contexts,
            reference_answer=payload.reference_answer,
        ),
    }


@router.get("/history")
def list_evaluation_history(
    limit: int = 30,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    rows = (
        db.query(EvaluationResult)
        .join(ExperimentRun, EvaluationResult.run_id == ExperimentRun.id)
        .join(Experiment, ExperimentRun.experiment_id == Experiment.id)
        .options(joinedload(EvaluationResult.run).joinedload(ExperimentRun.model))
        .filter(Experiment.organization_id == user.organization_id)
        .order_by(EvaluationResult.created_at.desc())
        .limit(min(100, limit))
        .all()
    )
    return [
        {
            "id": r.id,
            "run_id": r.run_id,
            "model_name": r.run.model.display_name if r.run and r.run.model else "Unknown",
            "prompt": r.prompt,
            "reference_answer": r.reference_answer,
            "model_response": r.model_response,
            "scoring_method": r.scoring_method,
            "correctness": r.correctness,
            "f1_score": r.f1_score,
            "semantic_similarity": r.semantic_similarity,
            "context_relevance": r.context_relevance,
            "faithfulness": r.faithfulness,
            "completeness": r.completeness,
            "safety_score": r.safety_score,
            "hallucination_flagged": r.hallucination_flagged,
            "latency_ms": r.latency_ms,
            "cost_usd": r.cost_usd,
            "is_demo": r.is_demo,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/hallucination/analyze", status_code=status.HTTP_201_CREATED)
def run_hallucination_check(
    payload: HallucinationCheckRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    res = analyze_hallucinations(
        reference_document=payload.reference_document,
        model_response=payload.model_response,
        threshold=payload.threshold,
    )
    record = HallucinationAnalysis(
        organization_id=user.organization_id,
        model_name=payload.model_name,
        prompt=payload.prompt,
        reference_document=payload.reference_document,
        model_response=payload.model_response,
        grounding_score=res["grounding_score"],
        hallucination_risk=res["hallucination_risk"],
        verdict=res["verdict"],
        claims_json=res["claims"],
        limitations_note=res["limitations_note"],
        is_demo=False,
        created_by=user.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    log_audit(db, action="hallucination.analyzed", resource_type="hallucination_analysis", resource_id=record.id, user=user, details={"verdict": record.verdict})
    return {
        "id": record.id,
        "model_name": record.model_name,
        "prompt": record.prompt,
        "reference_document": record.reference_document,
        "model_response": record.model_response,
        "created_at": record.created_at.isoformat(),
        **res,
    }


@router.get("/hallucination/history")
def list_hallucination_history(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    rows = (
        db.query(HallucinationAnalysis)
        .filter(HallucinationAnalysis.organization_id == user.organization_id)
        .order_by(HallucinationAnalysis.created_at.desc())
        .limit(30)
        .all()
    )
    return [
        {
            "id": r.id,
            "model_name": r.model_name,
            "prompt": r.prompt,
            "reference_document": r.reference_document,
            "model_response": r.model_response,
            "grounding_score": r.grounding_score,
            "hallucination_risk": r.hallucination_risk,
            "verdict": r.verdict,
            "claims": r.claims_json,
            "limitations_note": r.limitations_note,
            "is_demo": r.is_demo,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
def submit_feedback(
    payload: FeedbackCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    if not payload.evaluation_result_id and not payload.run_id:
        raise HTTPException(status_code=400, detail="Provide evaluation_result_id or run_id.")
    if payload.run_id:
        run_exists = (
            db.query(ExperimentRun)
            .join(Experiment, ExperimentRun.experiment_id == Experiment.id)
            .filter(ExperimentRun.id == payload.run_id, Experiment.organization_id == user.organization_id)
            .first()
        )
        if not run_exists:
            raise HTTPException(status_code=404, detail="Experiment run not found in your organization.")
    fb = Feedback(
        organization_id=user.organization_id,
        evaluation_result_id=payload.evaluation_result_id,
        run_id=payload.run_id,
        reviewer_id=user.id,
        human_score=payload.human_score,
        verdict=payload.verdict,
        notes=payload.notes,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    log_audit(db, action="feedback.submitted", resource_type="feedback", resource_id=fb.id, user=user, details={"score": fb.human_score, "verdict": fb.verdict})
    return {
        "id": fb.id,
        "evaluation_result_id": fb.evaluation_result_id,
        "run_id": fb.run_id,
        "human_score": fb.human_score,
        "verdict": fb.verdict,
        "notes": fb.notes,
        "created_at": fb.created_at.isoformat(),
    }


@router.get("/feedback")
def list_feedback(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    rows = (
        db.query(Feedback)
        .filter(Feedback.organization_id == user.organization_id)
        .order_by(Feedback.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": f.id,
            "evaluation_result_id": f.evaluation_result_id,
            "run_id": f.run_id,
            "human_score": f.human_score,
            "verdict": f.verdict,
            "notes": f.notes,
            "created_at": f.created_at.isoformat(),
        }
        for f in rows
    ]
