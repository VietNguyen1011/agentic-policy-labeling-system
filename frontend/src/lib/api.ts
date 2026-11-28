// Typed API client. Types come from the FastAPI OpenAPI schema (`npm run gen:api`).
import type { components } from "./api-types";

type S = components["schemas"];
export type AgentResult = S["AgentResult"];
export type EvidenceSpan = S["EvidenceSpan"];
export type SectionResult = S["SectionResult"];
export type TraceStep = S["TraceStep"];
export type PostingList = S["PostingList"];
export type PostingListItem = S["PostingListItem"];
export type PostingDetail = S["PostingDetail"];
export type LabelHistoryItem = S["LabelHistoryItem"];
export type PolicyVersionSummary = S["PolicyVersionSummary"];
export type PolicyVersionOut = S["PolicyVersionOut"];
export type PolicyDoc = S["PolicyDoc"];
export type PolicyDiff = S["PolicyDiff"];
export type PromptPreview = S["PromptPreview"];
export type RunOut = S["RunOut"];
export type DryRunReport = S["DryRunReport"];
export type PublishOut = S["PublishOut"];
export type Label = "VIOLATING" | "ALLOWED" | "NEEDS_REVIEW";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const BASE = `${API_URL}/api/v1`;

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public errors?: { loc: (string | number)[]; msg: string }[],
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!response.ok) {
    let body: { detail?: unknown; errors?: ApiError["errors"] } = {};
    try {
      body = await response.json();
    } catch {
      /* not JSON */
    }
    const detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? response.statusText);
    throw new ApiError(response.status, detail, body.errors);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export function query(params: Record<string, string | number | boolean | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export interface UiConfig {
  policy_id: string;
  default_model_profile: string;
  model_profiles: Record<string, { description: string; tier1: string | null; tier2: string | null }>;
  jaeger_ui_url: string | null;
}

export interface Stats {
  postings: number;
  labeled: number;
  by_label: Record<string, number>;
  by_section: Record<string, number>;
  stale: number;
  needs_review_queue: number;
  failed_labels: number;
  total_cost_usd: number;
  active_runs: number;
  active_policy_version: string | null;
}

export interface EvalRunRow {
  meta: { run_id: number; model_profile: string; models: string[]; policy_version: string | null; subset: boolean; status: string; finished_at: string | null };
  n: number;
  done: number;
  failed: number;
  precision: number;
  recall: number;
  f1: number;
  nr_rate: number;
  cost_per_1k_eval_mix: number;
  cost_per_1k_at_prevalence: number;
  latency: { agent_p50_ms: number | null; agent_p95_ms: number | null };
  escalation_rate: number | null;
}

export interface TreatmentMetrics {
  precision: number;
  recall: number;
  f1: number;
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  fpr: number;
  precision_at_prod_prevalence: number;
}

export interface EvalReport {
  meta: EvalRunRow["meta"] & { hardware?: string | null; concurrency?: number | null };
  n: number;
  n_fraud: number;
  n_legit: number;
  failed: number;
  pending: number;
  confusion_matrix: { fraud: Record<Label, number>; legit: Record<Label, number>; failed: { fraud: number; legit: number } };
  metrics: Record<"nr_positive" | "nr_negative" | "nr_excluded", TreatmentMetrics>;
  nr_rate: number;
  cost_per_1k_eval_mix: number;
  cost_per_1k_at_prevalence: number;
  latency: { agent_p50_ms: number | null; agent_p95_ms: number | null; e2e_p50_ms: number | null; e2e_p95_ms: number | null };
  tokens_per_second: number | null;
  tiers: { escalation_rate: number | null; tier1_tier2_agreement: number | null; escalation_reasons: Record<string, number> };
  evidence: { quotes_total: number; exact: number; normalized: number; fuzzy: number; dropped: number; downgraded_sections: number; match_sections: number };
  calibration: { bucket: string; n: number; agreement_with_gold: number | null; violating_n: number; violating_precision: number | null }[];
  gold_policy_gap: { count: number; baseline_flags: number; job_ids: string[] };
}

export interface BaselineReport {
  meta: { trained_on: string };
  metrics: TreatmentMetrics & { threshold: number; pr_auc: number };
}

export const api = {
  config: () => request<UiConfig>("/config"),
  stats: () => request<Stats>("/stats"),
  postings: (params: Record<string, string | number | boolean | undefined>) =>
    request<PostingList>(`/postings${query(params)}`),
  posting: (jobId: string, labelId?: number) =>
    request<PostingDetail>(`/postings/${encodeURIComponent(jobId)}${query({ label_id: labelId })}`),
  review: (labelId: number, body: { decision: "VIOLATING" | "ALLOWED"; sections: string[]; note?: string }) =>
    request<S["ReviewOut"]>(`/labels/${labelId}/review`, json(body)),
  relabel: (jobIds: string[], modelProfile?: string) =>
    request<S["RunAccepted"]>("/postings/batch", json({ job_ids: jobIds, model_profile: modelProfile, force: true })),

  versions: (policyId: string) => request<PolicyVersionSummary[]>(`/policies/${policyId}/versions`),
  version: (policyId: string, version: string) => request<PolicyVersionOut>(`/policies/${policyId}/versions/${version}`),
  createDraft: (policyId: string, body: { from_version?: string; content?: string | object; change_note?: string }) =>
    request<PolicyVersionOut>(`/policies/${policyId}/drafts`, json(body)),
  updateDraft: (draftId: number, content: string | object, changeNote?: string) =>
    request<PolicyVersionOut>(`/policies/drafts/${draftId}`, {
      method: "PUT",
      body: JSON.stringify({ content, change_note: changeNote }),
    }),
  deleteDraft: (draftId: number) => request<void>(`/policies/drafts/${draftId}`, { method: "DELETE" }),
  prompt: (versionId: number) => request<PromptPreview>(`/policies/drafts/${versionId}/prompt`),
  diff: (policyId: string, from: string, to: string) =>
    request<PolicyDiff>(`/policies/${policyId}/diff${query({ from, to })}`),
  dryRun: (draftId: number, sample: "dev_sample" | number, modelProfile?: string) =>
    request<S["RunAccepted"]>(`/policies/drafts/${draftId}/dry-run`, json({ sample, model_profile: modelProfile })),
  relabelPlan: (policyId: string, draftId: number, mode: string) =>
    request<{ plan: { strategy: string; reason: string; sections_to_check: string[] }; labeled_postings_in_scope: number }>(
      `/policies/${policyId}/relabel-plan${query({ draft_id: draftId, mode })}`,
    ),
  publish: (
    draftId: number,
    body: { change_note?: string; relabel: "none" | "affected" | "all"; scope?: string; model_profile?: string },
  ) => request<PublishOut>(`/policies/drafts/${draftId}/publish`, json(body)),
  activate: (policyId: string, version: string) =>
    request<PolicyVersionSummary>(`/policies/${policyId}/versions/${version}/activate`, { method: "POST" }),

  runs: (kind?: string) => request<RunOut[]>(`/runs${query({ kind })}`),
  run: (runId: number) => request<RunOut>(`/runs/${runId}`),
  flips: (runId: number) => request<DryRunReport>(`/runs/${runId}/flips`),

  evalRuns: () => request<EvalRunRow[]>("/eval/runs"),
  evalReport: (runId: number) => request<EvalReport>(`/eval/runs/${runId}/report`),
  baseline: () => request<BaselineReport | null>("/eval/baseline"),
};
