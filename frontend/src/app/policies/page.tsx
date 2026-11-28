"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { ago } from "@/lib/format";
import { useConfig } from "@/lib/hooks";

export default function PoliciesPage() {
  const router = useRouter();
  const config = useConfig();
  const policyId = config.data?.policy_id;
  const versions = useQuery({ queryKey: ["versions", policyId], queryFn: () => api.versions(policyId!), enabled: Boolean(policyId) });
  const [yaml, setYaml] = useState("");
  const [showImport, setShowImport] = useState(false);

  const create = useMutation({
    mutationFn: (content?: string) => api.createDraft(policyId!, content ? { content } : {}),
    onSuccess: (draft) => router.push(`/policies/${draft.id}`),
  });

  return (
    <div className="max-w-5xl pt-5">
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Policy versions</h1>
          <p className="text-xs text-ink-soft">
            The policy is data: the agent renders the active version into its prompt at run time, and the decision rules come from the same document. Published versions are immutable; every label records the version it was made under.
          </p>
        </div>
        <div className="ml-auto flex gap-2">
          <button type="button" className="btn-quiet" onClick={() => setShowImport((v) => !v)}>
            Paste YAML…
          </button>
          <button type="button" className="btn" disabled={!policyId || create.isPending} onClick={() => create.mutate(undefined)}>
            New draft from active
          </button>
        </div>
      </div>

      {showImport ? (
        <div className="mb-5 space-y-2 border border-rule bg-paper-card p-3">
          <p className="text-xs text-ink-soft">Paste a full policy document (YAML or JSON), e.g. policies/recruitment_fraud_v2.yaml. It is validated on save.</p>
          <textarea className="field min-h-[180px] font-mono text-xs" value={yaml} onChange={(e) => setYaml(e.target.value)} spellCheck={false} />
          <button type="button" className="btn" disabled={!yaml.trim() || create.isPending} onClick={() => create.mutate(yaml)}>
            Create draft
          </button>
          {create.error ? (
            <ul className="text-xs text-violating">
              <li>{(create.error as ApiError).message}</li>
              {(create.error as ApiError).errors?.map((e, i) => (
                <li key={i} className="font-mono">
                  {e.loc.join(".")}: {e.msg}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      <table className="ledger w-full text-sm">
        <thead>
          <tr>
            <th className="w-24">Version</th>
            <th className="w-28">Status</th>
            <th>Change note</th>
            <th className="w-48">Sections</th>
            <th className="w-28 text-right">Published</th>
          </tr>
        </thead>
        <tbody>
          {(versions.data ?? []).map((v) => (
            <tr key={v.id} className={v.is_active ? "bg-paper-deep" : ""}>
              <td className="font-mono">
                <Link href={`/policies/${v.version ?? v.id}`} className="font-semibold underline-offset-2 hover:underline">
                  {v.version ?? `draft #${v.id}`}
                </Link>
              </td>
              <td>
                {v.is_active ? (
                  <span className="border border-ink bg-ink px-1.5 py-px font-mono text-2xs text-paper">ACTIVE</span>
                ) : (
                  <span className={`border px-1.5 py-px font-mono text-2xs ${v.status === "draft" ? "border-dashed border-ink-soft text-ink-soft" : "border-rule text-ink-faint"}`}>
                    {v.status.toUpperCase()}
                  </span>
                )}
              </td>
              <td className="text-ink-soft">{v.change_note ?? "—"}</td>
              <td className="font-mono text-xs">{v.section_ids.join(" ")}</td>
              <td className="text-right font-mono text-2xs text-ink-soft">{v.published_at ? ago(v.published_at) : `created ${ago(v.created_at)}`}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
