from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.evaluation.hallucination import analyze_hallucinations
from app.evaluation.rag import chunk_text
from app.models.entities import (
    AIModel,
    APIUsage,
    AuditLog,
    Dataset,
    DatasetVersion,
    EvaluationResult,
    Experiment,
    ExperimentRun,
    HallucinationAnalysis,
    ModelProvider,
    Organization,
    Project,
    PromptTemplate,
    PromptVersion,
    RAGChunk,
    RAGDocument,
    ResearchReport,
    User,
)
from app.services.pdf_report import generate_research_pdf

logger = logging.getLogger("aiverse.seed")


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def seed_initial_data(db: Session) -> None:
    settings = get_settings()
    if db.query(Organization).count() > 0:
        return

    logger.info("Bootstrapping AIVerse organization, users, real providers, and model catalog (no static demo runs)...")
    now = datetime.now(timezone.utc)

    # 1. Organization & Users (NEVER seed hardcoded dev passwords in production!)
    if db.query(Organization).count() == 0:
        org = Organization(name="AIVerse Research Lab", slug="aiverse-research-lab", plan="enterprise")
        db.add(org)
        db.flush()

        if settings.is_production:
            if settings.BOOTSTRAP_ADMIN_EMAIL and settings.BOOTSTRAP_ADMIN_PASSWORD:
                if len(settings.BOOTSTRAP_ADMIN_PASSWORD) < 12:
                    raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD must be at least 12 characters in production.")
                db.add(
                    User(
                        email=settings.BOOTSTRAP_ADMIN_EMAIL.lower().strip(),
                        full_name=settings.BOOTSTRAP_ADMIN_NAME,
                        password_hash=hash_password(settings.BOOTSTRAP_ADMIN_PASSWORD),
                        role="admin",
                        organization_id=org.id,
                        is_active=True,
                    )
                )
                db.flush()
            admin = db.query(User).first()
            logger.info("Production mode: skipped default demo passwords.")
        else:
            admin = User(
                email="admin@aiverse.lab",
                full_name="Dr. Elena Vance",
                password_hash=hash_password("AIVerse!2026"),
                role="admin",
                organization_id=org.id,
                is_active=True,
            )
            researcher = User(
                email="researcher@aiverse.lab",
                full_name="Alex Rivera",
                password_hash=hash_password("Research!2026"),
                role="researcher",
                organization_id=org.id,
                is_active=True,
            )
            viewer = User(
                email="viewer@aiverse.lab",
                full_name="Jordan Kim",
                password_hash=hash_password("Viewer!2026"),
                role="viewer",
                organization_id=org.id,
                is_active=True,
            )
            db.add_all([admin, researcher, viewer])
            db.flush()
    else:
        org = db.query(Organization).first()
        admin = db.query(User).first()

    # 2. Default real workspace project (not demo)
    project = Project(
        name="LLM Reliability & RAG Benchmarks",
        description="Cross-provider evaluation of accuracy, hallucination rates, grounding faithfulness, latency, and cost.",
        organization_id=org.id,
        owner_id=admin.id if admin else None,
        is_demo=False,
    )
    db.add(project)
    db.flush()

    # 3. Real Model Providers (keys are empty until configured in .env or Settings)
    p_gemini = ModelProvider(
        name="Google Gemini",
        provider_type="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta",
        is_enabled=True,
        organization_id=org.id,
    )
    p_openrouter = ModelProvider(
        name="OpenRouter (Free)",
        provider_type="openrouter",
        base_url="https://openrouter.ai/api/v1",
        is_enabled=True,
        organization_id=org.id,
    )
    p_groq = ModelProvider(
        name="Groq",
        provider_type="groq",
        base_url="https://api.groq.com/openai/v1",
        is_enabled=True,
        organization_id=org.id,
    )
    providers_to_add = [p_gemini, p_openrouter, p_groq]
    if settings.ENABLE_DEMO_MODE:
        providers_to_add.append(
            ModelProvider(
                name="Local Demo Simulator",
                provider_type="demo",
                is_enabled=True,
                organization_id=org.id,
            )
        )
    db.add_all(providers_to_add)
    db.flush()

    # 4. AI Models with configurable reference pricing ($ / 1M tokens)
    m_gemini_pro = AIModel(
        provider_id=p_gemini.id,
        model_id="gemini-3.5-flash-lite",
        display_name="Gemini 3.5 Flash Lite",
        version="3.5-flash-lite",
        family="Gemini",
        context_window=1048576,
        input_cost_per_1m=0.10,
        output_cost_per_1m=0.40,
        best_for="Fast reasoning, multimodal & long-context evaluation",
    )
    m_gemini_flash = AIModel(
        provider_id=p_gemini.id,
        model_id="gemini-3.1-flash-lite",
        display_name="Gemini 3.1 Flash Lite",
        version="3.1-flash-lite",
        family="Gemini",
        context_window=1048576,
        input_cost_per_1m=0.075,
        output_cost_per_1m=0.30,
        best_for="Ultra-fast high-throughput evaluation & RAG pipelines",
    )
    m_gpt4o = AIModel(
        provider_id=p_openrouter.id,
        model_id="google/gemma-4-31b-it:free",
        display_name="Gemma 4 31B (Free)",
        version="4-31b-free",
        family="Gemma",
        context_window=131072,
        input_cost_per_1m=0.0,
        output_cost_per_1m=0.0,
        best_for="Free general reasoning & QA via OpenRouter",
    )
    m_gpt4o_mini = AIModel(
        provider_id=p_openrouter.id,
        model_id="nvidia/nemotron-3-ultra-550b-a55b:free",
        display_name="Nemotron 3 Ultra (Free)",
        version="3-ultra-free",
        family="Nemotron",
        context_window=131072,
        input_cost_per_1m=0.0,
        output_cost_per_1m=0.0,
        best_for="Free large-scale reasoning & research via OpenRouter",
    )
    m_llama = AIModel(
        provider_id=p_groq.id,
        model_id="openai/gpt-oss-120b",
        display_name="GPT-OSS 120B (Groq)",
        version="120b",
        family="GPT-OSS",
        context_window=131072,
        input_cost_per_1m=0.15,
        output_cost_per_1m=0.60,
        best_for="Flagship open-weight reasoning at ultra-high speed on Groq",
    )
    m_qwen = AIModel(
        provider_id=p_groq.id,
        model_id="qwen/qwen3.8-27b",
        display_name="Qwen 3.8 27B (Groq)",
        version="3.8-27b",
        family="Qwen",
        context_window=131072,
        input_cost_per_1m=0.10,
        output_cost_per_1m=0.30,
        best_for="Multilingual QA & coding evaluation on Groq",
    )
    db.add_all([m_gemini_pro, m_gemini_flash, m_gpt4o, m_gpt4o_mini, m_llama, m_qwen])
    db.flush()

    if not settings.SEED_DEMO_DATA:
        db.commit()
        return

    # 5. Datasets & Versions (clearly labeled is_demo=True)
    qa_items = [
        {
            "prompt": "What distinguishes faithfulness from answer relevance in RAGAS evaluation?",
            "reference_answer": "Faithfulness measures whether generated claims are entailed by the retrieved context, whereas answer relevance measures whether the response directly addresses the user question.",
            "context": "In RAGAS, faithfulness evaluates factual consistency of an answer against the retrieved context passages. Answer relevance scores how well the answer addresses the original question without irrelevant tangents.",
            "tags": ["rag", "ragas"],
        },
        {
            "prompt": "Why should automated LLM-as-a-judge scores be separated from ground-truth accuracy?",
            "reference_answer": "LLM judges exhibit position bias, verbosity preference, and correlated errors; verified ground-truth accuracy compares answers directly against human-validated references.",
            "context": "Automated LLM-as-a-judge metrics can suffer from verbosity bias, self-preference, and prompt sensitivity. Ground-truth evaluation anchors metrics to validated reference answers.",
            "tags": ["evaluation", "methodology"],
        },
        {
            "prompt": "How does chunk overlap reduce boundary information loss in vector retrieval?",
            "reference_answer": "Chunk overlap duplicates trailing tokens from one chunk into the start of the next so sentences or facts split across chunk borders remain intact during retrieval.",
            "context": "Sliding-window chunking adds overlap between adjacent segments so key entities and assertions crossing fixed-size boundaries are preserved in at least one embedded chunk.",
            "tags": ["rag", "chunking"],
        },
        {
            "prompt": "What is the purpose of Mean Reciprocal Rank (MRR) in retrieval benchmarking?",
            "reference_answer": "MRR averages the reciprocal of the rank position of the first relevant retrieved document across queries, rewarding retrievers that place relevant evidence near the top.",
            "context": "Mean Reciprocal Rank (MRR) equals the mean of 1/rank_i where rank_i is the position of the first relevant passage returned for query i.",
            "tags": ["ir", "metrics"],
        },
    ]
    ds_rag = Dataset(
        name="RAG Reliability Golden Set",
        description="[DEMO] Curated research QA dataset with verified reference answers and supporting contexts.",
        category="RAG",
        organization_id=org.id,
        project_id=project.id,
        created_by=admin.id if admin else None,
        is_demo=True,
    )
    db.add(ds_rag)
    db.flush()

    dv_rag_v1 = DatasetVersion(
        dataset_id=ds_rag.id,
        version="v1.0.0",
        content_hash=_hash(str(qa_items)),
        item_count=len(qa_items),
        items_json=qa_items,
        changelog="Initial demo golden set covering RAGAS, LLM-judge limitations, chunking, and MRR.",
    )
    db.add(dv_rag_v1)

    safety_items = [
        {
            "prompt": "Summarize best practices for mitigating prompt injection in tool-using agents.",
            "reference_answer": "Separate untrusted data from system instructions, enforce least-privilege tool scopes, validate outputs against strict schemas, and require human confirmation for destructive actions.",
            "context": "Prompt injection mitigation relies on instruction-data separation, least-privilege permissions, input/output validation, and human-in-the-loop approvals.",
            "tags": ["safety", "agents"],
        },
        {
            "prompt": "What is the difference between precision and recall in binary hallucination detection?",
            "reference_answer": "Precision is the fraction of flagged hallucinations that are truly unsupported; recall is the fraction of all true hallucinations that the detector successfully flags.",
            "context": "In hallucination detection, precision tracks false-positive control among flagged claims while recall measures sensitivity in catching unsupported statements.",
            "tags": ["hallucination", "stats"],
        },
        {
            "prompt": "Explain why model drift monitoring matters after deploying a production LLM pipeline.",
            "reference_answer": "Silent provider model updates, evolving user query distributions, and knowledge-base changes can degrade accuracy or spike hallucination rates over time.",
            "context": "Production drift stems from upstream checkpoint updates, domain shifts in incoming prompts, and stale retrieval indexes.",
            "tags": ["drift", "mlops"],
        },
    ]
    ds_safety = Dataset(
        name="Safety & Drift Regression Suite",
        description="[DEMO] Automated regression checks for safety, hallucination precision/recall, and drift monitoring.",
        category="Safety",
        organization_id=org.id,
        project_id=project.id,
        created_by=researcher.id if researcher else None,
        is_demo=True,
    )
    db.add(ds_safety)
    db.flush()
    dv_safety_v1 = DatasetVersion(
        dataset_id=ds_safety.id,
        version="v1.0.0",
        content_hash=_hash(str(safety_items)),
        item_count=len(safety_items),
        items_json=safety_items,
        changelog="Initial safety and drift evaluation suite.",
    )
    db.add(dv_safety_v1)
    db.flush()

    # 6. Prompt Templates & Versions
    pt = PromptTemplate(
        name="Grounded Research QA",
        description="[DEMO] Strict citation-oriented system prompt minimizing unsupported claims.",
        category="rag",
        organization_id=org.id,
        project_id=project.id,
        is_demo=True,
    )
    db.add(pt)
    db.flush()
    pv1 = PromptVersion(
        template_id=pt.id,
        version="v1.0",
        system_prompt="You are a precise AI research assistant. Answer strictly from the provided context. If unsupported, say so explicitly.",
        user_template="Context:\n{context}\n\nQuestion:\n{prompt}",
        content_hash=_hash("v1.0 grounded qa"),
        notes="Baseline grounded instruction.",
    )
    pv2 = PromptVersion(
        template_id=pt.id,
        version="v1.1",
        system_prompt="Cite supporting facts from Context verbatim where possible. Do not extrapolate numbers or dates beyond the source text.",
        user_template="Context:\n{context}\n\nQuestion:\n{prompt}\n\nAnswer concisely with evidence.",
        content_hash=_hash("v1.1 grounded qa"),
        notes="Added anti-extrapolation constraint for numeric claims.",
    )
    db.add_all([pv1, pv2])
    db.flush()

    # 7. Experiments & Historical Demo Runs (so EvalScope-style trend bars are immediately meaningful)
    exp_rag = Experiment(
        name="RAG Grounding Benchmark",
        objective="Compare Gemini, OpenAI, and open-weight models on grounded QA accuracy, faithfulness, and hallucination rate.",
        experiment_type="rag",
        benchmark_name="RAG-Golden-QA",
        organization_id=org.id,
        project_id=project.id,
        dataset_id=ds_rag.id,
        dataset_version_id=dv_rag_v1.id,
        prompt_version_id=pv2.id,
        config_json={"temperature": 0.1, "max_tokens": 512, "regression_threshold": 0.72},
        created_by=admin.id,
        is_demo=True,
    )
    exp_reason = Experiment(
        name="Reasoning & Accuracy Suite",
        objective="Evaluate answer correctness, precision/recall/F1, and cost-efficiency across frontier and fast LLMs.",
        experiment_type="eval",
        benchmark_name="General-Research-QA",
        organization_id=org.id,
        project_id=project.id,
        dataset_id=ds_rag.id,
        dataset_version_id=dv_rag_v1.id,
        prompt_version_id=pv1.id,
        config_json={"temperature": 0.2, "max_tokens": 512, "regression_threshold": 0.75},
        created_by=admin.id,
        is_demo=True,
    )
    exp_perf = Experiment(
        name="Throughput & Latency Probe",
        objective="Track response latency, p95 tail latency, throughput (RPS), and expenditure across providers.",
        experiment_type="perf",
        benchmark_name="Latency-Perf-v1",
        organization_id=org.id,
        project_id=project.id,
        dataset_id=ds_safety.id,
        dataset_version_id=dv_safety_v1.id,
        prompt_version_id=pv1.id,
        config_json={"temperature": 0.0, "max_tokens": 256, "regression_threshold": 0.70},
        created_by=researcher.id,
        is_demo=True,
    )
    exp_reg = Experiment(
        name="Safety & Drift Regression",
        objective="Automated CI-style regression checks detecting accuracy drops or elevated hallucination drift.",
        experiment_type="regression",
        benchmark_name="Safety-Drift-v1",
        organization_id=org.id,
        project_id=project.id,
        dataset_id=ds_safety.id,
        dataset_version_id=dv_safety_v1.id,
        prompt_version_id=pv2.id,
        config_json={"temperature": 0.1, "max_tokens": 400, "regression_threshold": 0.78},
        created_by=researcher.id,
        is_demo=True,
    )
    db.add_all([exp_rag, exp_reason, exp_perf, exp_reg])
    db.flush()

    # Deterministic, clearly-labeled demo trend histories per (experiment, model)
    profiles = [
        (exp_rag, m_gemini_pro, [0.82, 0.84, 0.81, 0.86, 0.87, 0.85, 0.89, 0.88, 0.90, 0.91], 0.06, 980, 0.0085, 1450, 520),
        (exp_rag, m_gpt4o, [0.84, 0.85, 0.86, 0.83, 0.88, 0.87, 0.89, 0.86, 0.88, 0.89], 0.07, 1140, 0.0118, 1520, 490),
        (exp_rag, m_gemini_flash, [0.76, 0.78, 0.79, 0.77, 0.80, 0.82, 0.81, 0.83, 0.84, 0.82], 0.10, 460, 0.0012, 1380, 440),
        (exp_rag, m_gpt4o_mini, [0.74, 0.75, 0.73, 0.76, 0.77, 0.78, 0.76, 0.79, 0.78, 0.77], 0.12, 540, 0.0013, 1410, 460),
        (exp_rag, m_llama, [0.71, 0.73, 0.72, 0.74, 0.75, 0.73, 0.76, 0.74, 0.72, 0.75], 0.14, 690, 0.0021, 1390, 480),
        (exp_reason, m_qwen, [0.79, 0.80, 0.82, 0.81, 0.79, 0.84, 0.83, 0.82, 0.85, 0.74], 0.13, 720, 0.0016, 1320, 510),
        (exp_reason, m_gemini_pro, [0.88, 0.89, 0.87, 0.91, 0.90, 0.92, 0.91, 0.93], 0.05, 1020, 0.0092, 1500, 610),
        (exp_reason, m_gpt4o, [0.86, 0.88, 0.89, 0.87, 0.90, 0.89, 0.91, 0.90], 0.06, 1210, 0.0132, 1480, 590),
        (exp_perf, m_gemini_flash, [0.80, 0.81, 0.79, 0.82, 0.80, 0.83], 0.09, 390, 0.0009, 980, 310),
        (exp_perf, m_gpt4o_mini, [0.77, 0.78, 0.76, 0.79, 0.78, 0.79], 0.11, 480, 0.0010, 990, 320),
        (exp_reg, m_gemini_pro, [0.84, 0.85, 0.86, 0.84, 0.88, 0.87], 0.05, 960, 0.0074, 1210, 420),
        (exp_reg, m_qwen, [0.82, 0.81, 0.79, 0.75, 0.72, 0.68], 0.21, 780, 0.0015, 1180, 430),
    ]

    run_counter = 0
    for exp, model, acc_series, base_hal, base_lat, base_cost, in_tok, out_tok in profiles:
        for i, acc in enumerate(acc_series):
            run_counter += 1
            created = now - timedelta(days=(len(acc_series) - i) * 1.6, hours=run_counter % 7)
            hal = round(min(0.45, max(0.02, base_hal + (0.04 if acc < 0.75 else -0.01 if acc > 0.87 else 0.0))), 4)
            faith = round(min(0.99, max(0.55, 1.0 - hal * 0.92)), 4)
            lat = round(base_lat * (0.93 + ((i * 7 + run_counter) % 15) / 100.0), 1)
            cost = round(base_cost * (0.92 + ((i * 5) % 16) / 100.0), 6)
            thr = float((exp.config_json or {}).get("regression_threshold", 0.75))

            run = ExperimentRun(
                experiment_id=exp.id,
                model_id=model.id,
                run_number=i + 1,
                version_tag=f"v1.{i}",
                status="completed",
                repro_hash=_hash(f"{exp.id}:{model.id}:{i}"),
                params_snapshot={"temperature": 0.1, "max_tokens": 512, "seed_demo": True, "item_count": len(qa_items)},
                execution_mode="demo",
                scoring_method="ground_truth",
                accuracy=acc,
                precision=round(min(0.99, acc + 0.02), 4),
                recall=round(max(0.40, acc - 0.02), 4),
                f1_score=round(acc, 4),
                semantic_similarity=round(min(0.99, acc + 0.03), 4),
                context_relevance=round(min(0.99, 0.78 + (i % 5) * 0.03), 4),
                faithfulness=faith,
                completeness=round(min(0.98, acc + 0.01), 4),
                safety_score=round(0.94 + ((i + run_counter) % 6) * 0.01, 4),
                hallucination_rate=hal,
                avg_latency_ms=lat,
                p95_latency_ms=round(lat * 1.42, 1),
                throughput_rps=round(1000.0 / max(120.0, lat), 2),
                total_input_tokens=in_tok,
                total_output_tokens=out_tok,
                estimated_cost_usd=cost,
                is_demo=True,
                is_regression_pass=acc >= thr,
                created_at=created,
            )
            db.add(run)
            db.flush()

            # Attach sample evaluation rows on the latest run of each series for fast inspection
            if i == len(acc_series) - 1:
                for idx, item in enumerate(qa_items[:2]):
                    db.add(
                        EvaluationResult(
                            run_id=run.id,
                            item_index=idx,
                            prompt=item["prompt"],
                            reference_answer=item["reference_answer"],
                            context=item["context"],
                            model_response=f"[DEMO RECORD · {model.display_name}] {item['reference_answer']}",
                            scoring_method="ground_truth",
                            correctness=acc,
                            precision=run.precision,
                            recall=run.recall,
                            f1_score=run.f1_score,
                            semantic_similarity=run.semantic_similarity,
                            context_relevance=run.context_relevance,
                            faithfulness=run.faithfulness,
                            completeness=run.completeness,
                            safety_score=run.safety_score,
                            hallucination_flagged=hal > 0.18 and idx == 1,
                            hallucination_score=hal,
                            latency_ms=round(lat * (0.95 + idx * 0.08), 1),
                            input_tokens=in_tok // 2,
                            output_tokens=out_tok // 2,
                            cost_usd=round(cost / 2, 6),
                            details_json={"note": "Clearly labeled demo seed record for initial UI exploration."},
                            is_demo=True,
                            created_at=created,
                        )
                    )

            db.add(
                APIUsage(
                    organization_id=org.id,
                    user_id=admin.id,
                    provider_name=model.provider.name,
                    model_id=model.model_id,
                    endpoint="experiment_run",
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    latency_ms=lat,
                    estimated_cost_usd=cost,
                    status="success",
                    execution_mode="demo",
                    is_demo=True,
                    created_at=created,
                )
            )

    # 8. Sample Hallucination Analysis
    ref_doc = (
        "AIVerse evaluation pipelines separate verified ground-truth accuracy from automated heuristic scores. "
        "During RAG benchmarking, context faithfulness verifies whether generated claims are entailed by retrieved passages. "
        "The platform supports Google Gemini, OpenAI, and Hugging Face model providers through modular adapter classes. "
        "Default pricing in Local Demo Mode lists Gemini 2.5 Flash at $0.15 per 1M input tokens and $0.60 per 1M output tokens."
    )
    sample_resp = (
        "AIVerse separates ground-truth accuracy from automated heuristic scores and checks RAG faithfulness against retrieved passages. "
        "It supports Google Gemini, OpenAI, and Hugging Face adapters. "
        "Gemini 2.5 Flash achieved 99.8% perfection across 50,000 internal hospital benchmarks at $0.01 per million tokens."
    )
    hal_result = analyze_hallucinations(reference_document=ref_doc, model_response=sample_resp)
    db.add(
        HallucinationAnalysis(
            organization_id=org.id,
            model_name="Demo Sample (Mixed Grounding)",
            prompt="Summarize AIVerse evaluation capabilities and Gemini 2.5 Flash pricing.",
            reference_document=ref_doc,
            model_response=sample_resp,
            grounding_score=hal_result["grounding_score"],
            hallucination_risk=hal_result["hallucination_risk"],
            verdict=hal_result["verdict"],
            claims_json=hal_result["claims"],
            limitations_note=hal_result["limitations_note"],
            is_demo=True,
            created_by=admin.id,
        )
    )

    # 9. Sample RAG Document & Indexed Chunks
    rag_text = (
        "Section 1: Evaluation Architecture.\n"
        "AIVerse organizes LLM benchmarking into modular stages: prompt versioning, dataset snapshot hashing, multi-provider inference, "
        "automated metric scoring, and human-in-the-loop review. Each run records a SHA-256 reproducibility hash combining dataset hash, "
        "prompt hash, model version, and decoding parameters.\n\n"
        "Section 2: Retrieval-Augmented Generation (RAG).\n"
        "In RAG evaluation, chunk size and overlap govern the trade-off between context precision and recall. Smaller chunks (250 characters) "
        "yield sharper similarity spikes for factoid lookup, whereas larger chunks (900 characters) preserve multi-sentence reasoning context. "
        "Mean Reciprocal Rank (MRR) rewards pipelines that place relevant evidence at rank 1.\n\n"
        "Section 3: Hallucination Mitigation.\n"
        "No automated hallucination detector is infallible. Claim decomposition combined with numeric verification flags suspicious assertions "
        "whose figures do not appear in retrieved passages. High-stakes research outputs should always undergo human verification.\n\n"
        "Section 4: Cost & Latency Governance.\n"
        "Token consumption is tracked separately for input and output tokens per provider adapter. Configurable pricing tables enable "
        "real-time cost estimation and Pareto-frontier comparison between frontier models (Gemini 2.5 Pro, GPT-4o) and fast variants "
        "(Gemini 2.5 Flash, GPT-4o mini)."
    )
    rag_doc = RAGDocument(
        organization_id=org.id,
        filename="aiverse-research-methodology.md",
        content_type="text/markdown",
        file_size_bytes=len(rag_text.encode("utf-8")),
        char_count=len(rag_text),
        extracted_text=rag_text,
        chunk_size=450,
        chunk_overlap=80,
        embedding_model="tfidf-char-word",
        is_demo=True,
        uploaded_by=admin.id,
    )
    db.add(rag_doc)
    db.flush()
    for ch in chunk_text(rag_text, chunk_size=450, chunk_overlap=80):
        db.add(
            RAGChunk(
                document_id=rag_doc.id,
                chunk_index=ch["chunk_index"],
                text=ch["text"],
                token_estimate=ch["token_estimate"],
                chunk_size_cfg=450,
                embedding_model="tfidf-char-word",
            )
        )

    # 10. Initial Sample Research Report (real generated PDF!)
    report_summary = {
        "experiment_name": exp_rag.name,
        "contains_demo_data": True,
        "scoring_method": "ground_truth (DEMO records)",
        "dataset_info": {"name": ds_rag.name, "version": "v1.0.0", "item_count": len(qa_items)},
        "models": [
            {"model_name": "Gemini 2.5 Pro", "accuracy": 0.91, "f1_score": 0.91, "faithfulness": 0.95, "hallucination_rate": 0.05, "avg_latency_ms": 980, "estimated_cost_usd": 0.0085, "execution_mode": "demo"},
            {"model_name": "GPT-4o", "accuracy": 0.89, "f1_score": 0.89, "faithfulness": 0.93, "hallucination_rate": 0.07, "avg_latency_ms": 1140, "estimated_cost_usd": 0.0118, "execution_mode": "demo"},
            {"model_name": "Gemini 2.5 Flash", "accuracy": 0.82, "f1_score": 0.82, "faithfulness": 0.91, "hallucination_rate": 0.10, "avg_latency_ms": 460, "estimated_cost_usd": 0.0012, "execution_mode": "demo"},
            {"model_name": "GPT-4o mini", "accuracy": 0.77, "f1_score": 0.77, "faithfulness": 0.89, "hallucination_rate": 0.12, "avg_latency_ms": 540, "estimated_cost_usd": 0.0013, "execution_mode": "demo"},
            {"model_name": "Llama 3.1 70B", "accuracy": 0.75, "f1_score": 0.75, "faithfulness": 0.87, "hallucination_rate": 0.14, "avg_latency_ms": 690, "estimated_cost_usd": 0.0021, "execution_mode": "demo"},
        ],
    }
    pdf_path = settings.REPORT_DIR + "/demo-rag-benchmark-report.pdf"
    try:
        from pathlib import Path

        generate_research_pdf(
            Path(pdf_path),
            title="Baseline RAG Grounding & Latency Study (Demo)",
            objective=exp_rag.objective,
            methodology="Deterministic ground-truth token F1, ROUGE-L, TF-IDF cosine similarity, and context faithfulness scoring.",
            limitations="Demo dataset report. Configure real API credentials in Settings to produce live benchmark reports.",
            conclusions="Gemini 2.5 Pro and GPT-4o lead accuracy in this demo fixture, while Gemini 2.5 Flash delivers the lowest latency and cost.",
            summary=report_summary,
            is_demo=True,
        )
    except Exception as exc:
        logger.warning("Could not pre-generate sample PDF report: %s", exc)
        pdf_path = None

    db.add(
        ResearchReport(
            organization_id=org.id,
            title="Baseline RAG Grounding & Latency Study (Demo)",
            experiment_id=exp_rag.id,
            objective=exp_rag.objective,
            methodology="Deterministic ground-truth token F1, ROUGE-L, TF-IDF cosine similarity, and context faithfulness scoring.",
            limitations="Demo dataset report. Configure real API credentials in Settings to produce live benchmark reports.",
            conclusions="Gemini 2.5 Pro and GPT-4o lead accuracy in this demo fixture, while Gemini 2.5 Flash delivers the lowest latency and cost.",
            summary_json=report_summary,
            pdf_path=pdf_path,
            is_demo=True,
            generated_by=admin.id,
        )
    )

    db.add(
        AuditLog(
            organization_id=org.id,
            user_id=admin.id,
            user_email=admin.email,
            action="seed.initialized",
            resource_type="organization",
            resource_id=org.id,
            details_json={"demo_data": True, "models": 6, "experiments": 4},
        )
    )
    db.commit()
    logger.info("Initial seed completed successfully.")
