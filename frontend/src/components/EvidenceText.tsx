import type { EvidenceSpan } from "@/lib/api";
import { decodeEntities } from "@/lib/format";
import { sectionColor, tint } from "@/lib/sections";

export const spanKey = (span: Pick<EvidenceSpan, "field" | "start" | "end">) => `${span.field}:${span.start}:${span.end}`;

/**
 * Renders one posting field with its evidence spans highlighted. Spans are verified raw
 * offsets from the backend, so slicing the stored text is exact. Overlapping spans are split
 * into segments: the first section tints the background, every covering section adds an
 * underline, and each span ends with a superscript section id (identity is never color alone).
 */
export function EvidenceText({ text, spans, order }: { text: string; spans: EvidenceSpan[]; order: string[] }) {
  if (!text) return <span className="italic text-ink-faint">(empty)</span>;
  if (!spans.length) return <span className="whitespace-pre-wrap">{decodeEntities(text)}</span>;

  const points = new Set<number>([0, text.length]);
  for (const span of spans) {
    points.add(Math.max(0, Math.min(text.length, span.start)));
    points.add(Math.max(0, Math.min(text.length, span.end)));
  }
  const cuts = [...points].sort((a, b) => a - b);
  const pieces = [];
  for (let i = 0; i < cuts.length - 1; i++) {
    const [a, b] = [cuts[i], cuts[i + 1]];
    const segment = decodeEntities(text.slice(a, b));
    const covering = spans.filter((s) => s.start <= a && s.end >= b);
    if (!covering.length) {
      pieces.push(<span key={a}>{segment}</span>);
      continue;
    }
    const colors = covering.map((s) => sectionColor(s.section_id, order).color);
    const shadow = colors.map((c, j) => `inset 0 -${2 * (j + 1)}px 0 ${c}`).join(", ");
    const starting = covering.find((s) => s.start === a);
    const ending = covering.filter((s) => s.end === b);
    pieces.push(
      <mark
        key={a}
        className="evidence"
        data-evidence={starting ? spanKey(starting) : undefined}
        id={starting ? `ev-${spanKey(starting)}` : undefined}
        title={covering.map((s) => `${s.section_id} · ${s.match_type} match`).join("\n")}
        style={{ background: tint(colors[0], 0.2), boxShadow: shadow }}
      >
        {segment}
        {ending.map((s) => (
          <sup key={spanKey(s)}>{s.section_id}</sup>
        ))}
      </mark>,
    );
  }
  return <span className="whitespace-pre-wrap">{pieces}</span>;
}
