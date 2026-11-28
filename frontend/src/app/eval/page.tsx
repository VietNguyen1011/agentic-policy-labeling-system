"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ConfusionMatrix } from "@/components/ConfusionMatrix";
import { api, type EvalReport, type EvalRunRow } from "@/lib/api";
import { num, pct, seconds } from "@/lib/format";

const TREATMENTS = [
  ["nr_positive", "NR → flagged (headline)", "NEEDS_REVIEW goes to a human queue, so it counts as caught. Recall = fraud that reaches enforcement or review; precision = quality of analyst workload."],
  ["nr_negative", "NR → not flagged", "What the system would enforce on its own, with no human queue."],
  ["nr_excluded", "NR excluded", "Precision/recall on decided items only; read together with the NR rate (coverage)."],
] as const;

export default function EvalPage() {
  const runs = useQuery({ queryKey: ["eval-runs"], queryFn: api.evalRuns, refetchInterval: 10_000 });
  const baseline = useQuery({ queryKey: ["baseline"], queryFn: api.baseline });
  const [selected, setSelected] = useState<number | null>(null);

  const rows = runs.data ?? [];
  const latestPerProfile = useMemo(() => {
    const map = new Map<string, EvalRunRow>();
    for (const r of rows) if (!r.meta.subset && !map.has(r.meta.model_profile)) map.set(r.meta.model_profile, r);
    return [...map.values()];
  }, [rows]);

  useEffect(() => {
    if (selected === null && rows.length) {
      const preferred = rows.find((r) => r.meta.model_profile === "cascade" && !r.meta.subset) ?? rows.find((r) => !r.meta.subset) ?? rows[0];
      setSelected(preferred.meta.run_id);
    }
  }, [rows, selected]);

  const report = useQuery({ queryKey: ["eval-report", selected], queryFn: () => api.evalReport(selected!), enabled: selected !== null });

  return (
    <div className="pt-5">
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Evaluation · fixed 400-id set</h1>
          <p className="max-w-3xl text-xs text-ink-soft">
            100 fraudulent / 300 legitimate postings, never used for prompts, few-shot or thresholds. Only the binary decision is scored against the dataset label. Accuracy is not shown: at 4.8% production prevalence it says nothing.
          </p>
        </div>
        <label className="ml-auto text-sm">
          <span className="caps mr-2">Run</span>
          <select className="field inline-block w-auto" value={selected ?? ""} onChange={(e) => setSelected(Number(e.target.value))}>
            {rows.map((r) => (
              <option key={r.meta.run_id} value={r.meta.run_id}>
                #{r.meta.run_id} · {r.meta.model_profile} · policy {r.meta.policy_version} · {r.done + r.failed}/{r.n}
                {r.meta.subset ? " · subset" : ""}
              </option>
            ))}
          </select>
        </label>
      </div>

      {!rows.length ? (
        <p className="border border-dashed border-rule p-6 text-sm text-ink-soft">
          No eval runs yet. Run <code className="font-mono">make eval PROFILE=cascade</code> (or <code className="font-mono">python -m scripts.run_eval --profile local</code>).
        </p>
      ) : null}

      {report.data ? <Report report={report.data} /> : null}

      <section className="mt-10">
        <h2 className="mb-2 border-b border-ink pb-1 text-sm font-semibold">Comparison — latest full run per system (NR counted as flagged)</h2>
        <div className="overflow-x-auto">
          <table className="ledger w-full text-sm">
            <thead>
              <tr>
                <th>System</th>
                <th className="text-right">Precision</th>
                <th className="text-right">Recall</th>
                <th className="text-right">F1</th>
                <th className="text-right">NR rate</th>
                <th className="text-right">$/1k eval mix</th>
                <th className="text-right">$/1k at 4.8%</th>
                <th className="text-right">p50</th>
                <th className="text-right">p95</th>
                <th className="text-right">Escalated</th>
              </tr>
            </thead>
            <tbody>
              {baseline.data ? (
                <tr>
                  <td>
                    <div className="font-medium">baseline classifier</div>
                    <div className="text-2xs text-ink-soft">TF-IDF + LR on dev split · router signal, never a labeler · PR-AUC {num(baseline.data.metrics.pr_auc)}</div>
                  </td>
                  <td className="text-right font-mono">{num(baseline.data.metrics.precision)}</td>
                  <td className="text-right font-mono">{num(baseline.data.metrics.recall)}</td>
                  <td className="text-right font-mono">{num(baseline.data.metrics.f1)}</td>
                  <td className="text-right font-mono text-ink-faint">n/a</td>
                  <td className="text-right font-mono">~$0</td>
                  <td className="text-right font-mono">~$0</td>
                  <td className="text-right font-mono">&lt;10 ms</td>
                  <td className="text-right font-mono">&lt;10 ms</td>
                  <td className="text-right font-mono">—</td>
                </tr>
              ) : null}
              {latestPerProfile.map((r) => (
                <tr key={r.meta.run_id} className={r.meta.run_id === selected ? "bg-paper-deep" : ""}>
                  <td>
                    <button type="button" className="text-left" onClick={() => setSelected(r.meta.run_id)}>
                      <div className="font-medium underline-offset-2 hover:underline">{r.meta.model_profile}</div>
                      <div className="text-2xs text-ink-soft">{r.meta.models.join(" → ")} · run #{r.meta.run_id}</div>
                    </button>
                  </td>
                  <td className="text-right font-mono">{num(r.precision)}</td>
                  <td className="text-right font-mono">{num(r.recall)}</td>
                  <td className="text-right font-mono">{num(r.f1)}</td>
                  <td className="text-right font-mono">{pct(r.nr_rate)}</td>
                  <td className="text-right font-mono">{r.meta.model_profile === "local" ? "$0 API" : `$${r.cost_per_1k_eval_mix.toFixed(2)}`}</td>
                  <td className="text-right font-mono">{r.meta.model_profile === "local" ? "$0 API" : `$${r.cost_per_1k_at_prevalence.toFixed(2)}`}</td>
                  <td className="text-right font-mono">{seconds(r.latency.agent_p50_ms)}</td>
                  <td className="text-right font-mono">{seconds(r.latency.agent_p95_ms)}</td>
                  <td className="text-right font-mono">{pct(r.escalation_rate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function Report({ report }: { report: EvalReport }) {
  const [treatment, setTreatment] = useState<(typeof TREATMENTS)[number][0]>("nr_positive");
  const m = report.metrics[treatment];
  const runId = report.meta.run_id;
  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="caps">NEEDS_REVIEW treatment</span>
        {TREATMENTS.map(([key, label, help]) => (
          <button key={key} type="button" title={help} onClick={() => setTreatment(key)} className={`border px-2 py-0.5 ${treatment === key ? "border-ink bg-ink text-paper" : "border-rule text-ink-soft hover:border-ink"}`}>
            {label}
          </button>
        ))}
        {report.meta.subset ? <span className="ml-2 border border-dashed border-review px-1.5 text-review">subset run — not comparable</span> : null}
      </div>

      <dl className="grid grid-cols-2 border-y border-ink sm:grid-cols-4 lg:grid-cols-8">
        <Kpi term="Precision" value={num(m.precision)} sub={`TP ${m.tp} · FP ${m.fp}`} />
        <Kpi term="Recall" value={num(m.recall)} sub={`FN ${m.fn}`} />
        <Kpi term="F1 (fraud)" value={num(m.f1)} sub={TREATMENTS.find((t) => t[0] === treatment)![1]} />
        <Kpi term="Precision @4.8%" value={num(m.precision_at_prod_prevalence)} sub="at production prevalence" />
        <Kpi term="NR rate" value={pct(report.nr_rate)} sub="sent to human review" />
        <Kpi term="$ / 1k postings" value={report.meta.model_profile === "local" ? "$0" : `$${report.cost_per_1k_at_prevalence.toFixed(2)}`} sub={report.meta.model_profile === "local" ? `${num(report.tokens_per_second, 1)} tok/s local` : `$${report.cost_per_1k_eval_mix.toFixed(2)} on eval mix`} />
        <Kpi term="Latency p50" value={seconds(report.latency.agent_p50_ms)} sub="agent time" />
        <Kpi term="Latency p95" value={seconds(report.latency.agent_p95_ms)} sub={`e2e p95 ${seconds(report.latency.e2e_p95_ms)}`} />
      </dl>

      <div className="grid gap-8 lg:grid-cols-2">
        <section>
          <h2 className="mb-2 border-b border-ink pb-1 text-sm font-semibold">
            Confusion matrix · run #{runId} · {report.meta.model_profile} · policy {report.meta.policy_version}
          </h2>
          <ConfusionMatrix report={report} runId={runId} />
          <p className="mt-2 text-2xs text-ink-soft">Shade = share of the dataset-label row. Click a cell to open those postings.</p>
        </section>

        <section className="space-y-5">
          <div>
            <h2 className="mb-2 border-b border-ink pb-1 text-sm font-semibold">Calibration — is confidence honest?</h2>
            <table className="ledger w-full text-xs">
              <thead>
                <tr>
                  <th>Confidence</th>
                  <th className="text-right">n</th>
                  <th className="text-right">Agrees with dataset</th>
                  <th className="text-right">VIOLATING precision</th>
                </tr>
              </thead>
              <tbody>
                {report.calibration.map((row) => (
                  <tr key={row.bucket}>
                    <td className="font-mono">{row.bucket}</td>
                    <td className="text-right font-mono">{row.n}</td>
                    <td className="text-right font-mono">{pct(row.agreement_with_gold)}</td>
                    <td className="text-right font-mono">
                      {pct(row.violating_precision)} <span className="text-ink-faint">({row.violating_n})</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-xs">
            <Fact term="Escalated to tier 2" value={pct(report.tiers.escalation_rate)} sub={Object.entries(report.tiers.escalation_reasons).map(([k, n]) => `${k} ${n}`).join(" · ") || "single tier"} />
            <Fact term="Tier 1 / tier 2 agreement" value={pct(report.tiers.tier1_tier2_agreement)} sub="on escalated items" />
            <Fact term="Evidence quotes" value={`${report.evidence.quotes_total}`} sub={`exact ${report.evidence.exact} · normalized ${report.evidence.normalized} · fuzzy ${report.evidence.fuzzy} · dropped ${report.evidence.dropped}`} />
            <Fact term="MATCH downgraded" value={`${report.evidence.downgraded_sections} / ${report.evidence.match_sections}`} sub="no verbatim quote survived" />
          </dl>
          <div className="border-l-2 border-ink pl-3 text-xs">
            <p className="font-semibold">Gold–policy gap: {report.gold_policy_gap.count} fraud postings with every section NO_MATCH</p>
            <p className="text-ink-soft">
              The written policy does not cover them (the baseline flags {report.gold_policy_gap.baseline_flags}). Candidates for a policy change, not for bending the prompt.{" "}
              <Link className="underline" href={`/postings?run_id=${runId}&gold=true&label=ALLOWED`}>
                Open them →
              </Link>
            </p>
          </div>
        </section>
      </div>
    </div>
  );
}

function Kpi({ term, value, sub }: { term: string; value: string; sub?: string }) {
  return (
    <div className="border-r border-rule px-3 py-3 last:border-r-0">
      <dt className="caps">{term}</dt>
      <dd className="font-mono text-2xl font-medium tracking-tight">{value}</dd>
      {sub ? <dd className="truncate text-2xs text-ink-soft" title={sub}>{sub}</dd> : null}
    </div>
  );
}

function Fact({ term, value, sub }: { term: string; value: string; sub?: string }) {
  return (
    <div>
      <dt className="caps">{term}</dt>
      <dd className="font-mono text-base">{value}</dd>
      {sub ? <dd className="text-2xs text-ink-soft">{sub}</dd> : null}
    </div>
  );
}
