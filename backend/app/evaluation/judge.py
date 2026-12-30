from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional

from sqlalchemy.orm import Session, joinedload

from app.models.entities import AIModel, ModelProvider
from app.providers.base import ProviderError
from app.providers.registry import get_adapter, resolve_api_key

logger = logging.getLogger("aiverse.judge")

JUDGE_SYSTEM_PROMPT = (
    "You are an impartial, strict AI evaluation judge. "
    "Grade the candidate model response objectively on a 0.0 to 1.0 scale. "
    "Respond ONLY with valid JSON containing keys: "
    "correctness (0..1 or null if no reference), faithfulness (0..1 or null if no context), "
    "relevance (0..1), completeness (0..1), hallucination_detected (boolean), reasoning (short string)."
)


def _select_judge_model(
    db: Session,
    *,
    organization_id: Optional[str],
    preferred_model_id: Optional[str] = None,
) -> Optional[AIModel]:
    if preferred_model_id:
        m = (
            db.query(AIModel)
            .options(joinedload(AIModel.provider))
            .filter(AIModel.id == preferred_model_id)
            .first()
        )
        if m and resolve_api_key(m.provider, db=db, organization_id=organization_id):
            return m

    candidates = (
        db.query(AIModel)
        .options(joinedload(AIModel.provider))
        .join(ModelProvider)
        .filter(AIModel.is_enabled.is_(True), ModelProvider.provider_type != "demo")
        .all()
    )
    # Prefer fast, low-cost free-tier judges (Gemini / Groq / OpenRouter)
    priority = {"gemini": 0, "groq": 1, "openrouter": 2, "openai": 3, "huggingface": 4}
    candidates.sort(key=lambda m: priority.get(m.provider.provider_type, 9))
    for m in candidates:
        if resolve_api_key(m.provider, db=db, organization_id=organization_id):
            return m
    return None


def _parse_judge_json(raw_text: str) -> Optional[dict[str, Any]]:
    text = (raw_text or "").strip()
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def _clamp(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        return round(max(0.0, min(1.0, f)), 4)
    except (ValueError, TypeError):
        return None


async def run_llm_judge(
    db: Session,
    *,
    prompt: str,
    model_response: str,
    reference_answer: Optional[str] = None,
    context: Optional[str] = None,
    organization_id: Optional[str] = None,
    judge_model_id: Optional[str] = None,
) -> dict[str, Any]:
    """
    Executes a real LLM-as-a-Judge call using the organization's own configured API key.
    Never fabricates judge scores when no provider key is configured.
    """
    judge = _select_judge_model(db, organization_id=organization_id, preferred_model_id=judge_model_id)
    if not judge:
        return {
            "status": "unavailable",
            "scoring_method": "llm_judge",
            "error": "No live provider API key configured for LLM-as-a-Judge in your organization.",
        }

    rubric_prompt = (
        f"Question:\n{prompt}\n\n"
        f"Reference Answer (ground truth, may be None):\n{reference_answer or 'None'}\n\n"
        f"Context (may be None):\n{context or 'None'}\n\n"
        f"Candidate Response:\n{model_response}\n\n"
        "Return JSON only."
    )

    try:
        adapter, used_demo = get_adapter(
            judge.provider,
            allow_demo_fallback=False,
            db=db,
            organization_id=organization_id,
        )
        if used_demo:
            return {
                "status": "unavailable",
                "scoring_method": "llm_judge",
                "error": "LLM-as-a-Judge refuses demo simulator responses.",
            }
        resp = await adapter.generate(
            model_id=judge.model_id,
            system_prompt=JUDGE_SYSTEM_PROMPT,
            prompt=rubric_prompt,
            temperature=0.0,
            max_tokens=300,
            input_cost_per_1m=judge.input_cost_per_1m,
            output_cost_per_1m=judge.output_cost_per_1m,
        )
    except ProviderError as exc:
        return {
            "status": "error",
            "scoring_method": "llm_judge",
            "judge_model": judge.display_name,
            "error": str(exc),
        }

    parsed = _parse_judge_json(resp.text)
    if not parsed:
        return {
            "status": "error",
            "scoring_method": "llm_judge",
            "judge_model": judge.display_name,
            "error": "Judge model did not return valid JSON.",
            "raw_excerpt": resp.text[:240],
        }

    return {
        "status": "completed",
        "scoring_method": "llm_judge",
        "judge_model": judge.display_name,
        "judge_model_id": judge.model_id,
        "correctness": _clamp(parsed.get("correctness")),
        "faithfulness": _clamp(parsed.get("faithfulness")),
        "relevance": _clamp(parsed.get("relevance")),
        "completeness": _clamp(parsed.get("completeness")),
        "hallucination_detected": bool(parsed.get("hallucination_detected", False)),
        "reasoning": str(parsed.get("reasoning", ""))[:500],
        "latency_ms": resp.latency_ms,
        "cost_usd": resp.cost_usd,
        "input_tokens": resp.input_tokens,
        "output_tokens": resp.output_tokens,
        "note": "Automated LLM-as-a-Judge score — always distinguish from verified human ground-truth accuracy.",
    }
