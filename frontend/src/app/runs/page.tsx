"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { api } from "@/lib/api";
import { ago } from "@/lib/format";

export default function RunsPage() {
  return (
    <Suspense fallback={null}>
      <Runs />
    </Suspense>
  );
}

function Runs() {
  const highlight = Number(useSearchParams().get("highlight") ?? 0);
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => api.runs(), refetchInterval: 2000 });
  return (
    <div className="max-w-6xl pt-5">
      <h1 className="text-xl font-semibold tracking-tight">Runs</h1>
      <p className="mb-4 text-xs text-ink-soft">
        Batch, backfill (re-label), eval and dry-run work. Bulk queues are served by their own worker so they never delay realtime labels.
      </p>
      <table className="ledger w-full text-sm">
        <thead>
          <tr>
            <th className="w-14">Run</th>
            <th className="w-24">Kind</th>
            <th className="w-28">Policy · profile</th>
            <th>Progress</th>
            <th className="w-48">Details</th>
            <th className="w-24 text-right">Started</th>
          </tr>
        </thead>
        <tbody>
          {(runs.data ?? []).map((run) => {
            const finished = run.done + run.failed;
            const share = run.total ? finished / run.total : 1;
            const params = run.params as Record<string, unknown>;
            return (
              <tr key={run.id} className={run.id === highlight ? "bg-paper-deep" : ""}>
                <td className="font-mono">#{run.id}</td>
                <td className="font-mono text-xs uppercase">{run.kind}</td>
                <td className="font-mono text-xs">
                  {run.policy_version}
                  <div className="text-ink-soft">{run.model_profile}</div>
                </td>
                <td>
                  <div className="flex items-center gap-2">
                    <div className="relative h-1.5 flex-1 bg-rule">
                      <div className="absolute inset-y-0 left-0 rounded-r-sm bg-ink" style={{ width: `${share * 100}%` }} />
                    </div>
                    <span className="w-28 text-right font-mono text-2xs">
                      {finished}/{run.total}
                      {run.failed ? <span className="ml-1">({run.failed} failed)</span> : null}
                    </span>
                  </div>
                  <div className="mt-0.5 font-mono text-2xs text-ink-soft">{run.status}</div>
                </td>
                <td className="text-xs text-ink-soft">
                  {params.strategy ? <div>strategy: <span className="font-mono text-ink">{String(params.strategy)}</span></div> : null}
                  {params.scope ? <div>scope: {String(params.scope)}</div> : null}
                  {params.purpose ? <div>{String(params.purpose)}</div> : null}
                  {run.kind === "eval" ? (
                    <Link className="underline" href="/eval">
                      report →
                    </Link>
                  ) : null}
                  {run.kind === "dry_run" || run.kind === "backfill" ? (
                    <Link className="underline" href={`/postings?run_id=${run.id}`}>
                      labels →
                    </Link>
                  ) : null}
                </td>
                <td className="text-right font-mono text-2xs text-ink-soft">{ago(run.created_at)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
