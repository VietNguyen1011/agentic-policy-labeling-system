"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DecisionPanel } from "@/components/DecisionPanel";
import { EvidenceText } from "@/components/EvidenceText";
import { LabelPill } from "@/components/LabelPill";
import { SectionChip } from "@/components/SectionChip";
import { TraceTimeline } from "@/components/TraceTimeline";
import { api, ApiError, type EvidenceSpan, type PostingDetail } from "@/lib/api";
import { ago, FIELD_LABELS } from "@/lib/format";
import { readInboxOrder, useConfig, useHotkeys, usePolicyVersion } from "@/lib/hooks";

const FIELDS = ["title", "company_profile", "description", "requirements", "benefits"];

export default function DecisionPage() {
  return (
    <Suspense fallback={<p className="py-8 text-sm text-ink-faint">Loading…</p>}>
      <Decision />
    </Suspense>
  );
}

function Decision() {
  const { jobId: rawId } = useParams<{ jobId: string }>();
  const jobId = decodeURIComponent(rawId);
  const search = useSearchParams();
  const labelId = search.get("label_id") ? Number(search.get("label_id")) : undefined;
  const router = useRouter();
  const config = useConfig();
  const [tab, setTab] = useState<"trace" | "history" | "review">("trace");
  const focusIndex = useRef(-1);

  const detail = useQuery({
    queryKey: ["posting", jobId, labelId],
    queryFn: () => api.posting(jobId, labelId),
    refetchInterval: (q) => (q.state.data && !q.state.data.current ? 5_000 : false),
  });
  const d = detail.data;
  const result = d?.current ?? null;
  const policyVersion = result?.policy_version?.startsWith("draft-") ? result.policy_version.slice(6) : result?.policy_version;
  const policy = usePolicyVersion(policyVersion ?? "active");
  const order = (policy.data?.content.sections ?? []).map((s) => s.id);

  const spansByField = useMemo(() => {
    const map: Record<string, EvidenceSpan[]> = {};
    for (const section of result?.section_results ?? []) for (const span of section.spans) (map[span.field] ??= []).push(span);
    return map;
  }, [result]);

  const scrollToQuote = useCallback((key: string) => {
    const el = document.getElementById(`ev-${key}`);
    document.querySelectorAll("mark.evidence.is-focused").forEach((m) => m.classList.remove("is-focused"));
    if (el) {
      el.classList.add("is-focused");
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, []);

  const inbox = typeof window !== "undefined" ? readInboxOrder() : { jobIds: [], search: "" };
  const position = inbox.jobIds.indexOf(jobId);
  const go = (delta: number) => {
    const next = inbox.jobIds[position + delta];
    if (next) router.push(`/postings/${encodeURIComponent(next)}`);
  };

  const hotkeys = useMemo(
    () => ({
      "[": () => go(-1),
      "]": () => go(1),
      e: () => {
        const marks = Array.from(document.querySelectorAll<HTMLElement>("mark.evidence[data-evidence]"));
        if (!marks.length) return;
        focusIndex.current = (focusIndex.current + 1) % marks.length;
        scrollToQuote(marks[focusIndex.current].dataset.evidence!);
      },
      Escape: () => router.push(`/postings${inbox.search ? `?${inbox.search}` : ""}`),
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [position, inbox.search, scrollToQuote],
  );
  useHotkeys(hotkeys);
  useEffect(() => {
    focusIndex.current = -1;
  }, [jobId, labelId]);

  if (detail.isLoading) return <p className="py-8 text-sm text-ink-faint">Loading {jobId}…</p>;
  if (detail.isError || !d) return <p className="py-8 text-sm text-violating">Could not load posting {jobId}.</p>;

  const jaeger = config.data?.jaeger_ui_url;
  return (
    <div className="pt-4">
      <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-rule pb-3">
        <Link href={`/postings${inbox.search ? `?${inbox.search}` : ""}`} className="text-sm text-ink-soft hover:text-ink">
          ← Inbox
        </Link>
        <span className="font-mono text-sm">job {d.job_id}</span>
        <span className="font-mono text-2xs text-ink-faint">{d.split} split · {d.source}</span>
        {d.gold_fraudulent !== null && d.gold_fraudulent !== undefined ? (
          <span className="border border-rule px-1.5 py-0.5 font-mono text-2xs text-ink-soft" title="The dataset's binary label. Shown for dev/eval items only; never used by the agent.">
            dataset label: {d.gold_fraudulent ? "fraudulent" : "legitimate"}
          </span>
        ) : null}
        {labelId ? (
          <Link href={`/postings/${encodeURIComponent(jobId)}`} className="border border-ink px-1.5 py-0.5 font-mono text-2xs">
            viewing label {labelId} · back to current
          </Link>
        ) : null}
        <span className="ml-auto flex items-center gap-2 text-xs text-ink-soft">
          {position >= 0 ? (
            <>
              <button type="button" className="btn-quiet" disabled={position <= 0} onClick={() => go(-1)}>
                <span className="kbd">[</span> prev
              </button>
              <span className="font-mono">
                {position + 1}/{inbox.jobIds.length}
              </span>
              <button type="button" className="btn-quiet" disabled={position >= inbox.jobIds.length - 1} onClick={() => go(1)}>
                next <span className="kbd">]</span>
              </button>
            </>
          ) : null}
          <span>
            <span className="kbd">e</span> next evidence
          </span>
        </span>
      </div>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <article className="min-w-0">
          <MetadataStrip detail={d} />
          <h1 className="mt-4 text-2xl font-semibold leading-snug tracking-tight">
            <EvidenceText text={d.fields.title} spans={spansByField.title ?? []} order={order} />
          </h1>
          {FIELDS.slice(1).map((field) => (
            <section key={field} className="mt-5">
              <h2 className="caps mb-1 border-b border-rule pb-0.5">{FIELD_LABELS[field]}</h2>
              <div className="text-[15px] leading-7">
                <EvidenceText text={d.fields[field]} spans={spansByField[field] ?? []} order={order} />
              </div>
            </section>
          ))}
        </article>

        <aside className="min-w-0 lg:sticky lg:top-16 lg:max-h-[calc(100vh-5rem)] lg:overflow-y-auto lg:pr-1">
          {result ? (
            <DecisionPanel result={result} policy={policy.data?.content} stale={d.stale} activeVersion={d.active_policy_version} onQuote={scrollToQuote} />
          ) : (
            <NoDecision detail={d} />
          )}

          <div className="mt-6">
            <div className="flex items-center gap-1 border-b border-rule">
              {(["trace", "history", "review"] as const).map((t) => (
                <button key={t} type="button" onClick={() => setTab(t)} className={`-mb-px px-3 py-1.5 text-sm capitalize ${tab === t ? "border-b-2 border-ink font-medium" : "text-ink-soft hover:text-ink"}`}>
                  {t}
                  {t === "history" ? <span className="ml-1 font-mono text-2xs text-ink-faint">{d.history.length}</span> : null}
                  {t === "review" && d.reviews.length ? <span className="ml-1 font-mono text-2xs text-ink-faint">{d.reviews.length}</span> : null}
                </button>
              ))}
              {jaeger && d.current_trace_id ? (
                <a className="ml-auto pb-1 font-mono text-2xs underline" href={`${jaeger}/trace/${d.current_trace_id}`} target="_blank" rel="noreferrer" title={d.current_trace_id}>
                  Open trace ↗
                </a>
              ) : d.current_trace_id ? (
                <span className="ml-auto pb-1 font-mono text-2xs text-ink-faint" title="Set JAEGER_UI_URL and run `make up-obs` to open traces">
                  trace {d.current_trace_id.slice(0, 8)}…
                </span>
              ) : null}
            </div>
            <div className="pt-3">
              {tab === "trace" ? <TraceTimeline steps={result?.trace ?? []} /> : null}
              {tab === "history" ? <History detail={d} activeLabelId={d.current_label_id} order={order} /> : null}
              {tab === "review" ? <Review detail={d} order={order} /> : null}
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}

function MetadataStrip({ detail }: { detail: PostingDetail }) {
  const m = detail.metadata;
  const flag = (v: unknown) => (v === true ? "yes" : v === false ? "no" : "?");
  const items: [string, string][] = [
    ["Location", String(m.location || "—")],
    ["Salary", String(m.salary_range || "not stated")],
    ["Type", String(m.employment_type || "—")],
    ["Experience", String(m.required_experience || "—")],
    ["Industry", String(m.industry || "—")],
    ["Logo", flag(m.has_company_logo)],
    ["Remote", flag(m.telecommuting)],
    ["Screening Qs", flag(m.has_questions)],
  ];
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-1 border-y border-rule bg-paper-card px-3 py-2 sm:grid-cols-4">
      {items.map(([term, value]) => (
        <div key={term} className="min-w-0">
          <dt className="caps">{term}</dt>
          <dd className="truncate font-mono text-xs" title={value}>
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function NoDecision({ detail }: { detail: PostingDetail }) {
  const queryClient = useQueryClient();
  const relabel = useMutation({
    mutationFn: () => api.relabel([detail.job_id]),
    onSuccess: () => setTimeout(() => queryClient.invalidateQueries({ queryKey: ["posting", detail.job_id] }), 1500),
  });
  const pending = detail.history.find((h) => h.status === "PENDING");
  return (
    <div className="border border-dashed border-rule p-4 text-sm">
      <p className="font-medium">{pending ? "Labeling in progress…" : "Not labeled yet."}</p>
      <p className="mt-1 text-ink-soft">
        {detail.split === "eval" ? "Eval postings are labeled only by the evaluation run (scripts/run_eval.py)." : "Queue it on the batch queue with the default model profile."}
      </p>
      {detail.split !== "eval" && !pending ? (
        <button type="button" className="btn mt-3" disabled={relabel.isPending} onClick={() => relabel.mutate()}>
          Label now
        </button>
      ) : null}
      {relabel.error ? <p className="mt-2 text-xs text-violating">{(relabel.error as ApiError).message}</p> : null}
    </div>
  );
}

function History({ detail, activeLabelId, order }: { detail: PostingDetail; activeLabelId: number | null | undefined; order: string[] }) {
  const done = [...detail.history].filter((h) => h.status === "DONE").reverse();
  const flipped = new Set<number>();
  done.forEach((h, i) => {
    if (i > 0 && done[i - 1].label !== h.label) flipped.add(h.label_id);
  });
  return (
    <table className="ledger w-full text-xs">
      <thead>
        <tr>
          <th>Policy</th>
          <th>Label</th>
          <th>Sections</th>
          <th>Profile · run</th>
          <th className="text-right">When</th>
        </tr>
      </thead>
      <tbody>
        {detail.history.map((h) => (
          <tr key={h.label_id} className={h.label_id === activeLabelId ? "bg-paper-deep" : ""}>
            <td className="font-mono">
              <Link href={`/postings/${encodeURIComponent(detail.job_id)}?label_id=${h.label_id}`} className="underline-offset-2 hover:underline">
                {h.policy_version}
              </Link>
              {flipped.has(h.label_id) ? <span className="ml-1 font-semibold" title="Label changed from the previous decision">↺ flip</span> : null}
            </td>
            <td>{h.status === "DONE" ? <LabelPill label={h.label} /> : <span className="font-mono text-2xs">{h.status}</span>}</td>
            <td>
              <div className="flex flex-wrap gap-1">
                {h.policy_sections.map((sid) => (
                  <SectionChip key={sid} id={sid} order={order} />
                ))}
              </div>
            </td>
            <td className="font-mono text-2xs text-ink-soft">
              {h.model_profile}
              {h.run_kind ? ` · ${h.run_kind} #${h.run_id}` : " · realtime"}
            </td>
            <td className="text-right font-mono text-2xs text-ink-soft">{ago(h.created_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Review({ detail, order }: { detail: PostingDetail; order: string[] }) {
  const queryClient = useQueryClient();
  const [decision, setDecision] = useState<"VIOLATING" | "ALLOWED">("VIOLATING");
  const [sections, setSections] = useState<string[]>(detail.current?.policy_sections ?? []);
  const [note, setNote] = useState("");
  const submit = useMutation({
    mutationFn: () => api.review(detail.current_label_id!, { decision, sections: decision === "ALLOWED" ? [] : sections, note: note || undefined }),
    onSuccess: () => {
      setNote("");
      queryClient.invalidateQueries({ queryKey: ["posting", detail.job_id] });
    },
  });
  if (!detail.current_label_id) return <p className="text-sm text-ink-faint">Nothing to review yet.</p>;
  return (
    <div className="space-y-4">
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          submit.mutate();
        }}
      >
        <p className="text-xs text-ink-soft">An override is stored next to the label (never replaces it) and feeds the reviewed golden set and override-rate monitoring.</p>
        <div className="flex gap-2">
          {(["VIOLATING", "ALLOWED"] as const).map((value) => (
            <label key={value} className={`flex cursor-pointer items-center gap-2 border px-2 py-1 ${decision === value ? "border-ink" : "border-rule"}`}>
              <input type="radio" name="decision" checked={decision === value} onChange={() => setDecision(value)} />
              <LabelPill label={value} />
            </label>
          ))}
        </div>
        {decision === "VIOLATING" ? (
          <div className="flex flex-wrap gap-2">
            {order.map((sid) => (
              <label key={sid} className="flex items-center gap-1 text-xs">
                <input type="checkbox" checked={sections.includes(sid)} onChange={(e) => setSections(e.target.checked ? [...sections, sid] : sections.filter((s) => s !== sid))} />
                <SectionChip id={sid} order={order} />
              </label>
            ))}
          </div>
        ) : null}
        <textarea className="field min-h-[60px]" placeholder="Why? (what the agent missed or over-read)" value={note} onChange={(e) => setNote(e.target.value)} />
        <button type="submit" className="btn" disabled={submit.isPending}>
          Record review
        </button>
      </form>
      {detail.reviews.length ? (
        <ul className="divide-y divide-rule border-t border-rule text-xs">
          {detail.reviews.map((r) => (
            <li key={r.id} className="flex items-baseline gap-2 py-1.5">
              <LabelPill label={r.decision} />
              <span className="font-mono">{r.sections.join(", ")}</span>
              <span className="flex-1 text-ink-soft">{r.note}</span>
              <span className="font-mono text-2xs text-ink-faint">
                {r.reviewer} · {ago(r.created_at)}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
