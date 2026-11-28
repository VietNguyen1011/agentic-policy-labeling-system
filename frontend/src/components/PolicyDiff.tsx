import type { PolicyDiff as Diff } from "@/lib/api";

/** Structural summary + the rendered-prompt diff (exactly what the model will read differently).
 *  Neutral styling on purpose: green/red are reserved for label states. */
export function PolicyDiff({ diff }: { diff: Diff }) {
  const s = diff.structural as Record<string, unknown>;
  const items: string[] = [];
  const list = (key: string) => (Array.isArray(s[key]) ? (s[key] as unknown[]) : []);
  if (list("added_sections").length) items.push(`added sections ${list("added_sections").join(", ")}`);
  if (list("removed_sections").length) items.push(`removed sections ${list("removed_sections").join(", ")}`);
  for (const change of list("changed_sections") as { id: string; fields: string[] }[]) items.push(`${change.id}: ${change.fields.join(", ")} changed`);
  if (list("added_guidance").length) items.push(`added guidance ${list("added_guidance").join(", ")}`);
  if (list("removed_guidance").length) items.push(`removed guidance ${list("removed_guidance").join(", ")}`);
  if (list("changed_guidance").length) items.push(`changed guidance ${list("changed_guidance").join(", ")}`);
  if (s.changed_decision) items.push("decision rules changed");
  if (s.changed_preamble) items.push("preamble changed");
  if (s.changed_examples) items.push("few-shot examples changed");

  return (
    <div className="space-y-3">
      <div>
        <h3 className="caps mb-1">
          {diff.from_version} → {diff.to_version}
        </h3>
        {items.length ? (
          <ul className="list-inside list-disc text-sm">
            {items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-ink-soft">No differences.</p>
        )}
      </div>
      {diff.prompt_diff ? (
        <pre className="max-h-[420px] overflow-auto border border-rule bg-paper-card p-2 font-mono text-[11px] leading-relaxed">
          {diff.prompt_diff.split("\n").map((line, i) => {
            const added = line.startsWith("+") && !line.startsWith("+++");
            const removed = line.startsWith("-") && !line.startsWith("---");
            return (
              <div key={i} className={added ? "bg-paper-deep font-semibold text-ink" : removed ? "text-ink-faint line-through" : "text-ink-soft"}>
                {line || " "}
              </div>
            );
          })}
        </pre>
      ) : null}
    </div>
  );
}
