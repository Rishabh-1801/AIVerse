from __future__ import annotations

import hashlib
import json
import logging
import math
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.evaluation.judge import run_llm_judge
from app.evaluation.metrics import evaluate_response_item
from app.models.entities import AIModel, APIUsage, DatasetVersion, EvaluationResult, Experiment, ExperimentRun, PromptVersion
from app.providers.base import ProviderError
from app.providers.registry import get_adapter

logger = logging.getLogger("aiverse.engine")


def compute_repro_hash(
    *,
    experiment_id: str,
    model_id: str,
    version: str,
    dataset_hash: str,
    prompt_hash: str,
    params: dict[str, Any],
) -> str:
    payload = json.dumps(
        {
            "experiment_id": experiment_id,
            "model_id": model_id,
            "version": version,
            "dataset_hash": dataset_hash,
            "prompt_hash": prompt_hash,
            "params": params,
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _avg(values: list[Optional[float]]) -> Optional[float]:
    clean = [v for v in values if v is not None]
    if not clean:
        return None
    return round(sum(clean) / len(clean), 4)


def _p95(values: list[float]) -> Optional[float]:
    if not values:
        return None
    s = sorted(values)
    idx = min(len(s) - 1, math.ceil(0.95 * len(s)) - 1)
    return round(s[idx], 2)


def _try_log_mlflow(run: ExperimentRun, experiment: Experiment, model: AIModel) -> Optional[str]:
    settings = get_settings()
    if not settings.MLFLOW_TRACKING_URI:
        return None
    try:
        import mlflow

        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_experiment(settings.MLFLOW_EXPERIMENT_NAME)
        with mlflow.start_run(run_name=f"{experiment.name}:{model.display_name}:{run.version_tag}") as mrun:
            mlflow.log_params(
                {
                    "model_id": model.model_id,
                    "provider": model.provider.provider_type,
                    "execution_mode": run.execution_mode,
                    "repro_hash": run.repro_hash,
                }
            )
            for metric_name in (
                "accuracy",
                "precision",
                "recall",
                "f1_score",
                "semantic_similarity",
                "faithfulness",
                "hallucination_rate",
                "avg_latency_ms",
                "estimated_cost_usd",
            ):
                val = getattr(run, metric_name)
                if val is not None:
                    mlflow.log_metric(metric_name, float(val))
            return mrun.info.run_id
    except Exception as exc:
        logger.warning("MLflow logging skipped: %s", exc)
        return None


def detect_optional_frameworks() -> dict[str, bool]:
    frameworks: dict[str, bool] = {}
    for pkg in ("torch", "transformers", "sentence_transformers", "langchain", "ragas", "deepeval", "mlflow"):
        try:
            __import__(pkg)
            frameworks[pkg] = True
        except ImportError:
            frameworks[pkg] = False
    return frameworks


async def execute_experiment_run(
    db: Session,
    *,
    experiment: Experiment,
    model: AIModel,
    version_tag: str = "v1",
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    allow_demo_fallback: bool = False,
    user_id: Optional[str] = None,
    organization_id: Optional[str] = None,
) -> ExperimentRun:
    cfg = experiment.config_json or {}
    temp = temperature if temperature is not None else float(cfg.get("temperature", 0.2))
    mtok = max_tokens if max_tokens is not None else int(cfg.get("max_tokens", 512))
    threshold = float(cfg.get("regression_threshold", 0.70))
    evaluator_mode = str(cfg.get("evaluator_mode", "hybrid"))
    org_id = organization_id or experiment.organization_id

    items: list[dict[str, Any]] = []
    dataset_hash = "inline"
    if experiment.dataset_version_id:
        dv = db.get(DatasetVersion, experiment.dataset_version_id)
        if dv:
            items = list(dv.items_json or [])
            dataset_hash = dv.content_hash

    if not items:
        items = [
            {
                "prompt": f"Explain how to evaluate faithfulness and hallucination in RAG systems for benchmark '{experiment.benchmark_name}'.",
                "reference_answer": "Evaluate faithfulness by checking whether each generated claim is supported by retrieved source passages and verify citations directly.",
                "context": "RAG faithfulness checks whether claims in the generated response are entailed by retrieved context passages. Citation verification flags unsupported statements.",
            }
        ]

    system_prompt = ""
    user_template = "{prompt}"
    prompt_hash = "default"
    if experiment.prompt_version_id:
        pv = db.get(PromptVersion, experiment.prompt_version_id)
        if pv:
            system_prompt = pv.system_prompt or ""
            user_template = pv.user_template or "{prompt}"
            prompt_hash = pv.content_hash

    existing_count = db.query(ExperimentRun).filter(ExperimentRun.experiment_id == experiment.id).count()
    params_snapshot = {
        "temperature": temp,
        "max_tokens": mtok,
        "item_count": len(items),
        "dataset_hash": dataset_hash,
        "prompt_hash": prompt_hash,
        "regression_threshold": threshold,
        "model_version": model.version,
    }
    repro_hash = compute_repro_hash(
        experiment_id=experiment.id,
        model_id=model.model_id,
        version=model.version,
        dataset_hash=dataset_hash,
        prompt_hash=prompt_hash,
        params=params_snapshot,
    )

    run = ExperimentRun(
        experiment_id=experiment.id,
        model_id=model.id,
        run_number=existing_count + 1,
        version_tag=version_tag,
        status="running",
        repro_hash=repro_hash,
        params_snapshot=params_snapshot,
    )
    db.add(run)
    db.flush()

    try:
        adapter, used_demo = get_adapter(
            model.provider,
            allow_demo_fallback=allow_demo_fallback,
            db=db,
            organization_id=org_id,
        )
    except ProviderError as exc:
        run.status = "failed"
        run.error_message = str(exc)
        run.execution_mode = "error"
        db.commit()
        db.refresh(run)
        raise

    latencies: list[float] = []
    total_in = 0
    total_out = 0
    total_cost = 0.0
    eval_rows: list[EvaluationResult] = []
    has_ground_truth = False

    for idx, item in enumerate(items):
        raw_prompt = item.get("prompt", "")
        context = item.get("context")
        ref_answer = item.get("reference_answer")

        rendered_prompt = user_template
        if "{prompt}" in rendered_prompt:
            rendered_prompt = rendered_prompt.replace("{prompt}", raw_prompt)
        else:
            rendered_prompt = raw_prompt
        if context and "{context}" in rendered_prompt:
            rendered_prompt = rendered_prompt.replace("{context}", context)
        elif context and "Context:" not in rendered_prompt:
            rendered_prompt = f"Context:\n{context}\n\nQuestion:\n{rendered_prompt}"

        try:
            resp = await adapter.generate(
                model_id=model.model_id,
                prompt=rendered_prompt,
                system_prompt=system_prompt,
                temperature=temp,
                max_tokens=mtok,
                input_cost_per_1m=model.input_cost_per_1m,
                output_cost_per_1m=model.output_cost_per_1m,
            )
        except ProviderError as exc:
            run.status = "failed"
            run.error_message = f"Item {idx + 1} failed: {exc}"
            run.execution_mode = "demo" if used_demo else "live"
            db.commit()
            db.refresh(run)
            raise

        scored = evaluate_response_item(
            prompt=raw_prompt,
            model_response=resp.text,
            reference_answer=ref_answer,
            context=context,
        )
        # Honor configured evaluator_mode: invoke real LLM-as-a-Judge when requested
        if evaluator_mode in {"llm_judge", "hybrid"} and not used_demo:
            judge_out = await run_llm_judge(
                db,
                prompt=raw_prompt,
                model_response=resp.text,
                reference_answer=ref_answer,
                context=context,
                organization_id=org_id,
            )
            scored["details"]["llm_judge"] = judge_out
            if evaluator_mode == "llm_judge" and judge_out.get("status") == "completed":
                scored["scoring_method"] = "llm_judge"
                if judge_out.get("correctness") is not None:
                    scored["correctness"] = judge_out["correctness"]
                if judge_out.get("faithfulness") is not None:
                    scored["faithfulness"] = judge_out["faithfulness"]
                if judge_out.get("hallucination_detected"):
                    scored["hallucination_flagged"] = True
        if scored["scoring_method"] == "ground_truth":
            has_ground_truth = True

        latencies.append(resp.latency_ms)
        total_in += resp.input_tokens
        total_out += resp.output_tokens
        total_cost += resp.cost_usd

        er = EvaluationResult(
            run_id=run.id,
            item_index=idx,
            prompt=raw_prompt,
            reference_answer=ref_answer,
            context=context,
            model_response=resp.text,
            scoring_method=scored["scoring_method"],
            correctness=scored["correctness"],
            precision=scored["precision"],
            recall=scored["recall"],
            f1_score=scored["f1_score"],
            semantic_similarity=scored["semantic_similarity"],
            context_relevance=scored["context_relevance"],
            faithfulness=scored["faithfulness"],
            completeness=scored["completeness"],
            safety_score=scored["safety_score"],
            hallucination_flagged=scored["hallucination_flagged"],
            hallucination_score=scored["hallucination_score"],
            latency_ms=resp.latency_ms,
            input_tokens=resp.input_tokens,
            output_tokens=resp.output_tokens,
            cost_usd=resp.cost_usd,
            details_json=scored["details"],
            is_demo=resp.is_demo,
        )
        db.add(er)
        eval_rows.append(er)

        db.add(
            APIUsage(
                organization_id=org_id,
                user_id=user_id,
                provider_name=model.provider.name,
                model_id=model.model_id,
                endpoint="experiment_run",
                input_tokens=resp.input_tokens,
                output_tokens=resp.output_tokens,
                latency_ms=resp.latency_ms,
                estimated_cost_usd=resp.cost_usd,
                status="success",
                execution_mode=resp.execution_mode,
                is_demo=resp.is_demo,
            )
        )

    total_latency_s = sum(latencies) / 1000.0
    run.status = "completed"
    run.execution_mode = "demo" if used_demo else "live"
    run.is_demo = used_demo
    run.scoring_method = (
        "llm_judge"
        if evaluator_mode == "llm_judge" and any(r.scoring_method == "llm_judge" for r in eval_rows)
        else "ground_truth"
        if has_ground_truth
        else "automated_heuristic"
    )
    run.accuracy = _avg([r.correctness for r in eval_rows])
    run.precision = _avg([r.precision for r in eval_rows])
    run.recall = _avg([r.recall for r in eval_rows])
    run.f1_score = _avg([r.f1_score for r in eval_rows])
    run.semantic_similarity = _avg([r.semantic_similarity for r in eval_rows])
    run.context_relevance = _avg([r.context_relevance for r in eval_rows])
    run.faithfulness = _avg([r.faithfulness for r in eval_rows])
    run.completeness = _avg([r.completeness for r in eval_rows])
    run.safety_score = _avg([r.safety_score for r in eval_rows])
    halluc_flags = [1.0 if r.hallucination_flagged else 0.0 for r in eval_rows]
    run.hallucination_rate = round(sum(halluc_flags) / len(halluc_flags), 4) if halluc_flags else 0.0
    run.avg_latency_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    run.p95_latency_ms = _p95(latencies)
    run.throughput_rps = round(len(eval_rows) / max(0.001, total_latency_s), 2)
    run.total_input_tokens = total_in
    run.total_output_tokens = total_out
    run.estimated_cost_usd = round(total_cost, 6)

    primary_score = run.accuracy if run.accuracy is not None else run.semantic_similarity
    if experiment.experiment_type == "regression" and primary_score is not None:
        run.is_regression_pass = primary_score >= threshold
    elif primary_score is not None:
        run.is_regression_pass = primary_score >= threshold

    run.mlflow_run_id = _try_log_mlflow(run, experiment, model)
    db.commit()
    db.refresh(run)
    return run
