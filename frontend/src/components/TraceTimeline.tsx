import type { TraceStep } from "@/lib/api";
import { seconds, usd } from "@/lib/format";

/**
 * Pipeline steps on a shared time axis (one row per step, bar = duration). The rows are
 * also the table view: name, duration, tokens and cost are printed, so nothing relies on the bar.
 */
export function TraceTimeline({ steps }: { steps: TraceStep[] }) {
  if (!steps.length) return <p className="text-sm text-ink-faint">No trace recorded.</p>;
  const starts = steps.map((s) => new Date(s.started_at).getTime());
  const t0 = Math.min(...starts);
  const total = Math.max(1, ...steps.map((s, i) => starts[i] - t0 + s.duration_ms));

  return (
    <table className="ledger w-full text-xs">
      <thead>
        <tr>
          <th className="w-40">Step</th>
          <th>Timeline ({seconds(total)})</th>
          <th className="w-16 text-right">Time</th>
          <th className="w-24 text-right">Tokens in/out</th>
          <th className="w-20 text-right">Cost</th>
        </tr>
      </thead>
      <tbody>
        {steps.map((step, i) => {
          const left = ((starts[i] - t0) / total) * 100;
          const width = Math.max(0.6, (step.duration_ms / total) * 100);
          const isLlm = step.tokens_in > 0;
          return (
            <tr key={`${step.name}-${i}`} className="group" title={step.output_summary || step.input_summary}>
              <td className="font-mono">
                {step.name.replace("agent.", "")}
                {step.error ? <span className="ml-1 text-violating">✕</span> : null}
              </td>
              <td className="relative">
                <div className="relative h-3.5">
                  <div className="absolute inset-y-[5px] left-0 right-0 bg-rule/50" />
                  <div
                    className={`absolute inset-y-0.5 rounded-r-sm ${isLlm ? "bg-ink" : "bg-ink-faint"}`}
                    style={{ left: `${left}%`, width: `${width}%` }}
                  />
                </div>
                <div className="mt-0.5 hidden truncate text-2xs text-ink-soft group-hover:block">
                  {step.error ? `error: ${step.error}` : step.output_summary}
                </div>
              </td>
              <td className="text-right font-mono">{seconds(step.duration_ms)}</td>
              <td className="text-right font-mono">{isLlm ? `${step.tokens_in}/${step.tokens_out}` : "—"}</td>
              <td className="text-right font-mono">{isLlm ? usd(step.cost_usd, 5) : "—"}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
