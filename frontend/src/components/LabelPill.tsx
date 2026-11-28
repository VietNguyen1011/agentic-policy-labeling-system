import { LABEL_TEXT } from "@/lib/format";

// A label is never color alone: glyph + text + color.
const STYLE: Record<string, { glyph: string; className: string }> = {
  VIOLATING: { glyph: "▲", className: "text-violating bg-violating-tint border-violating" },
  NEEDS_REVIEW: { glyph: "◆", className: "text-review bg-review-tint border-review" },
  ALLOWED: { glyph: "●", className: "text-allowed bg-allowed-tint border-allowed" },
};

export function LabelPill({ label, size = "sm", failed = false }: { label: string | null | undefined; size?: "sm" | "lg"; failed?: boolean }) {
  if (failed) {
    return <span className="inline-flex items-center border border-dashed border-ink-faint px-1.5 font-mono text-2xs text-ink-soft">FAILED</span>;
  }
  if (!label) {
    return <span className="font-mono text-2xs text-ink-faint">unlabeled</span>;
  }
  const style = STYLE[label];
  const sizing = size === "lg" ? "px-2.5 py-1 text-sm gap-2" : "px-1.5 py-px text-2xs gap-1";
  return (
    <span className={`inline-flex items-center whitespace-nowrap border font-medium uppercase tracking-wide ${sizing} ${style.className}`}>
      <span aria-hidden className="text-[0.7em]">
        {style.glyph}
      </span>
      {LABEL_TEXT[label] ?? label}
    </span>
  );
}
