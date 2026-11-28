import Link from "next/link";
import type { EvalReport, Label } from "@/lib/api";
import { LabelPill } from "./LabelPill";

const COLUMNS: Label[] = ["VIOLATING", "NEEDS_REVIEW", "ALLOWED"];

/**
 * 2x3 confusion matrix: gold {fraud, legit} x predicted {VIOLATING, NEEDS_REVIEW, ALLOWED}.
 * Cell shade = share of the gold row (one neutral hue, light -> dark). Each cell opens the
 * inbox filtered to exactly those postings of this run. Every count is printed, so the
 * table is its own accessible view.
 */
export function ConfusionMatrix({ report, runId }: { report: EvalReport; runId: number }) {
  const rows: { key: "fraud" | "legit"; gold: boolean; label: string }[] = [
    { key: "fraud", gold: true, label: `Fraud (${report.n_fraud})` },
    { key: "legit", gold: false, label: `Legit (${report.n_legit})` },
  ];
  const outcome = (gold: boolean, predicted: Label) => {
    if (gold) return predicted === "ALLOWED" ? "missed (FN)" : predicted === "VIOLATING" ? "caught" : "to review";
    return predicted === "ALLOWED" ? "correct" : predicted === "VIOLATING" ? "false flag (FP)" : "review load";
  };

  return (
    <table className="w-full border-collapse text-sm">
      <thead>
        <tr>
          <th className="caps w-32 border-b border-rule-strong p-2 text-left">gold ↓ · predicted →</th>
          {COLUMNS.map((c) => (
            <th key={c} className="border-b border-rule-strong p-2 text-left font-normal">
              <LabelPill label={c} />
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const total = Math.max(1, row.key === "fraud" ? report.n_fraud : report.n_legit);
          return (
            <tr key={row.key}>
              <th className="border-b border-rule p-2 text-left text-sm font-medium">{row.label}</th>
              {COLUMNS.map((c) => {
                const count = report.confusion_matrix[row.key][c];
                const share = count / total;
                const dark = share > 0.55;
                return (
                  <td key={c} className="border-b border-l border-rule p-0">
                    <Link
                      href={`/postings?run_id=${runId}&gold=${row.gold}&label=${c}`}
                      className="group block p-2 outline-none hover:ring-2 hover:ring-inset hover:ring-ink focus:ring-2 focus:ring-inset focus:ring-ink"
                      style={{ background: `rgba(28, 27, 24, ${0.04 + share * 0.72})` }}
                      title={`${count} of ${total} ${row.key} postings (${(share * 100).toFixed(1)}%) → ${c}. Click to open them.`}
                    >
                      <span className={`block font-mono text-xl ${dark ? "text-paper" : "text-ink"}`}>{count}</span>
                      <span className={`block text-2xs ${dark ? "text-paper/80" : "text-ink-soft"}`}>
                        {(share * 100).toFixed(0)}% · {outcome(row.gold, c)}
                      </span>
                    </Link>
                  </td>
                );
              })}
            </tr>
          );
        })}
      </tbody>
      {report.failed || report.pending ? (
        <caption className="caption-bottom pt-1 text-left text-2xs text-ink-soft">
          {report.failed ? `${report.failed} FAILED (system errors) excluded from the matrix. ` : ""}
          {report.pending ? `${report.pending} still running — numbers are provisional.` : ""}
        </caption>
      ) : null}
    </table>
  );
}
