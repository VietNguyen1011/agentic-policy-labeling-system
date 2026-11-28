"use client";

import { LabelPill } from "./LabelPill";
import { SectionChip } from "./SectionChip";

export type Filters = Record<string, string | undefined>;

const LABELS = ["NEEDS_REVIEW", "VIOLATING", "ALLOWED", "UNLABELED"];

/** Left filter rail. Filter state lives in the URL, so every view is a shareable link. */
export function FilterBar({
  filters,
  counts,
  sectionCounts,
  sections,
  versions,
  onChange,
}: {
  filters: Filters;
  counts: Record<string, number>;
  sectionCounts: Record<string, number>;
  sections: { id: string; title: string }[];
  versions: string[];
  onChange: (patch: Filters) => void;
}) {
  const order = sections.map((s) => s.id);
  const toggle = (key: string, value: string) => onChange({ [key]: filters[key] === value ? undefined : value });

  return (
    <aside className="space-y-5 text-sm">
      <Group title="Label">
        {LABELS.map((label) => (
          <RailButton key={label} active={filters.label === label} onClick={() => toggle("label", label)} count={counts[label]}>
            {label === "UNLABELED" ? <span className="text-xs text-ink-soft">Unlabeled</span> : <LabelPill label={label} />}
          </RailButton>
        ))}
      </Group>

      <Group title="Section">
        {sections.map((section) => (
          <RailButton key={section.id} active={filters.section === section.id} onClick={() => toggle("section", section.id)} count={sectionCounts[section.id]}>
            <span className="flex min-w-0 items-center gap-1.5">
              <SectionChip id={section.id} order={order} />
              <span className="truncate text-xs text-ink-soft">{section.title}</span>
            </span>
          </RailButton>
        ))}
      </Group>

      <Group title="Policy version">
        <select className="field" value={filters.policy_version ?? ""} onChange={(e) => onChange({ policy_version: e.target.value || undefined })}>
          <option value="">any</option>
          {versions.map((v) => (
            <option key={v} value={v}>
              {v}
            </option>
          ))}
        </select>
        <label className="mt-1.5 flex items-center gap-2 text-xs text-ink-soft">
          <input type="checkbox" checked={filters.stale === "true"} onChange={(e) => onChange({ stale: e.target.checked ? "true" : undefined })} />
          stale only (older policy version)
        </label>
      </Group>

      <Group title="Confidence">
        <div className="flex items-center gap-2">
          <input className="field font-mono" type="number" step="0.05" min={0} max={1} placeholder="min" value={filters.min_conf ?? ""} onChange={(e) => onChange({ min_conf: e.target.value || undefined })} />
          <span className="text-ink-faint">–</span>
          <input className="field font-mono" type="number" step="0.05" min={0} max={1} placeholder="max" value={filters.max_conf ?? ""} onChange={(e) => onChange({ max_conf: e.target.value || undefined })} />
        </div>
      </Group>

      <Group title="Dataset split">
        <div className="flex gap-1">
          {["dev", "eval", "live"].map((split) => (
            <button
              key={split}
              type="button"
              onClick={() => toggle("split", split)}
              className={`flex-1 border px-2 py-0.5 font-mono text-xs ${filters.split === split ? "border-ink bg-ink text-paper" : "border-rule text-ink-soft hover:border-ink"}`}
            >
              {split}
            </button>
          ))}
        </div>
        <label className="mt-1.5 flex items-center gap-2 text-xs text-ink-soft" title="Dataset label disagrees with the decision (NEEDS_REVIEW counted as flagged)">
          <input type="checkbox" checked={filters.disagreement === "true"} onChange={(e) => onChange({ disagreement: e.target.checked ? "true" : undefined })} />
          disagrees with dataset label
        </label>
      </Group>

      {filters.run_id ? (
        <Group title="Scoped to run">
          <button type="button" className="btn-quiet w-full justify-between" onClick={() => onChange({ run_id: undefined, gold: undefined })}>
            <span className="font-mono">run {filters.run_id}{filters.gold ? ` · gold ${filters.gold === "true" ? "fraud" : "legit"}` : ""}</span>
            <span aria-hidden>✕</span>
          </button>
        </Group>
      ) : null}
    </aside>
  );
}

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <h3 className="caps mb-1.5 border-b border-rule pb-1">{title}</h3>
      <div className="space-y-0.5">{children}</div>
    </div>
  );
}

function RailButton({ active, onClick, count, children }: { active: boolean; onClick: () => void; count?: number; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`flex w-full items-center justify-between gap-2 px-1.5 py-1 text-left ${active ? "bg-paper-deep outline outline-1 outline-ink" : "hover:bg-paper-deep"}`}
    >
      {children}
      <span className="font-mono text-2xs text-ink-soft">{count ?? 0}</span>
    </button>
  );
}
