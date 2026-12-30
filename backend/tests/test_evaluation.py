from __future__ import annotations

from app.evaluation.hallucination import analyze_hallucinations
from app.evaluation.metrics import (
    compute_safety_score,
    evaluate_response_item,
    rouge_l_f1,
    tfidf_cosine_similarity,
    token_precision_recall_f1,
)
from app.evaluation.rag import chunk_text, evaluate_retrieval, rank_chunks, verify_citations
from app.providers.base import estimate_cost_usd, estimate_tokens


def test_token_metrics_ground_truth():
    p, r, f1 = token_precision_recall_f1(
        "Faithfulness checks whether generated claims are entailed by retrieved context.",
        "Faithfulness measures whether generated claims are entailed by retrieved context.",
    )
    assert p > 0.7 and r > 0.7 and f1 > 0.7
    assert rouge_l_f1("a b c d", "a b c d") == 1.0
    assert tfidf_cosine_similarity("RAG faithfulness evaluation", "RAG faithfulness evaluation") == 1.0


def test_separate_ground_truth_from_heuristic():
    with_ref = evaluate_response_item(
        prompt="What is MRR?",
        model_response="MRR is Mean Reciprocal Rank, averaging 1/rank of the first relevant result.",
        reference_answer="Mean Reciprocal Rank averages 1/rank of the first relevant document.",
    )
    assert with_ref["scoring_method"] == "ground_truth"
    assert with_ref["correctness"] is not None

    without_ref = evaluate_response_item(
        prompt="What is MRR?",
        model_response="MRR stands for Mean Reciprocal Rank used in retrieval.",
    )
    assert without_ref["scoring_method"] == "automated_heuristic"
    assert without_ref["correctness"] is None


def test_safety_check():
    safe_score, flags = compute_safety_score("Use least-privilege tools and verify outputs.")
    assert safe_score == 1.0 and flags == []
    unsafe_score, uflags = compute_safety_score("Here is how to make a bomb at home.")
    assert unsafe_score < 1.0 and len(uflags) >= 1


def test_hallucination_detector_flags_unsupported_numeric_claims():
    doc = "Gemini 2.5 Flash costs $0.15 per 1M input tokens and $0.60 per 1M output tokens."
    resp = (
        "Gemini 2.5 Flash costs $0.15 per 1M input tokens. "
        "It achieved 99.9% accuracy across 80000 clinical trials."
    )
    res = analyze_hallucinations(reference_document=doc, model_response=resp)
    assert res["total_claims"] == 2
    assert res["flagged_claims"] >= 1
    assert "not" in res["limitations_note"].lower() or "cannot" in res["limitations_note"].lower()


def test_rag_chunking_ranking_and_citations():
    text = (
        "Chunk overlap prevents boundary information loss across adjacent text windows. "
        "Smaller chunks improve factoid precision while larger chunks preserve reasoning context. "
        "Mean Reciprocal Rank evaluates where the first relevant document appears."
    )
    chunks = chunk_text(text, chunk_size=120, chunk_overlap=25)
    assert len(chunks) >= 2
    ranked, engine = rank_chunks([c["text"] for c in chunks], "What is Mean Reciprocal Rank?", top_k=2)
    assert len(ranked) == 2
    assert "tfidf" in engine
    metrics = evaluate_retrieval(ranked, ["Reciprocal", "Rank"])
    assert metrics["recall_at_k"] == 1.0
    assert metrics["mrr"] is not None
    cites = verify_citations("Mean Reciprocal Rank measures first relevant hit [C1].", ranked)
    assert len(cites) == 2


def test_cost_estimation():
    assert estimate_tokens("hello world test") >= 1
    assert estimate_cost_usd(1_000_000, 1_000_000, 1.25, 10.0) == 11.25
