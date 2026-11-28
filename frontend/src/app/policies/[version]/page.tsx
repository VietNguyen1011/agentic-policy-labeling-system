"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { LabelPill } from "@/components/LabelPill";
import { PolicyDiff } from "@/components/PolicyDiff";
import { PolicyEditor } from "@/components/PolicyEditor";
import { SectionChip } from "@/components/SectionChip";
import { api, ApiError, type PolicyDoc, type PolicyVersionOut } from "@/lib/api";
import { usd } from "@/lib/format";
import { useConfig } from "@/lib/hooks";

export default function PolicyVersionPage() {
  const { version } = useParams<{ version: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const config = useConfig();
  const policyId = config.data?.policy_id;

  const row = useQuery({ queryKey: ["policy", policyId, version], queryFn: () => api.version(policyId!, version), enabled: Boolean(policyId) });
  const [errors, setErrors] = useState<ApiError["errors"]>();
  const save = useMutation({
    mutationFn: (content: PolicyDoc | string) => api.updateDraft(row.data!.id, content),
    onSuccess: (updated) => {
      setErrors(undefined);
      queryClient.setQueryData(["policy", policyId, version], updated);
      queryClient.invalidateQueries({ queryKey: ["diff"] });
      queryClient.invalidateQueries({ queryKey: ["prompt"] });
    },
    onError: (error) => setErrors((error as ApiError).errors ?? [{ loc: [], msg: (error as Error).message }]),
  });
  const newDraft = useMutation({
    mutationFn: () => api.createDraft(policyId!, { from_version: row.data!.version ?? String(row.data!.id) }),
    onSuccess: (draft) => router.push(`/policies/${draft.id}`),
  });
  const activate = useMutation({
    mutationFn: () => api.activate(policyId!, row.data!.version!),
    onSuccess: () => queryClient.invalidateQueries(),
  });
  const discard = useMutation({
    mutationFn: () => api.deleteDraft(row.data!.id),
    onSuccess: () => router.push("/policies"),
  });

  if (row.isLoading || !row.data) return <p className="py-8 text-sm text-ink-faint">{row.isError ? "Version not found." : "Loading…"}</p>;
  const v = row.data;
  const isDraft = v.status === "draft";

  return (
    <div className="pt-4">
      <div className="mb-4 flex flex-wrap items-center gap-3 border-b border-rule pb-3">
        <Link href="/policies" className="text-sm text-ink-soft hover:text-ink">
          ← Versions
        </Link>
        <h1 className="font-mono text-lg font-semibold">{v.version ?? `draft #${v.id}`}</h1>
        <span className="text-sm text-ink-soft">{v.content.title}</span>
        {v.is_active ? <span className="border border-ink bg-ink px-1.5 font-mono text-2xs text-paper">ACTIVE</span> : <span className="border border-rule px-1.5 font-mono text-2xs text-ink-soft">{v.status.toUpperCase()}</span>}
        <span className="font-mono text-2xs text-ink-faint" title="sha256 of the canonical content">
          #{v.content_hash.slice(0, 10)}
        </span>
        <div className="ml-auto flex gap-2">
          {!isDraft ? (
            <button type="button" className="btn-quiet" onClick={() => newDraft.mutate()} disabled={newDraft.isPending}>
              New draft from {v.version}
            </button>
          ) : (
            <button type="button" className="btn-quiet" onClick={() => discard.mutate()}>
              Discard draft
            </button>
          )}
          {!isDraft && !v.is_active ? (
            <button type="button" className="btn" onClick={() => activate.mutate()} disabled={activate.isPending} title="Instant rollback: labels are already versioned">
              Activate {v.version}
            </button>
          ) : null}
        </div>
      </div>

      <div className="grid gap-8 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <PolicyEditor doc={v.content} yaml={v.yaml} readOnly={!isDraft} saving={save.isPending} errors={errors} onSave={(c) => save.mutate(c)} />
        <aside className="min-w-0 space-y-6">
          {isDraft && policyId ? (
            <>
              <DiffPanel policyId={policyId} draft={v} />
              <PromptPanel versionId={v.id} />
              <DryRunPanel draft={v} />
              <PublishPanel policyId={policyId} draft={v} />
            </>
          ) : (
            <PromptPanel versionId={v.id} />
          )}
        </aside>
      </div>
    </div>
  );
}

function Panel({ title, children, right }: { title: string; children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <section>
      <div className="mb-2 flex items-baseline justify-between border-b border-ink pb-1">
        <h2 className="text-sm font-semibold">{title}</h2>
        {right}
      </div>
      {children}
    </section>
  );
}

function DiffPanel({ policyId, draft }: { policyId: string; draft: PolicyVersionOut }) {
  const diff = useQuery({ queryKey: ["diff", draft.id, draft.content_hash], queryFn: () => api.diff(policyId, "active", String(draft.id)) });
  return <Panel title="Diff vs active">{diff.data ? <PolicyDiff diff={diff.data} /> : <p className="text-xs text-ink-faint">Loading…</p>}</Panel>;
}

function PromptPanel({ versionId }: { versionId: number }) {
  const [open, setOpen] = useState(false);
  const prompt = useQuery({ queryKey: ["prompt", versionId], queryFn: () => api.prompt(versionId), enabled: open });
  return (
    <Panel
      title="Preview prompt"
      right={
        <button type="button" className="text-xs underline" onClick={() => setOpen((o) => !o)}>
          {open ? "hide" : "show exactly what the model reads"}
        </button>
      }
    >
      {open ? (
        prompt.data ? (
          <>
            <p className="mb-1 font-mono text-2xs text-ink-soft">system prompt · ~{prompt.data.tokens} tokens · cacheable per version</p>
            <pre className="max-h-[480px] overflow-auto whitespace-pre-wrap border border-rule bg-paper-card p-2 font-mono text-[11px] leading-relaxed">{prompt.data.prompt}</pre>
          </>
        ) : (
          <p className="text-xs text-ink-faint">Rendering…</p>
        )
      ) : (
        <p className="text-xs text-ink-soft">Rendered from this version with the same template the agent uses.</p>
      )}
    </Panel>
  );
}

function DryRunPanel({ draft }: { draft: PolicyVersionOut }) {
  const config = useConfig();
  const [sample, setSample] = useState(20);
  const [profile, setProfile] = useState<string>("");
  const [runId, setRunId] = useState<number | null>(null);
  const start = useMutation({
    mutationFn: () => api.dryRun(draft.id, sample, profile || undefined),
    onSuccess: (r) => setRunId(r.run_id),
  });
  const report = useQuery({
    queryKey: ["flips", runId],
    queryFn: () => api.flips(runId!),
    enabled: runId !== null,
    refetchInterval: (q) => (q.state.data?.run.status === "done" ? false : 2000),
  });
  const order = draft.content.sections.map((s) => s.id);
  const r = report.data;
  return (
    <Panel title="Dry run (dev sample only)">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <input className="field w-20 font-mono" type="number" min={1} max={300} value={sample} onChange={(e) => setSample(Number(e.target.value))} />
        <span className="text-xs text-ink-soft">dev postings with</span>
        <select className="field w-36" value={profile} onChange={(e) => setProfile(e.target.value)}>
          <option value="">{config.data?.default_model_profile ?? "default"} (default)</option>
          {Object.keys(config.data?.model_profiles ?? {}).map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <button type="button" className="btn" disabled={start.isPending} onClick={() => start.mutate()}>
          Run
        </button>
      </div>
      {start.error ? <p className="mt-2 text-xs text-violating">{(start.error as Error).message}</p> : null}
      {r ? (
        <div className="mt-3 space-y-2">
          <p className="font-mono text-2xs text-ink-soft">
            run {r.run.id}: {r.run.done + r.run.failed}/{r.run.total} · {r.run.status} · {usd(r.cost_usd)} · flips:{" "}
            {Object.entries(r.flip_counts).map(([k, n]) => `${k} ${n}`).join(", ") || "none"}
          </p>
          {r.flips.length ? (
            <table className="ledger w-full text-xs">
              <thead>
                <tr>
                  <th>Job</th>
                  <th>Active</th>
                  <th>Draft</th>
                </tr>
              </thead>
              <tbody>
                {r.flips.map((f) => (
                  <tr key={f.job_id}>
                    <td className="max-w-0">
                      <Link href={`/postings/${f.job_id}`} className="font-mono underline-offset-2 hover:underline">
                        {f.job_id}
                      </Link>
                      <div className="truncate text-ink-soft">{f.title}</div>
                    </td>
                    <td>
                      <LabelPill label={f.before} /> <span className="font-mono">{f.before_sections.join(" ")}</span>
                    </td>
                    <td>
                      <LabelPill label={f.after} />{" "}
                      {f.after_sections.map((sid) => (
                        <SectionChip key={sid} id={sid} order={order} />
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </div>
      ) : null}
    </Panel>
  );
}

function PublishPanel({ policyId, draft }: { policyId: string; draft: PolicyVersionOut }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [note, setNote] = useState(draft.change_note ?? "");
  const [relabel, setRelabel] = useState<"none" | "affected" | "all">("affected");
  const [scope, setScope] = useState("labeled");
  const plan = useQuery({
    queryKey: ["relabel-plan", draft.id, draft.content_hash, relabel],
    queryFn: () => api.relabelPlan(policyId, draft.id, relabel === "none" ? "affected" : relabel),
  });
  const publish = useMutation({
    mutationFn: () => api.publish(draft.id, { change_note: note || undefined, relabel, scope }),
    onSuccess: (out) => {
      queryClient.invalidateQueries();
      router.push(out.relabel_run_id ? `/runs?highlight=${out.relabel_run_id}` : `/policies/${out.version.version}`);
    },
  });
  return (
    <Panel title="Publish">
      <div className="space-y-3 text-sm">
        <label className="block">
          <span className="caps">Change note</span>
          <input className="field" value={note} onChange={(e) => setNote(e.target.value)} placeholder="What changed and why" />
        </label>
        <fieldset>
          <legend className="caps mb-1">Re-label existing postings</legend>
          {(
            [
              ["none", "No — new traffic only; old labels show as stale"],
              ["affected", "Affected only — scoped by the diff (cheapest correct option)"],
              ["all", "All — full re-label of the scope"],
            ] as const
          ).map(([value, text]) => (
            <label key={value} className="flex items-start gap-2 py-0.5 text-xs">
              <input type="radio" name="relabel" checked={relabel === value} onChange={() => setRelabel(value)} className="mt-0.5" />
              {text}
            </label>
          ))}
        </fieldset>
        {relabel !== "none" ? (
          <label className="block">
            <span className="caps">Scope</span>
            <select className="field" value={scope} onChange={(e) => setScope(e.target.value)}>
              <option value="labeled">Postings labeled under the active version (eval ids excluded)</option>
              <option value="dev_sample">Dev sample (300)</option>
              <option value="demo_v2">Policy-v2 demo set</option>
            </select>
          </label>
        ) : null}
        {plan.data && relabel !== "none" ? (
          <p className="border-l-2 border-ink pl-2 text-xs text-ink-soft">
            Plan: <span className="font-mono font-semibold text-ink">{plan.data.plan.strategy}</span> — {plan.data.plan.reason}.{" "}
            {scope === "labeled" ? `${plan.data.labeled_postings_in_scope} postings in scope.` : null}{" "}
            {plan.data.plan.strategy === "section_check"
              ? "Each posting gets one short single-section question; only MATCH/INSUFFICIENT answers get a full re-label."
              : plan.data.plan.strategy === "decide_only"
                ? "No LLM call: decision rules are re-applied to stored section results."
                : null}
          </p>
        ) : null}
        <button type="button" className="btn" disabled={publish.isPending} onClick={() => publish.mutate()}>
          Publish and activate
        </button>
        {publish.error ? (
          <ul className="text-xs text-violating">
            <li>{(publish.error as ApiError).message}</li>
            {(publish.error as ApiError).errors?.map((e, i) => (
              <li key={i} className="font-mono">
                {e.loc.join(".")}: {e.msg}
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </Panel>
  );
}
