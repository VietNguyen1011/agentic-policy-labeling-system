"use client";

import type { AgentResult, PolicyDoc } from "@/lib/api";
import { pct, seconds, usd } from "@/lib/format";
import { ConfidenceMeter } from "./ConfidenceMeter";
import { LabelPill } from "./LabelPill";
import { SectionChecklist } from "./SectionChecklist";

export function DecisionPanel({
  result,
  policy,
  stale,
  activeVersion,
  onQuote,
}: {
  result: AgentResult;
  policy: PolicyDoc | undefined;
  stale: boolean;
  activeVersion: string | null | undefined;
  onQuote: (key: string) => void;
}) {
  const failed = result.status === "FAILED";
  return (
    <section aria-label="Decision" className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <LabelPill label={result.label} size="lg" failed={failed} />
        <ConfidenceMeter value={result.confidence} width={90} />
        <span className="ml-auto font-mono text-2xs text-ink-soft">
          policy {result.policy_version}
          {stale ? (
            <span className="ml-1.5 border border-dashed border-review px-1 text-review" title={`Labeled under ${result.policy_version}; ${activeVersion} is active. A re-label will replace it.`}>
              STALE · {activeVersion} active
            </span>
          ) : null}
        </span>
      </div>

      {failed ? (
        <p className="border-l-2 border-ink-faint pl-3 text-sm text-ink-soft">
          System error, not a policy decision: <span className="font-mono text-xs">{result.error}</span>
        </p>
      ) : (
        <blockquote className="border-l-2 border-ink pl-3 text-[15px] leading-relaxed">{result.rationale || "—"}</blockquote>
      )}

      <div>
        <div className="mb-1 flex items-baseline justify-between">
          <h3 className="caps">Section checklist · {policy?.title ?? "policy"} {result.policy_version}</h3>
          <span className="text-2xs text-ink-faint">click a quote to find it</span>
        </div>
        <SectionChecklist policy={policy} results={result.section_results} decisive={result.policy_sections} onQuote={onQuote} />
      </div>

      {result.guidance_applied.length ? (
        <div>
          <h3 className="caps mb-1">Guidance applied</h3>
          <ul className="space-y-0.5 text-xs">
            {result.guidance_applied.map((id) => (
              <li key={id}>
                <span className="font-mono font-semibold">{id}</span>{" "}
                <span className="text-ink-soft">{policy?.guidance.find((g) => g.id === id)?.text}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <dl className="grid grid-cols-3 gap-x-4 gap-y-2 border-t border-rule pt-3 text-xs">
        <Fact term="Profile" value={result.model_profile} />
        <Fact term="Tier" value={result.tier_used ? `${result.tier_used}${result.tier1_label && result.tier_used === 2 ? ` (tier 1: ${result.tier1_label})` : ""}` : "—"} />
        <Fact term="Escalation" value={result.escalation_reason ?? "none"} />
        <Fact term="Models" value={result.models_used.join(" → ") || "—"} wide />
        <Fact term="Cost" value={usd(result.usage.cost_usd, 5)} />
        <Fact term="Agent latency" value={seconds(result.latency_ms)} />
        <Fact term="Tokens in / out" value={`${result.usage.input_tokens} / ${result.usage.output_tokens}`} />
        <Fact term="Baseline p (routing only)" value={result.baseline_p === null || result.baseline_p === undefined ? "—" : pct(result.baseline_p, 1)} />
      </dl>
    </section>
  );
}

function Fact({ term, value, wide = false }: { term: string; value: string; wide?: boolean }) {
  return (
    <div className={wide ? "col-span-2" : ""}>
      <dt className="caps">{term}</dt>
      <dd className="truncate font-mono text-ink" title={value}>
        {value}
      </dd>
    </div>
  );
}
