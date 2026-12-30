export interface User {
  id: string;
  email: string;
  full_name: string;
  role: "admin" | "researcher" | "viewer";
  organization_id?: string | null;
  organization_name?: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Provider {
  id: string;
  name: string;
  provider_type: string;
  base_url?: string | null;
  is_enabled: boolean;
  has_api_key: boolean;
  api_key_masked: string;
  env_key_configured: boolean;
  availability: "live" | "missing_key" | "demo_ready";
  model_count: number;
  updated_at: string;
}

export interface AIModel {
  id: string;
  provider_id: string;
  provider_name: string;
  provider_type: string;
  model_id: string;
  display_name: string;
  version: string;
  family: string;
  context_window: number;
  input_cost_per_1m: number;
  output_cost_per_1m: number;
  best_for: string;
  is_enabled: boolean;
  is_demo_only: boolean;
  availability: "live" | "demo_fallback" | "missing_key";
}

export interface SeriesHistoryPoint {
  run_id: string;
  run_number: number;
  version_tag: string;
  value: number;
  hallucination_rate: number;
  latency_ms?: number | null;
  cost_usd: number;
  created_at: string;
  is_demo: boolean;
}

export interface DashboardSeriesRow {
  id: string;
  experiment_id: string;
  experiment_name: string;
  experiment_type: string;
  benchmark: string;
  model_id: string;
  model_name: string;
  provider_name: string;
  metric_name: string;
  metric_unit: string;
  latest_run_id: string;
  latest_value: number;
  delta_value: number | null;
  mean_value: number;
  min_value: number;
  max_value: number;
  spread: number;
  std_dev: number;
  runs_count: number;
  avg_latency_ms?: number | null;
  hallucination_rate: number;
  estimated_cost_usd: number;
  last_run_at: string;
  scoring_method: string;
  execution_mode: string;
  is_demo: boolean;
  history: SeriesHistoryPoint[];
}

export interface DashboardOverview {
  kpis: {
    total_experiments: number;
    total_runs: number;
    live_runs: number;
    models_evaluated: number;
    avg_accuracy: number | null;
    hallucination_rate: number | null;
    avg_latency_ms: number | null;
    total_tokens: number;
    estimated_cost_usd: number;
    datasets_count: number;
    rag_documents_count: number;
    hallucination_checks_count: number;
    reports_count: number;
    latest_run_at: string | null;
  };
  contains_demo_data: boolean;
  live_providers_configured: number;
  recent_change: {
    experiment_id: string;
    experiment_name: string;
    benchmark: string;
    model_name: string;
    latest_pct: number;
    delta_pp: number;
    run_id: string;
    is_demo: boolean;
  } | null;
  series: DashboardSeriesRow[];
  activities: Array<{
    id: string;
    action: string;
    resource_type: string;
    user_email: string;
    details: Record<string, unknown>;
    created_at: string;
  }>;
}

export interface ComparisonResult {
  model_db_id: string;
  model_id: string;
  display_name: string;
  provider_name: string;
  provider_type: string;
  status: "success" | "error";
  response_text: string;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  estimated_cost_usd: number;
  execution_mode: string;
  is_demo: boolean;
  error?: string | null;
  metrics?: {
    scoring_method: string;
    correctness: number | null;
    precision: number | null;
    recall: number | null;
    f1_score: number | null;
    semantic_similarity: number | null;
    faithfulness: number | null;
    completeness: number | null;
    safety_score: number | null;
    hallucination_score: number | null;
    hallucination_flagged: boolean;
    details?: Record<string, unknown>;
  } | null;
}

export interface ExperimentRun {
  id: string;
  experiment_id: string;
  model_id: string;
  model_name: string;
  provider_name: string;
  run_number: number;
  version_tag: string;
  status: string;
  repro_hash: string;
  execution_mode: string;
  scoring_method: string;
  accuracy: number | null;
  precision: number | null;
  recall: number | null;
  f1_score: number | null;
  semantic_similarity: number | null;
  faithfulness: number | null;
  hallucination_rate: number | null;
  avg_latency_ms: number | null;
  p95_latency_ms: number | null;
  throughput_rps: number | null;
  total_input_tokens: number;
  total_output_tokens: number;
  estimated_cost_usd: number;
  is_demo: boolean;
  is_regression_pass: boolean | null;
  error_message?: string | null;
  created_at: string;
}

export interface Experiment {
  id: string;
  name: string;
  objective: string;
  experiment_type: string;
  benchmark_name: string;
  dataset_id?: string | null;
  dataset_name?: string | null;
  dataset_version?: string | null;
  config: Record<string, unknown>;
  is_demo: boolean;
  runs_count: number;
  latest_run: ExperimentRun | null;
  runs: ExperimentRun[];
  created_at: string;
  updated_at: string;
}

export interface BenchmarkModel {
  model_db_id: string;
  model_id: string;
  model_name: string;
  version: string;
  provider_name: string;
  provider_type: string;
  best_for: string;
  runs_count: number;
  accuracy: number | null;
  precision: number | null;
  recall: number | null;
  f1_score: number | null;
  faithfulness: number | null;
  hallucination_rate: number | null;
  avg_latency_ms: number | null;
  throughput_rps: number | null;
  total_tokens: number;
  avg_cost_usd: number;
  total_cost_usd: number;
  input_cost_per_1m: number;
  output_cost_per_1m: number;
  drift_delta_pp: number | null;
  drift_status: "stable" | "improving" | "degrading";
  is_demo: boolean;
  regression_pass_rate: number | null;
  composite_score?: number;
  recommended?: boolean;
  rank?: number;
}
