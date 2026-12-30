from __future__ import annotations

from typing import Any, Optional


def run_ragas_evaluation(
    *,
    prompt: str,
    model_response: str,
    contexts: list[str],
    reference_answer: Optional[str] = None,
) -> dict[str, Any]:
    """Real optional RAGAS integration. Never fabricates scores when ragas is not installed."""
    try:
        from datasets import Dataset as HFDataset
        from ragas import evaluate as ragas_evaluate
        from ragas.metrics import answer_relevancy, context_precision, faithfulness
    except ImportError:
        return {
            "framework": "ragas",
            "status": "unavailable",
            "message": "RAGAS is not installed. Run 'pip install -r backend/requirements-ml.txt' to enable native RAGAS scoring.",
        }

    try:
        row: dict[str, Any] = {
            "question": [prompt],
            "answer": [model_response],
            "contexts": [contexts or [""]],
        }
        metrics = [faithfulness, answer_relevancy]
        if reference_answer:
            row["ground_truth"] = [reference_answer]
            metrics.append(context_precision)
        ds = HFDataset.from_dict(row)
        result = ragas_evaluate(ds, metrics=metrics)
        scores = {k: round(float(v), 4) for k, v in dict(result).items() if isinstance(v, (int, float))}
        return {"framework": "ragas", "status": "completed", "scores": scores}
    except Exception as exc:
        return {"framework": "ragas", "status": "error", "message": str(exc)}


def run_deepeval_evaluation(
    *,
    prompt: str,
    model_response: str,
    contexts: list[str],
    reference_answer: Optional[str] = None,
) -> dict[str, Any]:
    """Real optional DeepEval integration. Never fabricates scores when deepeval is not installed."""
    try:
        from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric
        from deepeval.test_case import LLMTestCase
    except ImportError:
        return {
            "framework": "deepeval",
            "status": "unavailable",
            "message": "DeepEval is not installed. Run 'pip install -r backend/requirements-ml.txt' to enable native DeepEval scoring.",
        }

    try:
        case = LLMTestCase(
            input=prompt,
            actual_output=model_response,
            expected_output=reference_answer,
            retrieval_context=contexts or [],
        )
        scores: dict[str, Any] = {}
        ar = AnswerRelevancyMetric()
        ar.measure(case)
        scores["answer_relevancy"] = {"score": round(float(ar.score), 4), "reason": getattr(ar, "reason", "")}
        if contexts:
            fm = FaithfulnessMetric()
            fm.measure(case)
            scores["faithfulness"] = {"score": round(float(fm.score), 4), "reason": getattr(fm, "reason", "")}
        return {"framework": "deepeval", "status": "completed", "scores": scores}
    except Exception as exc:
        return {"framework": "deepeval", "status": "error", "message": str(exc)}
