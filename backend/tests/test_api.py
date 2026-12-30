from __future__ import annotations

import io
import os


def _auth_headers(client, email: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_health_and_unauthenticated_blocked(client):
    assert client.get("/health").status_code == 200
    private_gets = [
        "/api/v1/dashboard/overview",
        "/api/v1/models",
        "/api/v1/models/providers",
        "/api/v1/experiments",
        "/api/v1/datasets",
        "/api/v1/prompts",
        "/api/v1/evaluations/history",
        "/api/v1/evaluations/hallucination/history",
        "/api/v1/rag/documents",
        "/api/v1/benchmarks/leaderboard",
        "/api/v1/reports",
        "/api/v1/admin/usage",
        "/api/v1/admin/audit-logs",
        "/api/v1/admin/system-status",
    ]
    for path in private_gets:
        assert client.get(path).status_code == 401, f"{path} should require auth"


def test_auth_login_and_rbac(client):
    bad = client.post("/api/v1/auth/login", json={"email": "admin@aiverse.lab", "password": "wrong"})
    assert bad.status_code == 401

    aheaders = _auth_headers(client, "admin@aiverse.lab", "AIVerse!2026")
    me = client.get("/api/v1/auth/me", headers=aheaders)
    assert me.status_code == 200 and me.json()["role"] == "admin"

    # Viewer cannot mutate provider keys or run comparisons
    vheaders = _auth_headers(client, "viewer@aiverse.lab", "Viewer!2026")
    providers = client.get("/api/v1/models/providers", headers=vheaders).json()
    deny_key = client.patch(f"/api/v1/models/providers/{providers[0]['id']}", json={"api_key": "fake-key"}, headers=vheaders)
    assert deny_key.status_code == 403

    # Researcher can store own org key, CANNOT change global provider base_url or model pricing
    rheaders = _auth_headers(client, "researcher@aiverse.lab", "Research!2026")
    deny_base = client.patch(f"/api/v1/models/providers/{providers[0]['id']}", json={"base_url": "https://evil.example"}, headers=rheaders)
    assert deny_base.status_code == 403
    models = client.get("/api/v1/models", headers=rheaders).json()
    deny_price = client.patch(f"/api/v1/models/{models[0]['id']}", json={"input_cost_per_1m": 0.0}, headers=rheaders)
    assert deny_price.status_code == 403


def test_cross_organization_data_isolation_and_key_isolation(client):
    # Register two completely separate public customers
    reg_a = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@org-a.example.com", "full_name": "Alice A", "password": "StrongPassword!1", "organization_name": "Org Alpha"},
    )
    assert reg_a.status_code == 201
    assert reg_a.json()["user"]["role"] == "researcher"  # Never grants admin
    ha = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}

    reg_b = client.post(
        "/api/v1/auth/register",
        json={"email": "bob@org-b.example.com", "full_name": "Bob B", "password": "StrongPassword!2", "organization_name": "Org Beta"},
    )
    assert reg_b.status_code == 201
    hb = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}
    assert reg_a.json()["user"]["organization_id"] != reg_b.json()["user"]["organization_id"]

    # Org A creates a dataset, experiment, RAG doc, and PDF report
    ds_a = client.post(
        "/api/v1/datasets",
        json={"name": "Alpha Secret Dataset", "category": "QA", "items": [{"prompt": "Secret?", "reference_answer": "42"}]},
        headers=ha,
    )
    assert ds_a.status_code == 201
    exp_a = client.post(
        "/api/v1/experiments",
        json={"name": "Alpha Private Exp", "dataset_id": ds_a.json()["id"], "benchmark_name": "AlphaBench"},
        headers=ha,
    )
    assert exp_a.status_code == 201
    exp_id = exp_a.json()["id"]

    rep_a = client.post("/api/v1/reports", json={"title": "Alpha Confidential Report", "experiment_id": exp_id}, headers=ha)
    assert rep_a.status_code == 201
    rep_id = rep_a.json()["id"]

    # Org B MUST NOT see or download Org A's records
    assert client.get("/api/v1/datasets", headers=hb).json() == []
    assert client.get("/api/v1/experiments", headers=hb).json() == []
    assert client.get(f"/api/v1/experiments/{exp_id}", headers=hb).status_code == 404
    assert client.get("/api/v1/reports", headers=hb).json() == []
    assert client.get(f"/api/v1/reports/{rep_id}/download", headers=hb).status_code == 404

    # Org A saves its own encrypted API key; Org B MUST NOT inherit or see it!
    provs_a = client.get("/api/v1/models/providers", headers=ha).json()
    gem = next(p for p in provs_a if p["provider_type"] == "gemini")
    save_a = client.patch(f"/api/v1/models/providers/{gem['id']}", json={"api_key": "org-a-secret-key-9999"}, headers=ha)
    assert save_a.status_code == 200 and save_a.json()["has_api_key"] is True
    provs_b = client.get("/api/v1/models/providers", headers=hb).json()
    gem_b = next(p for p in provs_b if p["provider_type"] == "gemini")
    assert gem_b["has_api_key"] is False


def test_dashboard_comparison_experiment_compare_and_reports(client):
    h = _auth_headers(client, "admin@aiverse.lab", "AIVerse!2026")
    ov = client.get("/api/v1/dashboard/overview", headers=h)
    assert ov.status_code == 200 and ov.json()["kpis"]["total_experiments"] >= 1

    models = client.get("/api/v1/models", headers=h).json()
    res = client.post(
        "/api/v1/compare",
        json={
            "prompt": "Why separate ground-truth accuracy from automated judges?",
            "reference_answer": "Automated judges have bias; ground-truth uses validated references.",
            "model_ids": [models[0]["id"], models[1]["id"]],
            "allow_demo_fallback": True,
        },
        headers=h,
    )
    assert res.status_code == 200 and res.json()["is_demo"] is True
    sid = res.json()["id"]
    assert client.get(f"/api/v1/compare/{sid}/export?fmt=csv", headers=h).status_code == 200
    assert client.get(f"/api/v1/compare/{sid}/export?fmt=json", headers=h).status_code == 200

    # Experiment execute, reproduce & compare-runs
    ds = client.get("/api/v1/datasets", headers=h).json()
    exp = client.post(
        "/api/v1/experiments",
        json={"name": "IT Eval", "experiment_type": "regression", "benchmark_name": "IT", "dataset_id": ds[0]["id"], "regression_threshold": 0.4},
        headers=h,
    ).json()
    r1 = client.post(f"/api/v1/experiments/{exp['id']}/run", json={"model_ids": [models[0]["id"]], "version_tag": "v1", "allow_demo_fallback": True}, headers=h).json()["runs"][0]
    r2 = client.post(f"/api/v1/experiments/runs/{r1['id']}/reproduce?allow_demo_fallback=true", headers=h).json()
    assert r2["hash_match"] is True

    cmp_runs = client.get(f"/api/v1/experiments/compare-runs?run_a={r1['id']}&run_b={r2['run']['id']}", headers=h)
    assert cmp_runs.status_code == 200 and "deltas" in cmp_runs.json()

    # PDF report download with auth header
    rep = client.post("/api/v1/reports", json={"title": "Auth Verified Report"}, headers=h).json()
    pdf = client.get(f"/api/v1/reports/{rep['id']}/download", headers=h)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


def test_rag_hallucination_frameworks_and_judge(client):
    h = _auth_headers(client, "admin@aiverse.lab", "AIVerse!2026")
    hal = client.post(
        "/api/v1/evaluations/hallucination/analyze",
        json={
            "model_name": "TestModel",
            "reference_document": "FastAPI is built on Starlette and Pydantic and supports async endpoints.",
            "model_response": "FastAPI is not built on Starlette and Pydantic. It launched in 1984 with 42 cores.",
        },
        headers=h,
    )
    assert hal.status_code == 201 and hal.json()["flagged_claims"] >= 1

    # Native RAGAS/DeepEval report honest status (unavailable if optional ML pkg missing)
    fw = client.post(
        "/api/v1/evaluations/frameworks",
        json={"prompt": "What is RAG?", "model_response": "Retrieval augmented generation.", "context": "RAG retrieves context."},
        headers=h,
    )
    assert fw.status_code == 200 and fw.json()["ragas"]["status"] in {"unavailable", "completed", "error"}

    # RAG retrieval-only works with zero LLM keys
    up = client.post(
        "/api/v1/rag/documents/upload",
        data={"chunk_size": "250", "chunk_overlap": "40", "embedding_model": "tfidf-char-word"},
        files={"file": ("notes.txt", io.BytesIO(b"RAG combines vector retrieval with grounded generation. Chunk size trades precision for context coverage."), "text/plain")},
        headers=h,
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]
    q = client.post(
        "/api/v1/rag/query",
        json={"document_ids": [doc_id], "query": "How does chunk size affect RAG?", "top_k": 2, "model_id": None, "expected_keywords": ["chunk", "precision"]},
        headers=h,
    )
    assert q.status_code == 200 and q.json()["retrieval_metrics"]["recall_at_k"] == 1.0
