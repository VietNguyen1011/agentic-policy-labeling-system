"use client";

import type { PolicyDoc, SectionResult } from "@/lib/api";
import { decodeEntities, FIELD_LABELS } from "@/lib/format";
import { spanKey } from "./EvidenceText";
import { SectionChip } from "./SectionChip";

const STATUS: Record<string, { glyph: string; text: string }> = {
  MATCH: { glyph: "■", text: "Match" },
  INSUFFICIENT: { glyph: "◩", text: "Insufficient" },
  NO_MATCH: { glyph: "□", text: "No match" },
};

/** Every section of the policy version the decision was made under, with its status. */
export function SectionChecklist({
  policy,
  results,
  decisive,
  onQuote,
}: {
  policy: PolicyDoc | undefined;
  results: SectionResult[];
  decisive: string[];
  onQuote: (key: string) => void;
}) {
  const order = policy?.sections.map((s) => s.id) ?? results.map((r) => r.section_id);
  const byId = new Map(results.map((r) => [r.section_id, r]));
  const rows = policy?.sections ?? results.map((r) => ({ id: r.section_id, title: "", definition: "", outcome_if_alone: "" }));

  return (
    <ol className="divide-y divide-rule border-y border-rule">
      {rows.map((section) => {
        const result = byId.get(section.id);
        const status = result ? STATUS[result.status] : { glyph: "·", text: "Not assessed" };
        const isDecisive = decisive.includes(section.id);
        return (
          <li key={section.id} className={`py-2 ${result?.status === "NO_MATCH" ? "opacity-70" : ""}`}>
            <div className="flex items-baseline gap-2">
              <span className="w-4 text-center font-mono text-sm" aria-hidden>
                {status.glyph}
              </span>
              <SectionChip id={section.id} order={order} title={section.title} muted={result?.status === "NO_MATCH"} />
              <details className="group min-w-0 flex-1">
                <summary className="flex cursor-pointer list-none items-baseline gap-2">
                  <span className="truncate text-sm font-medium">{section.title}</span>
                  <span className="ml-auto shrink-0 font-mono text-2xs uppercase text-ink-soft">
                    {status.text}
                    {isDecisive ? " · decisive" : ""}
                    {result?.downgraded ? " · downgraded" : ""}
                  </span>
                </summary>
                <p className="mt-1 border-l-2 border-rule pl-2 text-xs text-ink-soft">
                  {section.definition}
                  {section.outcome_if_alone ? <span className="block pt-0.5 font-mono text-2xs">alone → {section.outcome_if_alone}</span> : null}
                </p>
              </details>
            </div>
            {result?.note ? <p className="ml-6 mt-0.5 text-xs text-ink-soft">{result.note}</p> : null}
            {result?.spans.length ? (
              <ul className="ml-6 mt-1 space-y-1">
                {result.spans.map((span) => (
                  <li key={spanKey(span)}>
                    <button
                      type="button"
                      onClick={() => onQuote(spanKey(span))}
                      className="w-full border-l-2 border-rule pl-2 text-left font-mono text-xs leading-relaxed text-ink hover:border-ink"
                      title="Scroll to the highlight"
                    >
                      “{decodeEntities(span.text)}”
                      <span className="ml-1 font-sans text-2xs text-ink-faint">
                        {FIELD_LABELS[span.field] ?? span.field}
                        {span.match_type !== "exact" ? ` · ${span.match_type}` : ""}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
            {result?.dropped_quotes.length ? (
              <p className="ml-6 mt-1 text-2xs text-ink-faint" title={result.dropped_quotes.join("\n")}>
                {result.dropped_quotes.length} quote{result.dropped_quotes.length > 1 ? "s" : ""} dropped: not found verbatim in the posting
              </p>
            ) : null}
          </li>
        );
      })}
    </ol>
  );
}
