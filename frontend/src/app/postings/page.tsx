"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ConfidenceMeter } from "@/components/ConfidenceMeter";
import { FilterBar, type Filters } from "@/components/FilterBar";
import { LabelPill } from "@/components/LabelPill";
import { SectionChip } from "@/components/SectionChip";
import { api } from "@/lib/api";
import { ago, decodeEntities } from "@/lib/format";
import { saveInboxOrder, useConfig, useHotkeys, usePolicyVersion } from "@/lib/hooks";

const FILTER_KEYS = ["label", "section", "policy_version", "split", "gold", "min_conf", "max_conf", "q", "stale", "disagreement", "run_id", "sort", "page"];

export default function InboxPage() {
  return (
    <Suspense fallback={<p className="py-8 text-sm text-ink-faint">Loading…</p>}>
      <Inbox />
    </Suspense>
  );
}

function Inbox() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const filters: Filters = useMemo(() => Object.fromEntries(FILTER_KEYS.map((k) => [k, params.get(k) ?? undefined])), [params]);
  const page = Number(filters.page ?? 1);
  const searchRef = useRef<HTMLInputElement>(null);
  const [cursor, setCursor] = useState(0);
  const [q, setQ] = useState(filters.q ?? "");

  const setFilters = useCallback(
    (patch: Filters) => {
      const next = new URLSearchParams(params.toString());
      for (const [key, value] of Object.entries(patch)) {
        if (value === undefined || value === "") next.delete(key);
        else next.set(key, value);
      }
      if (!("page" in patch)) next.delete("page");
      router.replace(`${pathname}?${next.toString()}`, { scroll: false });
      setCursor(0);
    },
    [params, pathname, router],
  );

  useConfig();
  const active = usePolicyVersion("active");
  const versions = useQuery({ queryKey: ["versions"], queryFn: async () => api.versions((await api.config()).policy_id) });
  const list = useQuery({
    queryKey: ["postings", filters],
    queryFn: () => api.postings({ ...filters, page, page_size: 50 }),
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
  });

  const items = list.data?.items ?? [];
  const sections = active.data?.content.sections ?? [];
  const order = sections.map((s) => s.id);

  useEffect(() => {
    if (items.length) saveInboxOrder(items.map((i) => i.job_id), params.toString());
  }, [items, params]);

  useEffect(() => {
    document.getElementById(`row-${cursor}`)?.scrollIntoView({ block: "nearest" });
  }, [cursor]);

  const open = (jobId: string) => router.push(`/postings/${encodeURIComponent(jobId)}${filters.run_id ? `?from_run=${filters.run_id}` : ""}`);
  const hotkeys = useMemo(
    () => ({
      j: () => setCursor((c) => Math.min(items.length - 1, c + 1)),
      k: () => setCursor((c) => Math.max(0, c - 1)),
      Enter: () => items[cursor] && open(items[cursor].job_id),
      "/": () => searchRef.current?.focus(),
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [items, cursor],
  );
  useHotkeys(hotkeys);

  const total = list.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / 50));

  return (
    <div className="grid gap-6 pt-5 lg:grid-cols-[240px_1fr]">
      <FilterBar
        filters={filters}
        counts={list.data?.counts ?? {}}
        sectionCounts={list.data?.section_counts ?? {}}
        sections={sections}
        versions={(versions.data ?? []).map((v) => v.version).filter((v): v is string => Boolean(v))}
        onChange={setFilters}
      />

      <section className="min-w-0">
        <div className="mb-3 flex flex-wrap items-end gap-3">
          <div>
            <h1 className="text-xl font-semibold tracking-tight">Inbox</h1>
            <p className="text-xs text-ink-soft">
              {total.toLocaleString()} postings · {filters.sort && filters.sort !== "queue" ? `sorted by ${filters.sort}` : "work-queue order: needs review first, least confident first"}
            </p>
          </div>
          <form
            className="ml-auto flex items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              setFilters({ q: q || undefined });
            }}
          >
            <input ref={searchRef} className="field w-64" placeholder="Search title, company, text or job id" value={q} onChange={(e) => setQ(e.target.value)} />
            <span className="kbd">/</span>
            <select className="field w-40" value={filters.sort ?? "queue"} onChange={(e) => setFilters({ sort: e.target.value === "queue" ? undefined : e.target.value })}>
              <option value="queue">Work queue</option>
              <option value="newest">Newest label</option>
              <option value="confidence">Least confident</option>
              <option value="confidence_desc">Most confident</option>
            </select>
          </form>
        </div>

        <div className="overflow-x-auto border-t border-ink">
          <table className="ledger w-full text-sm">
            <thead>
              <tr>
                <th className="w-20">Job</th>
                <th>Posting</th>
                <th className="w-32">Label</th>
                <th className="w-36">Sections</th>
                <th className="w-28">Confidence</th>
                <th className="w-12">Tier</th>
                <th className="w-24">Policy</th>
                <th className="w-20 text-right">Labeled</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item, i) => {
                const current = item.current;
                return (
                  <tr
                    key={item.job_id}
                    id={`row-${i}`}
                    onClick={() => open(item.job_id)}
                    onMouseEnter={() => setCursor(i)}
                    className={`cursor-pointer ${i === cursor ? "bg-paper-deep shadow-[inset_3px_0_0_#1c1b18]" : ""}`}
                  >
                    <td className="font-mono text-xs text-ink-soft">
                      <Link href={`/postings/${encodeURIComponent(item.job_id)}`} onClick={(e) => e.stopPropagation()} className="hover:underline">
                        {item.job_id}
                      </Link>
                      <div className="text-2xs text-ink-faint">{item.split}</div>
                    </td>
                    <td className="max-w-0">
                      <div className="truncate font-medium">{decodeEntities(item.title)}</div>
                      <div className="truncate text-xs text-ink-soft">
                        {item.company ? decodeEntities(item.company) : <span className="italic text-ink-faint">no company profile</span>}
                        {item.location ? <span className="text-ink-faint"> · {item.location}</span> : null}
                      </div>
                    </td>
                    <td>
                      <LabelPill label={current?.label} />
                    </td>
                    <td>
                      <div className="flex flex-wrap gap-1">
                        {(current?.policy_sections ?? []).map((sid) => (
                          <SectionChip key={sid} id={sid} order={order} title={sections.find((s) => s.id === sid)?.title} />
                        ))}
                      </div>
                    </td>
                    <td>
                      <ConfidenceMeter value={current?.confidence} />
                    </td>
                    <td className="font-mono text-xs">{current?.tier_used ?? "—"}</td>
                    <td className="font-mono text-xs">
                      {current?.policy_version ?? "—"}
                      {current?.stale ? <span className="ml-1 border border-dashed border-review px-0.5 text-2xs text-review">stale</span> : null}
                    </td>
                    <td className="text-right font-mono text-2xs text-ink-soft">{ago(current?.created_at)}</td>
                  </tr>
                );
              })}
              {!items.length && !list.isLoading ? (
                <tr>
                  <td colSpan={8} className="py-10 text-center text-sm text-ink-soft">
                    {list.isError ? (
                      "Could not reach the API."
                    ) : !filters.label && (list.data?.counts.UNLABELED ?? 0) > 0 && Object.keys(list.data?.counts ?? {}).length === 1 ? (
                      <>
                        Nothing is labeled yet.{" "}
                        <button type="button" className="underline" onClick={() => setFilters({ label: "UNLABELED" })}>
                          Show the {list.data?.counts.UNLABELED.toLocaleString()} unlabeled postings
                        </button>{" "}
                        and label one from its page, or run <code className="font-mono">make eval</code>.
                      </>
                    ) : (
                      "No postings match these filters."
                    )}
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>

        <div className="mt-3 flex items-center gap-3 text-xs text-ink-soft">
          <button type="button" className="btn-quiet" disabled={page <= 1} onClick={() => setFilters({ page: String(page - 1) })}>
            ← Prev
          </button>
          <span className="font-mono">
            page {page} / {pages}
          </span>
          <button type="button" className="btn-quiet" disabled={page >= pages} onClick={() => setFilters({ page: String(page + 1) })}>
            Next →
          </button>
          <span className="ml-auto hidden gap-3 sm:flex">
            <span><span className="kbd">j</span> <span className="kbd">k</span> move</span>
            <span><span className="kbd">enter</span> open</span>
            <span><span className="kbd">/</span> search</span>
          </span>
        </div>
      </section>
    </div>
  );
}
