"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";

const NAV = [
  { href: "/postings", label: "Inbox" },
  { href: "/policies", label: "Policies" },
  { href: "/eval", label: "Evaluation" },
  { href: "/runs", label: "Runs" },
];

export function Masthead() {
  const pathname = usePathname();
  const stats = useQuery({ queryKey: ["stats"], queryFn: api.stats, refetchInterval: 10_000 });
  const s = stats.data;

  return (
    <header className="sticky top-0 z-20 border-b border-rule-strong bg-paper/95 backdrop-blur">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-x-6 gap-y-2 px-4 py-2.5 sm:px-6">
        <Link href="/postings" className="flex items-baseline gap-2">
          <span className="font-mono text-sm font-semibold tracking-[0.18em]">CASE DESK</span>
          <span className="hidden text-xs text-ink-faint sm:inline">recruitment fraud · policy labeling</span>
        </Link>
        <nav className="flex items-center gap-1">
          {NAV.map((item) => {
            const active = pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`px-2.5 py-1 text-sm ${active ? "border-b-2 border-ink font-medium text-ink" : "text-ink-soft hover:text-ink"}`}
              >
                {item.label}
                {item.href === "/postings" && s ? (
                  <span className="ml-1.5 font-mono text-2xs text-review" title="NEEDS_REVIEW queue">
                    {s.needs_review_queue}
                  </span>
                ) : null}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto flex items-center gap-4 font-mono text-2xs text-ink-soft">
          {s ? (
            <>
              <Link href="/policies" className="border border-ink px-1.5 py-0.5 text-ink" title="Active policy version">
                POLICY {s.active_policy_version ?? "—"} ACTIVE
              </Link>
              <span title="Postings with a label / loaded">
                {s.labeled.toLocaleString()} / {s.postings.toLocaleString()} labeled
              </span>
              {s.stale > 0 ? <span title="Labels from an older policy version">{s.stale} stale</span> : null}
              {s.active_runs > 0 ? (
                <Link href="/runs" className="underline">
                  {s.active_runs} run{s.active_runs > 1 ? "s" : ""} active
                </Link>
              ) : null}
            </>
          ) : stats.isError ? (
            <span className="text-violating">API unreachable</span>
          ) : null}
        </div>
      </div>
    </header>
  );
}
