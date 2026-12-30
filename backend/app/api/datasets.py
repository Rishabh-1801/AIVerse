from __future__ import annotations

import csv
import hashlib
import io
import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.models.entities import Dataset, DatasetVersion, User
from app.schemas.api import DatasetCreateRequest, DatasetVersionCreateRequest
from app.services.audit import log_audit

router = APIRouter(prefix="/datasets", tags=["Datasets"])


def _hash_items(items: list[dict[str, Any]]) -> str:
    return hashlib.sha256(json.dumps(items, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _serialize_dataset(ds: Dataset) -> dict[str, Any]:
    versions = sorted(ds.versions, key=lambda v: v.created_at, reverse=True)
    return {
        "id": ds.id,
        "name": ds.name,
        "description": ds.description,
        "category": ds.category,
        "is_demo": ds.is_demo,
        "created_at": ds.created_at.isoformat(),
        "version_count": len(versions),
        "latest_version": versions[0].version if versions else None,
        "latest_item_count": versions[0].item_count if versions else 0,
        "versions": [
            {
                "id": v.id,
                "version": v.version,
                "content_hash": v.content_hash,
                "item_count": v.item_count,
                "changelog": v.changelog,
                "preview": (v.items_json or [])[:5],
                "created_at": v.created_at.isoformat(),
            }
            for v in versions
        ],
    }


@router.get("")
def list_datasets(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    rows = (
        db.query(Dataset)
        .options(joinedload(Dataset.versions))
        .filter(Dataset.organization_id == user.organization_id)
        .order_by(Dataset.created_at.desc())
        .all()
    )
    return [_serialize_dataset(ds) for ds in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_dataset(
    payload: DatasetCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    ds = Dataset(
        name=payload.name,
        description=payload.description,
        category=payload.category,
        organization_id=user.organization_id,
        created_by=user.id,
        is_demo=False,
    )
    db.add(ds)
    db.flush()
    items = [item.model_dump() for item in payload.items]
    ver = DatasetVersion(
        dataset_id=ds.id,
        version=payload.version,
        content_hash=_hash_items(items),
        item_count=len(items),
        items_json=items,
        changelog="Initial dataset version.",
    )
    db.add(ver)
    db.commit()
    db.refresh(ds)
    log_audit(db, action="dataset.created", resource_type="dataset", resource_id=ds.id, user=user, details={"items": len(items)})
    return _serialize_dataset(ds)


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_dataset_file(
    name: str = Form(...),
    category: str = Form("QA"),
    description: str = Form(""),
    version: str = Form("v1.0.0"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Dataset file exceeds 5 MB limit.")

    fname = (file.filename or "").lower()
    items: list[dict[str, Any]] = []
    try:
        text = raw.decode("utf-8", errors="replace")
        if fname.endswith(".json"):
            data = json.loads(text)
            if isinstance(data, list):
                for row in data:
                    if isinstance(row, dict) and row.get("prompt"):
                        items.append(
                            {
                                "prompt": str(row["prompt"]),
                                "reference_answer": row.get("reference_answer") or row.get("answer") or row.get("expected"),
                                "context": row.get("context"),
                                "tags": row.get("tags") or [],
                            }
                        )
        elif fname.endswith(".jsonl"):
            for line in text.splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                if row.get("prompt"):
                    items.append(
                        {
                            "prompt": str(row["prompt"]),
                            "reference_answer": row.get("reference_answer") or row.get("answer"),
                            "context": row.get("context"),
                            "tags": row.get("tags") or [],
                        }
                    )
        elif fname.endswith(".csv"):
            reader = csv.DictReader(io.StringIO(text))
            for row in reader:
                prompt = row.get("prompt") or row.get("question") or ""
                if prompt.strip():
                    items.append(
                        {
                            "prompt": prompt.strip(),
                            "reference_answer": row.get("reference_answer") or row.get("answer") or None,
                            "context": row.get("context") or None,
                            "tags": [t.strip() for t in (row.get("tags") or "").split(",") if t.strip()],
                        }
                    )
        else:
            raise HTTPException(status_code=400, detail="Unsupported format. Upload .json, .jsonl, or .csv.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not parse dataset file: {exc}") from exc

    if not items:
        raise HTTPException(status_code=400, detail="No valid dataset items found. Ensure a 'prompt' or 'question' field exists.")

    ds = Dataset(
        name=name,
        description=description,
        category=category,
        organization_id=user.organization_id,
        created_by=user.id,
        is_demo=False,
    )
    db.add(ds)
    db.flush()
    ver = DatasetVersion(
        dataset_id=ds.id,
        version=version,
        content_hash=_hash_items(items),
        item_count=len(items),
        items_json=items,
        changelog=f"Uploaded from {file.filename}",
    )
    db.add(ver)
    db.commit()
    db.refresh(ds)
    log_audit(db, action="dataset.uploaded", resource_type="dataset", resource_id=ds.id, user=user, details={"file": file.filename, "items": len(items)})
    return _serialize_dataset(ds)


@router.post("/{dataset_id}/versions", status_code=status.HTTP_201_CREATED)
def add_dataset_version(
    dataset_id: str,
    payload: DatasetVersionCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("researcher")),
) -> dict[str, Any]:
    ds = (
        db.query(Dataset)
        .options(joinedload(Dataset.versions))
        .filter(Dataset.id == dataset_id, Dataset.organization_id == user.organization_id)
        .first()
    )
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    items = [i.model_dump() for i in payload.items]
    ver = DatasetVersion(
        dataset_id=ds.id,
        version=payload.version,
        content_hash=_hash_items(items),
        item_count=len(items),
        items_json=items,
        changelog=payload.changelog,
    )
    db.add(ver)
    db.commit()
    db.refresh(ds)
    log_audit(db, action="dataset.version_added", resource_type="dataset", resource_id=ds.id, user=user, details={"version": payload.version})
    return _serialize_dataset(ds)
