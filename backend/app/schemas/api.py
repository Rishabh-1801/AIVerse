from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth & Users ---
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    organization_name: Optional[str] = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(ORMBase):
    id: str
    email: str
    full_name: str
    role: str
    organization_id: Optional[str] = None
    organization_name: Optional[str] = None
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Providers & Models ---
class ProviderUpdateRequest(BaseModel):
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    is_enabled: Optional[bool] = None
    clear_api_key: bool = False


class ModelCreateRequest(BaseModel):
    provider_id: str
    model_id: str = Field(min_length=1, max_length=120)
    display_name: str = Field(min_length=1, max_length=120)
    version: str = "latest"
    family: str = "General"
    context_window: int = Field(default=128000, ge=1024)
    input_cost_per_1m: float = Field(default=0.0, ge=0.0)
    output_cost_per_1m: float = Field(default=0.0, ge=0.0)
    best_for: str = "General evaluation"


class ModelPricingUpdate(BaseModel):
    input_cost_per_1m: Optional[float] = Field(default=None, ge=0.0)
    output_cost_per_1m: Optional[float] = Field(default=None, ge=0.0)
    is_enabled: Optional[bool] = None
    best_for: Optional[str] = None
    version: Optional[str] = None


class ProviderOut(ORMBase):
    id: str
    name: str
    provider_type: str
    base_url: Optional[str] = None
    is_enabled: bool
    has_api_key: bool
    api_key_masked: str
    env_key_configured: bool
    availability: str  # live | missing_key | demo_ready
    model_count: int
    updated_at: datetime


class AIModelOut(ORMBase):
    id: str
    provider_id: str
    provider_name: str
    provider_type: str
    model_id: str
    display_name: str
    version: str
    family: str
    context_window: int
    input_cost_per_1m: float
    output_cost_per_1m: float
    best_for: str
    is_enabled: bool
    is_demo_only: bool
    availability: str  # live | demo_fallback | missing_key


# --- Comparison Lab ---
class CompareRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    system_prompt: str = ""
    reference_answer: Optional[str] = None
    model_ids: list[str] = Field(min_length=1, max_length=8)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=512, ge=32, le=4096)
    allow_demo_fallback: bool = False


# --- Datasets ---
class DatasetItem(BaseModel):
    prompt: str
    reference_answer: Optional[str] = None
    context: Optional[str] = None
    expected_label: Optional[str] = None
    tags: list[str] = Field(default_factory=list)


class DatasetCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    category: str = "QA"
    version: str = "v1.0.0"
    items: list[DatasetItem] = Field(default_factory=list)


class DatasetVersionCreateRequest(BaseModel):
    version: str = Field(min_length=1, max_length=40)
    changelog: str = ""
    items: list[DatasetItem] = Field(min_length=1)


# --- Prompts ---
class PromptTemplateCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    category: str = "general"
    version: str = "v1.0"
    system_prompt: str = ""
    user_template: str = Field(min_length=1)
    notes: str = ""


class PromptVersionCreateRequest(BaseModel):
    version: str = Field(min_length=1, max_length=40)
    system_prompt: str = ""
    user_template: str = Field(min_length=1)
    notes: str = ""


# --- Experiments ---
class ExperimentCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    objective: str = ""
    experiment_type: str = "eval"  # eval | perf | rag | regression
    benchmark_name: str = "Custom Suite"
    dataset_id: Optional[str] = None
    dataset_version_id: Optional[str] = None
    prompt_version_id: Optional[str] = None
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=512, ge=32, le=4096)
    regression_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
    evaluator_mode: str = "hybrid"  # ground_truth | automated_heuristic | hybrid


class ExperimentRunRequest(BaseModel):
    model_ids: list[str] = Field(min_length=1, max_length=8)
    version_tag: str = "v1"
    temperature: Optional[float] = Field(default=None, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(default=None, ge=32, le=4096)
    allow_demo_fallback: bool = False


# --- Standalone Evaluation ---
class EvaluateSingleRequest(BaseModel):
    prompt: str = Field(min_length=1)
    model_response: str = Field(min_length=1)
    reference_answer: Optional[str] = None
    context: Optional[str] = None
    model_name: str = "Manual Evaluation"


# --- Hallucination Lab ---
class HallucinationCheckRequest(BaseModel):
    model_name: str = "Manual Input"
    prompt: str = ""
    reference_document: str = Field(min_length=10)
    model_response: str = Field(min_length=3)
    threshold: float = Field(default=0.35, ge=0.05, le=0.95)


# --- RAG Lab ---
class RAGQueryRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1)
    query: str = Field(min_length=2)
    top_k: int = Field(default=4, ge=1, le=12)
    model_id: Optional[str] = None
    allow_demo_fallback: bool = False
    expected_keywords: list[str] = Field(default_factory=list)


class RAGCompareConfigsRequest(BaseModel):
    document_id: str
    query: str = Field(min_length=2)
    chunk_sizes: list[int] = Field(default_factory=lambda: [250, 500, 900])
    top_k_values: list[int] = Field(default_factory=lambda: [2, 4])
    embedding_model: str = "tfidf-char-word"
    expected_keywords: list[str] = Field(default_factory=list)


# --- Feedback ---
class FeedbackCreateRequest(BaseModel):
    evaluation_result_id: Optional[str] = None
    run_id: Optional[str] = None
    human_score: float = Field(ge=1.0, le=5.0)
    verdict: str = "approved"  # approved | needs_review | hallucinated | incorrect
    notes: str = ""


# --- Reports ---
class ReportCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    experiment_id: Optional[str] = None
    objective: str = ""
    methodology: str = ""
    limitations: str = ""
    conclusions: str = ""


# --- Benchmarks / Recommender ---
class RecommendationWeights(BaseModel):
    accuracy: float = Field(default=0.40, ge=0.0, le=1.0)
    hallucination_safety: float = Field(default=0.25, ge=0.0, le=1.0)
    latency: float = Field(default=0.20, ge=0.0, le=1.0)
    cost: float = Field(default=0.15, ge=0.0, le=1.0)
