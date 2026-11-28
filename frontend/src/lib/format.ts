export const pct = (value: number | null | undefined, digits = 1) =>
  value === null || value === undefined ? "—" : `${(value * 100).toFixed(digits)}%`;

export const num = (value: number | null | undefined, digits = 3) =>
  value === null || value === undefined ? "—" : value.toFixed(digits);

export const usd = (value: number | null | undefined, digits = 4) =>
  value === null || value === undefined ? "—" : `$${value.toFixed(digits)}`;

export const seconds = (ms: number | null | undefined) =>
  ms === null || ms === undefined ? "—" : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;

export function ago(iso: string | null | undefined): string {
  if (!iso) return "—";
  const delta = (Date.now() - new Date(iso).getTime()) / 1000;
  if (delta < 60) return `${Math.max(0, Math.round(delta))}s ago`;
  if (delta < 3600) return `${Math.round(delta / 60)}m ago`;
  if (delta < 86400) return `${Math.round(delta / 3600)}h ago`;
  return `${Math.round(delta / 86400)}d ago`;
}

export const FIELD_LABELS: Record<string, string> = {
  title: "Title",
  company_profile: "Company profile",
  description: "Description",
  requirements: "Requirements",
  benefits: "Benefits",
};

export const LABEL_TEXT: Record<string, string> = {
  VIOLATING: "Violating",
  NEEDS_REVIEW: "Needs review",
  ALLOWED: "Allowed",
};

// EMSCAD text keeps HTML entities (e.g. "&amp;"). Decode for DISPLAY only, per rendered
// segment: the stored text, the evidence strings and the span offsets stay verbatim.
const ENTITIES: Record<string, string> = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'", "&apos;": "'", "&nbsp;": "\u00a0" };
export const decodeEntities = (text: string) => text.replace(/&(amp|lt|gt|quot|#39|apos|nbsp);/g, (m) => ENTITIES[m] ?? m);
