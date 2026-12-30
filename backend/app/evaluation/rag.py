from __future__ import annotations

import io
import re
from typing import Any, Optional

import numpy as np
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.evaluation.metrics import tokenize
from app.providers.base import estimate_tokens


def extract_text_from_bytes(filename: str, raw_bytes: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = page.extract_text() or ""
            if txt.strip():
                pages.append(f"[Page {idx}]\n{txt.strip()}")
        return "\n\n".join(pages).strip()
    return raw_bytes.decode("utf-8", errors="replace").strip()


def chunk_text(text: str, chunk_size: int = 500, chunk_overlap: int = 80) -> list[dict[str, Any]]:
    cleaned = re.sub(r"\r\n", "\n", (text or "").strip())
    if not cleaned:
        return []
    chunk_size = max(120, min(4000, chunk_size))
    chunk_overlap = max(0, min(chunk_overlap, chunk_size // 2))
    step = chunk_size - chunk_overlap

    chunks: list[dict[str, Any]] = []
    start = 0
    idx = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        # Snap to nearest word boundary when not at end
        if end < len(cleaned):
            ws = cleaned.rfind(" ", start + chunk_size // 2, end)
            if ws > start:
                end = ws
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(
                {
                    "chunk_index": idx,
                    "text": piece,
                    "token_estimate": estimate_tokens(piece),
                    "start_char": start,
                    "end_char": end,
                }
            )
            idx += 1
        if end >= len(cleaned):
            break
        start = max(start + 1, start + step)
    return chunks


def rank_chunks(
    chunks: list[str],
    query: str,
    top_k: int = 4,
    embedding_model: str = "tfidf-char-word",
) -> tuple[list[dict[str, Any]], str]:
    """
    Ranks chunks against query using SentenceTransformers if installed & requested,
    otherwise deterministic local TF-IDF cosine similarity.
    """
    if not chunks:
        return [], "tfidf-char-word"

    engine_used = "tfidf-char-word"
    sims: Optional[np.ndarray] = None

    if embedding_model.startswith("sentence-transformers/"):
        try:
            from sentence_transformers import SentenceTransformer

            st = SentenceTransformer(embedding_model)
            c_emb = st.encode(chunks, normalize_embeddings=True)
            q_emb = st.encode([query], normalize_embeddings=True)
            sims = np.dot(c_emb, q_emb[0])
            engine_used = embedding_model
        except Exception:
            engine_used = "tfidf-char-word (fallback: sentence-transformers unavailable)"

    if sims is None:
        ngram = (1, 2)
        if embedding_model == "tfidf-word-unigram":
            ngram = (1, 1)
        elif embedding_model == "tfidf-char-ngram":
            vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
            mat = vec.fit_transform(chunks + [query])
            sims = cosine_similarity(mat[:-1], mat[-1:]).ravel()
            engine_used = "tfidf-char-ngram"
        if sims is None:
            vec = TfidfVectorizer(ngram_range=ngram, sublinear_tf=True, stop_words="english")
            try:
                mat = vec.fit_transform(chunks + [query])
                sims = cosine_similarity(mat[:-1], mat[-1:]).ravel()
            except ValueError:
                sims = np.zeros(len(chunks))

    order = np.argsort(sims)[::-1][:top_k]
    ranked = []
    for rank, idx in enumerate(order, start=1):
        ranked.append(
            {
                "rank": rank,
                "chunk_index": int(idx),
                "score": round(float(max(0.0, sims[idx])), 4),
                "text": chunks[int(idx)],
            }
        )
    return ranked, engine_used


def evaluate_retrieval(
    ranked_chunks: list[dict[str, Any]],
    expected_keywords: list[str],
) -> dict[str, Any]:
    if not expected_keywords:
        avg_score = round(sum(c["score"] for c in ranked_chunks) / max(1, len(ranked_chunks)), 4)
        return {
            "precision_at_k": None,
            "recall_at_k": None,
            "mrr": None,
            "avg_similarity": avg_score,
            "keyword_hits": [],
            "note": "Provide expected keywords to compute Precision@K, Recall@K, and MRR.",
        }

    kws = [k.strip().lower() for k in expected_keywords if k.strip()]
    relevant_hits = 0
    first_relevant_rank: Optional[int] = None
    matched_kws: set[str] = set()

    for item in ranked_chunks:
        txt_l = item["text"].lower()
        hits = [kw for kw in kws if kw in txt_l]
        if hits:
            relevant_hits += 1
            matched_kws.update(hits)
            if first_relevant_rank is None:
                first_relevant_rank = item["rank"]

    prec_k = relevant_hits / max(1, len(ranked_chunks))
    rec_k = len(matched_kws) / max(1, len(kws))
    mrr = (1.0 / first_relevant_rank) if first_relevant_rank else 0.0
    return {
        "precision_at_k": round(prec_k, 4),
        "recall_at_k": round(rec_k, 4),
        "mrr": round(mrr, 4),
        "avg_similarity": round(sum(c["score"] for c in ranked_chunks) / max(1, len(ranked_chunks)), 4),
        "keyword_hits": sorted(matched_kws),
    }


def verify_citations(answer: str, retrieved_chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Checks citation markers [C1], [C2]... and verifies token grounding against each cited chunk."""
    citations = []
    for idx, chunk in enumerate(retrieved_chunks, start=1):
        c_toks = set(tokenize(chunk["text"], remove_stopwords=True))
        a_toks = set(tokenize(answer, remove_stopwords=True))
        overlap = len(c_toks & a_toks) / max(1, len(a_toks)) if a_toks else 0.0
        cited_explicitly = f"[C{idx}]" in answer or f"source {idx}" in answer.lower()
        citations.append(
            {
                "citation_id": f"C{idx}",
                "chunk_index": chunk["chunk_index"],
                "similarity_score": chunk["score"],
                "answer_overlap": round(overlap, 4),
                "explicitly_cited": cited_explicitly,
                "supported": overlap >= 0.15 or chunk["score"] >= 0.25,
            }
        )
    return citations
