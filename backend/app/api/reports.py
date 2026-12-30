from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_role
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import AIModel, Dataset, DatasetVersion, Experiment, ExperimentRun, ResearchReport, User
from app.schemas.api import ReportCreateRequest
from app.services.audit import log_audit
from app.services.pdf_report import generate_research_pdf

router = APIRouter(prefix="/reports", tags=["Research Reports"])


def _serialize(r: ResearchReport) -> dict[str, Any]:
    return {
        "id": r.id,
        "title": r.title,
        "experiment_id": r.experiment_id,
        "objective": r.objective,
        "methodology": r.methodology,
        "limitations": r.limitations,
        "conclusions": r.conclusions,
        "summary": r.summary_json,
        "has_pdf": bool(r.pdf_path and Path(r.pdf_path).exists()),
        "is_demo": r.is_demo,
        "created_at": r.created_at.isoformat(),
    }


@router.get("")
def list_reports(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    rows = (
        db.query(ResearchReport)
        .filter(ResearchReport.organization_id == user.organization_id)
        .order_by(ResearchReport.created_at.desc())
        .all()
    )
    return [_serialize(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: ReportCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    settings = get_settings()
    exp = None
    runs: list[ExperimentRun] = []
    if payload.experiment_id:
        exp = (
            db.query(Experiment)
            .options(joinedload(Experiment.runs).joinedload(ExperimentRun.model).joinedload(AIModel.provider))
            .filter(Experiment.id == payload.experiment_id, Experiment.organization_id == user.organization_id)
            .first()
        )
        if not exp:
            raise HTTPException(status_code=404, detail="Experiment not found.")
        runs = [r for r in exp.runs if r.status == "completed"]
    else:
        runs = (
            db.query(ExperimentRun)
            .join(Experiment, ExperimentRun.experiment_id == Experiment.id)
            .options(joinedload(ExperimentRun.model).joinedload(AIModel.provider))
            .filter(Experiment.organization_id == user.organization_id, ExperimentRun.status == "completed")
            .order_by(ExperimentRun.created_at.desc())
            .limit(40)
            .all()
        )

    latest_by_model: dict[str, ExperimentRun] = {}
    for r in sorted(runs, key=lambda x: x.created_at):
        latest_by_model[r.model_id] = r

    models_summary = [
        {
            "model_name": r.model.display_name,
            "accuracy": r.accuracy,
            "precision": r.precision,
            "recall": r.recall,
            "f1_score": r.f1_score,
            "semantic_similarity": r.semantic_similarity,
            "faithfulness": r.faithfulness,
            "hallucination_rate": r.hallucination_rate,
            "avg_latency_ms": r.avg_latency_ms,
            "estimated_cost_usd": r.estimated_cost_usd,
            "execution_mode": r.execution_mode,
        }
        for r in latest_by_model.values()
    ]
    models_summary.sort(key=lambda m: m.get("accuracy") or m.get("semantic_similarity") or 0.0, reverse=True)

    dataset_info: dict[str, Any] = {}
    if exp and exp.dataset_id:
        ds = db.get(Dataset, exp.dataset_id)
        dv = db.get(DatasetVersion, exp.dataset_version_id) if exp.dataset_version_id else None
        dataset_info = {
            "name": ds.name if ds else "N/A",
            "version": dv.version if dv else "N/A",
            "item_count": dv.item_count if dv else 0,
        }

    contains_demo = any(r.is_demo for r in runs)
    summary = {
        "experiment_name": exp.name if exp else "Cross-Experiment Portfolio Summary",
        "contains_demo_data": contains_demo,
        "scoring_method": "ground_truth" if any(r.scoring_method == "ground_truth" for r in runs) else "automated_heuristic",
        "dataset_info": dataset_info,
        "models": models_summary,
    }

    report_id = str(uuid.uuid4())
    pdf_path = Path(settings.REPORT_DIR) / f"aiverse-report-{report_id[:8]}.pdf"
    generate_research_pdf(
        pdf_path,
        title=payload.title,
        objective=payload.objective or (exp.objective if exp else ""),
        methodology=payload.methodology,
        limitations=payload.limitations,
        conclusions=payload.conclusions,
        summary=summary,
        is_demo=contains_demo,
    )

    rep = ResearchReport(
        id=report_id,
        organization_id=user.organization_id,
        title=payload.title,
        experiment_id=exp.id if exp else None,
        objective=payload.objective or (exp.objective if exp else ""),
        methodology=payload.methodology,
        limitations=payload.limitations,
        conclusions=payload.conclusions,
        summary_json=summary,
        pdf_path=str(pdf_path),
        is_demo=contains_demo,
        generated_by=user.id,
    )
    db.add(rep)
    db.commit()
    db.refresh(rep)
    log_audit(db, action="report.generated", resource_type="research_report", resource_id=rep.id, user=user, details={"title": rep.title})
    return _serialize(rep)


@router.get("/{report_id}/download")
def download_report_pdf(
    report_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rep = (
        db.query(ResearchReport)
        .filter(ResearchReport.id == report_id, ResearchReport.organization_id == user.organization_id)
        .first()
    )
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found.")
    settings = get_settings()
    pdf_path = Path(rep.pdf_path) if rep.pdf_path else Path(settings.REPORT_DIR) / f"aiverse-report-{rep.id[:8]}.pdf"
    if not pdf_path.exists():
        # Regenerate PDF from persisted DB summary (handles ephemeral serverless /tmp seamlessly)
        pdf_path = Path(settings.REPORT_DIR) / f"aiverse-report-{rep.id[:8]}.pdf"
        generate_research_pdf(
            pdf_path,
            title=rep.title,
            objective=rep.objective or "",
            methodology=rep.methodology or "",
            limitations=rep.limitations or "",
            conclusions=rep.conclusions or "",
            summary=rep.summary_json or {},
            is_demo=bool(rep.is_demo),
        )
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in rep.title)[:60]
    return FileResponse(
        str(pdf_path),
        media_type="application/pdf",
        filename=f"{safe_name}.pdf",
    )
