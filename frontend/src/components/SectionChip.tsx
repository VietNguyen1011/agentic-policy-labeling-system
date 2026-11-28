import { sectionColor, tint } from "@/lib/sections";

export function SectionChip({
  id,
  order,
  title,
  muted = false,
}: {
  id: string;
  order: string[];
  title?: string;
  muted?: boolean;
}) {
  const { color, overflow } = sectionColor(id, order);
  return (
    <span
      title={title ? `${id} — ${title}` : id}
      className="inline-flex items-center font-mono text-2xs font-semibold text-ink"
      style={{
        background: muted ? "transparent" : tint(color, 0.16),
        borderLeft: `3px ${overflow ? "dashed" : "solid"} ${color}`,
        padding: "0 5px 0 4px",
        opacity: muted ? 0.6 : 1,
      }}
    >
      {id}
    </span>
  );
}
