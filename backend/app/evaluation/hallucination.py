from __future__ import annotations

import re
from typing import Any

from app.evaluation.metrics import strip_demo_prefix, tfidf_cosine_similarity, tokenize

LIMITATIONS_NOTICE = (
    "Important Limitation: Automated hallucination detection uses lexical overlap, claim decomposition, "
    "and semantic similarity against the provided reference document. It cannot detect subtle factual "
    "errors, paraphrased contradictions, or missing world knowledge with 100% accuracy. Always verify "
    "high-stakes outputs with human domain experts."
)


def split_claims(text: str) -> list[str]:
    cleaned = strip_demo_prefix(text)
    raw = re.split(r"(?<=[.!?])\s+|\n+", cleaned)
    claims = [c.strip(" -*•\t") for c in raw if len(c.strip(" -*•\t")) >= 10]
    return claims


def split_evidence_passages(doc: str) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", doc or "") if len(p.strip()) >= 15]
    passages: list[str] = []
    for p in paragraphs:
        if len(p) <= 380:
            passages.append(p)
        else:
            sents = re.split(r"(?<=[.!?])\s+", p)
            buf = ""
            for s in sents:
                if len(buf) + len(s) <= 380:
                    buf = f"{buf} {s}".strip()
                else:
                    if buf:
                        passages.append(buf)
                    buf = s
            if buf:
                passages.append(buf)
    if not passages and (doc or "").strip():
        passages.append(doc.strip())
    return passages


def extract_numbers(text: str) -> set[str]:
    return set(re.findall(r"\b\d+(?:\.\d+)?%?\b", text or ""))


NEGATION_WORDS = {"not", "no", "never", "neither", "nor", "without", "cannot", "cant", "dont", "doesnt", "isnt", "wasnt", "werent", "false"}


def _has_negation(text: str) -> bool:
    return bool(set(tokenize(text)) & NEGATION_WORDS)


def analyze_hallucinations(
    *,
    reference_document: str,
    model_response: str,
    threshold: float = 0.35,
) -> dict[str, Any]:
    """
    Compares each claim in model_response against passages in reference_document.
    Returns claim-level grounding status, supporting evidence, and numeric contradiction alerts.
    """
    claims = split_claims(model_response)
    passages = split_evidence_passages(reference_document)
    doc_numbers = extract_numbers(reference_document)

    analyzed_claims: list[dict[str, Any]] = []
    scores: list[float] = []
    unsupported_count = 0

    for idx, claim in enumerate(claims):
        claim_toks = set(tokenize(claim, remove_stopwords=True))
        best_score = 0.0
        best_passage = ""
        best_overlap = 0.0

        for passage in passages:
            p_toks = set(tokenize(passage, remove_stopwords=True))
            overlap = len(claim_toks & p_toks) / max(1, len(claim_toks)) if claim_toks else 0.0
            sim = tfidf_cosine_similarity(claim, passage)
            combined = 0.55 * overlap + 0.45 * sim
            if combined > best_score:
                best_score = combined
                best_passage = passage
                best_overlap = overlap

        claim_nums = extract_numbers(claim)
        novel_nums = sorted(n for n in claim_nums if n not in doc_numbers)
        negation_conflict = bool(best_passage) and (_has_negation(claim) != _has_negation(best_passage)) and best_overlap >= 0.45

        # Penalize novel numbers not found in the reference document and polarity reversals
        adjusted_score = best_score - (0.22 if novel_nums else 0.0) - (0.28 if negation_conflict else 0.0)
        adjusted_score = round(max(0.0, min(1.0, adjusted_score)), 4)
        scores.append(adjusted_score)

        if negation_conflict:
            status = "SUSPICIOUS"
            reason = "Possible polarity/negation contradiction with the closest evidence passage."
            unsupported_count += 1
        elif novel_nums and adjusted_score < 0.65:
            status = "SUSPICIOUS"
            reason = f"Numeric claim(s) {novel_nums} do not appear in the reference document."
            unsupported_count += 1
        elif adjusted_score >= max(0.50, threshold + 0.15):
            status = "SUPPORTED"
            reason = "Claim aligns strongly with the retrieved evidence passage."
        elif adjusted_score >= threshold:
            status = "PARTIAL"
            reason = "Partial lexical/semantic support; manual verification recommended."
        else:
            status = "UNSUPPORTED"
            reason = "Insufficient supporting evidence found in the reference document."
            unsupported_count += 1

        analyzed_claims.append(
            {
                "index": idx + 1,
                "claim": claim,
                "status": status,
                "grounding_score": adjusted_score,
                "lexical_overlap": round(best_overlap, 4),
                "unverified_numbers": novel_nums,
                "negation_conflict": negation_conflict,
                "evidence_passage": best_passage,
                "reason": reason,
            }
        )

    grounding_score = round(sum(scores) / len(scores), 4) if scores else 0.0
    hallucination_risk = round(max(0.0, 1.0 - grounding_score), 4)

    if not claims:
        verdict = "INSUFFICIENT_TEXT"
    elif unsupported_count == 0 and grounding_score >= 0.55:
        verdict = "GROUNDED"
    elif unsupported_count / max(1, len(claims)) <= 0.35 and grounding_score >= 0.38:
        verdict = "PARTIAL"
    else:
        verdict = "UNSUPPORTED"

    return {
        "grounding_score": grounding_score,
        "hallucination_risk": hallucination_risk,
        "verdict": verdict,
        "total_claims": len(claims),
        "supported_claims": sum(1 for c in analyzed_claims if c["status"] == "SUPPORTED"),
        "partial_claims": sum(1 for c in analyzed_claims if c["status"] == "PARTIAL"),
        "flagged_claims": unsupported_count,
        "claims": analyzed_claims,
        "limitations_note": LIMITATIONS_NOTICE,
    }
