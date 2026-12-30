from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_role
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import rate_limit_llm
from app.evaluation.metrics import compute_faithfulness
from app.evaluation.rag import chunk_text, evaluate_retrieval, extract_text_from_bytes, rank_chunks, verify_citations
from app.models.entities import AIModel, RAGChunk, RAGDocument, User
from app.providers.base import ProviderError
from app.providers.registry import get_adapter
from app.schemas.api import RAGCompareConfigsRequest, RAGQueryRequest
from app.services.audit import log_audit

router = APIRouter(prefix="/rag", tags=["RAG Evaluation Lab"])


@router.get("/documents")
def list_documents(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    docs = (
        db.query(RAGDocument)
        .options(joinedload(RAGDocument.chunks))
        .filter(RAGDocument.organization_id == user.organization_id)
        .order_by(RAGDocument.created_at.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "content_type": d.content_type,
            "file_size_bytes": d.file_size_bytes,
            "char_count": d.char_count,
            "chunk_count": len(d.chunks),
            "chunk_size": d.chunk_size,
            "chunk_overlap": d.chunk_overlap,
            "embedding_model": d.embedding_model,
            "is_demo": d.is_demo,
            "preview": (d.extracted_text or "")[:280],
            "created_at": d.created_at.isoformat(),
        }
        for d in docs
    ]


@router.post("/documents/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    chunk_size: int = Form(500),
    chunk_overlap: int = Form(80),
    embedding_model: str = Form("tfidf-char-word"),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    settings = get_settings()
    raw = await file.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(raw) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.MAX_UPLOAD_MB} MB limit.")

    original_name = Path(file.filename or "document.txt").name
    ext = Path(original_name).suffix.lower()
    allowed_ext = {".pdf", ".txt", ".md", ".csv", ".json"}
    if ext not in allowed_ext:
        raise HTTPException(status_code=400, detail=f"Unsupported file type. Allowed: {', '.join(sorted(allowed_ext))}")

    try:
        text = extract_text_from_bytes(original_name, raw)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to extract text from {original_name}: {exc}") from exc

    if not text:
        raise HTTPException(status_code=400, detail="Document appears empty or contains no extractable text.")

    # Safe collision-free path preventing path traversal
    safe_stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", Path(original_name).stem)[:60] or "doc"
    storage_path = Path(settings.UPLOAD_DIR) / f"{uuid.uuid4().hex[:12]}-{safe_stem}{ext}"
    storage_path.write_bytes(raw)

    doc = RAGDocument(
        organization_id=user.organization_id,
        filename=original_name,
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(raw),
        char_count=len(text),
        extracted_text=text,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        embedding_model=embedding_model,
        storage_path=str(storage_path),
        is_demo=False,
        uploaded_by=user.id,
    )
    db.add(doc)
    db.flush()

    chunks = chunk_text(text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    for ch in chunks:
        db.add(
            RAGChunk(
                document_id=doc.id,
                chunk_index=ch["chunk_index"],
                text=ch["text"],
                token_estimate=ch["token_estimate"],
                chunk_size_cfg=chunk_size,
                embedding_model=embedding_model,
            )
        )
    db.commit()
    db.refresh(doc)
    log_audit(db, action="rag.document_uploaded", resource_type="rag_document", resource_id=doc.id, user=user, details={"filename": original_name, "chunks": len(chunks)})

    return {
        "id": doc.id,
        "filename": doc.filename,
        "char_count": doc.char_count,
        "chunk_count": len(chunks),
        "chunk_size": doc.chunk_size,
        "chunk_overlap": doc.chunk_overlap,
        "embedding_model": doc.embedding_model,
        "is_demo": doc.is_demo,
        "preview": text[:280],
        "created_at": doc.created_at.isoformat(),
    }


@router.post("/query", dependencies=[Depends(rate_limit_llm)])
async def rag_query(
    payload: RAGQueryRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    docs = (
        db.query(RAGDocument)
        .options(joinedload(RAGDocument.chunks))
        .filter(RAGDocument.id.in_(payload.document_ids), RAGDocument.organization_id == user.organization_id)
        .all()
    )
    if not docs:
        raise HTTPException(status_code=404, detail="Selected RAG documents not found in your organization.")

    chunk_texts: list[str] = []
    chunk_sources: list[dict[str, Any]] = []
    for d in docs:
        for ch in sorted(d.chunks, key=lambda c: c.chunk_index):
            chunk_texts.append(ch.text)
            chunk_sources.append({"document_id": d.id, "filename": d.filename, "chunk_index": ch.chunk_index})

    if not chunk_texts:
        raise HTTPException(status_code=400, detail="No indexed chunks found for selected documents.")

    ranked, engine_used = rank_chunks(chunk_texts, payload.query, top_k=payload.top_k, embedding_model=docs[0].embedding_model)
    for item in ranked:
        src = chunk_sources[item["chunk_index"]]
        item["document_id"] = src["document_id"]
        item["filename"] = src["filename"]

    retrieval_metrics = evaluate_retrieval(ranked, payload.expected_keywords)
    context_block = "\n\n".join(f"[C{i + 1}] ({c['filename']} · chunk {c['chunk_index']})\n{c['text']}" for i, c in enumerate(ranked))

    answer_text = ""
    exec_mode = "retrieval_only"
    model_name = "None"
    latency_ms = 0.0
    is_demo = False

    if payload.model_id:
        model = db.query(AIModel).options(joinedload(AIModel.provider)).filter(AIModel.id == payload.model_id).first()
        if model:
            model_name = model.display_name
            try:
                adapter, used_demo = get_adapter(
                    model.provider,
                    allow_demo_fallback=payload.allow_demo_fallback,
                    db=db,
                    organization_id=user.organization_id,
                )
                resp = await adapter.generate(
                    model_id=model.model_id,
                    system_prompt="Answer strictly from the numbered context passages [C1], [C2], etc. Cite sources inline like [C1].",
                    prompt=f"Context:\n{context_block}\n\nQuestion:\n{payload.query}",
                    temperature=0.1,
                    max_tokens=450,
                    input_cost_per_1m=model.input_cost_per_1m,
                    output_cost_per_1m=model.output_cost_per_1m,
                )
                answer_text = resp.text
                exec_mode = "demo" if used_demo else "live"
                latency_ms = resp.latency_ms
                is_demo = used_demo or resp.is_demo
            except ProviderError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    citations = verify_citations(answer_text, ranked) if answer_text else []
    faithfulness = compute_faithfulness(answer_text, context_block) if answer_text else None

    return {
        "query": payload.query,
        "embedding_engine_used": engine_used,
        "retrieved_chunks": ranked,
        "retrieval_metrics": retrieval_metrics,
        "generated_answer": answer_text,
        "model_name": model_name,
        "execution_mode": exec_mode,
        "latency_ms": latency_ms,
        "is_demo": is_demo,
        "faithfulness": faithfulness,
        "citations": citations,
    }


@router.post("/compare-configs")
def compare_rag_configs(
    payload: RAGCompareConfigsRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    doc = (
        db.query(RAGDocument)
        .filter(RAGDocument.id == payload.document_id, RAGDocument.organization_id == user.organization_id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    configs = []
    for cs in payload.chunk_sizes[:5]:
        cs_val = max(120, min(2500, int(cs)))
        overlap = max(20, min(cs_val // 5, 160))
        chunks = chunk_text(doc.extracted_text, chunk_size=cs_val, chunk_overlap=overlap)
        chunk_texts = [c["text"] for c in chunks]
        for tk in payload.top_k_values[:4]:
            ranked, engine_used = rank_chunks(chunk_texts, payload.query, top_k=tk, embedding_model=payload.embedding_model)
            metrics = evaluate_retrieval(ranked, payload.expected_keywords)
            configs.append(
                {
                    "chunk_size": cs_val,
                    "chunk_overlap": overlap,
                    "top_k": tk,
                    "total_chunks": len(chunks),
                    "embedding_engine": engine_used,
                    "avg_similarity": metrics["avg_similarity"],
                    "top1_score": ranked[0]["score"] if ranked else 0.0,
                    "precision_at_k": metrics["precision_at_k"],
                    "recall_at_k": metrics["recall_at_k"],
                    "mrr": metrics["mrr"],
                    "context_tokens_est": sum(len(c["text"]) // 4 for c in ranked),
                }
            )

    configs.sort(key=lambda c: (c["mrr"] if c["mrr"] is not None else c["top1_score"], c["avg_similarity"]), reverse=True)
    return {"document": doc.filename, "query": payload.query, "results": configs}
