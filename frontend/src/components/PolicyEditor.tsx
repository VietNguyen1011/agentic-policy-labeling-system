"use client";

import { useEffect, useState } from "react";
import type { PolicyDoc } from "@/lib/api";
import { SectionChip } from "./SectionChip";

type ApiErrors = { loc: (string | number)[]; msg: string }[] | undefined;

const errorAt = (errors: ApiErrors, ...path: (string | number)[]) =>
  errors?.filter((e) => path.every((p, i) => e.loc[i] === p)).map((e) => e.msg).join("; ");

/**
 * Structured editor for a draft policy: sections, guidance and decision rules, plus a raw
 * YAML tab for power users. The server validates on save and returns field-level errors,
 * which are shown next to the field they belong to.
 */
export function PolicyEditor({
  doc,
  yaml,
  readOnly,
  saving,
  errors,
  onSave,
}: {
  doc: PolicyDoc;
  yaml: string;
  readOnly: boolean;
  saving: boolean;
  errors: ApiErrors;
  onSave: (content: PolicyDoc | string) => void;
}) {
  const [tab, setTab] = useState<"structured" | "yaml">("structured");
  const [draft, setDraft] = useState<PolicyDoc>(doc);
  const [rawYaml, setRawYaml] = useState(yaml);
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    setDraft(doc);
    setRawYaml(yaml);
    setDirty(false);
  }, [doc, yaml]);

  const update = (next: PolicyDoc) => {
    setDraft(next);
    setDirty(true);
  };
  const setSection = (index: number, patch: Partial<PolicyDoc["sections"][number]>) =>
    update({ ...draft, sections: draft.sections.map((s, i) => (i === index ? { ...s, ...patch } : s)) });
  const setGuidance = (index: number, patch: Partial<PolicyDoc["guidance"][number]>) =>
    update({ ...draft, guidance: (draft.guidance ?? []).map((g, i) => (i === index ? { ...g, ...patch } : g)) });
  const order = draft.sections.map((s) => s.id);
  const generalErrors = errors?.filter((e) => e.loc.length === 0 || !["sections", "guidance", "decision", "preamble", "title"].includes(String(e.loc[0])));

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-1 border-b border-rule">
        {(["structured", "yaml"] as const).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setTab(t)}
            className={`-mb-px px-3 py-1.5 text-sm ${tab === t ? "border-b-2 border-ink font-medium" : "text-ink-soft hover:text-ink"}`}
          >
            {t === "structured" ? "Sections & rules" : "Raw YAML"}
          </button>
        ))}
        {!readOnly ? (
          <div className="ml-auto flex items-center gap-2 pb-1">
            {dirty ? <span className="text-2xs text-ink-soft">unsaved changes</span> : null}
            <button
              type="button"
              className="btn"
              disabled={saving || !dirty}
              onClick={() => onSave(tab === "yaml" ? rawYaml : draft)}
            >
              {saving ? "Validating…" : "Save draft"}
            </button>
          </div>
        ) : (
          <span className="ml-auto pb-1 text-2xs text-ink-faint">published versions are immutable — create a draft to edit</span>
        )}
      </div>

      {generalErrors?.length ? (
        <ul className="border-l-2 border-violating pl-3 text-sm text-violating">
          {generalErrors.map((e, i) => (
            <li key={i}>
              {e.loc.length ? <span className="font-mono">{e.loc.join(".")}: </span> : null}
              {e.msg}
            </li>
          ))}
        </ul>
      ) : null}

      {tab === "yaml" ? (
        <textarea
          className="field min-h-[560px] font-mono text-xs leading-relaxed"
          value={rawYaml}
          readOnly={readOnly}
          spellCheck={false}
          onChange={(e) => {
            setRawYaml(e.target.value);
            setDirty(true);
          }}
        />
      ) : (
        <fieldset disabled={readOnly} className="space-y-6">
          <div className="grid gap-3 sm:grid-cols-[1fr_2fr]">
            <label className="block">
              <span className="caps">Title</span>
              <input className="field" value={draft.title} onChange={(e) => update({ ...draft, title: e.target.value })} />
            </label>
            <label className="block">
              <span className="caps">Preamble</span>
              <textarea className="field min-h-[60px]" value={draft.preamble} onChange={(e) => update({ ...draft, preamble: e.target.value })} />
              <FieldError text={errorAt(errors, "preamble")} />
            </label>
          </div>

          <div>
            <div className="mb-1 flex items-baseline justify-between">
              <h3 className="caps">Sections</h3>
              {!readOnly ? (
                <button
                  type="button"
                  className="btn-quiet"
                  onClick={() =>
                    update({
                      ...draft,
                      sections: [...draft.sections, { id: `§${draft.sections.length + 1}`, title: "", definition: "", outcome_if_alone: "VIOLATING" }],
                    })
                  }
                >
                  + Add section
                </button>
              ) : null}
            </div>
            <table className="ledger w-full text-sm">
              <thead>
                <tr>
                  <th className="w-20">Id</th>
                  <th>Title & definition</th>
                  <th className="w-40">Outcome if alone</th>
                  <th className="w-8" />
                </tr>
              </thead>
              <tbody>
                {draft.sections.map((section, i) => (
                  <tr key={i}>
                    <td>
                      <div className="mb-1">
                        <SectionChip id={section.id} order={order} />
                      </div>
                      <input className="field font-mono" value={section.id} onChange={(e) => setSection(i, { id: e.target.value })} />
                      <FieldError text={errorAt(errors, "sections", i, "id")} />
                    </td>
                    <td className="space-y-1">
                      <input className="field font-medium" value={section.title} placeholder="Title" onChange={(e) => setSection(i, { title: e.target.value })} />
                      <FieldError text={errorAt(errors, "sections", i, "title")} />
                      <textarea className="field min-h-[64px] text-[13px]" value={section.definition} placeholder="Definition the model applies, word for word" onChange={(e) => setSection(i, { definition: e.target.value })} />
                      <FieldError text={errorAt(errors, "sections", i, "definition")} />
                    </td>
                    <td>
                      <select className="field" value={section.outcome_if_alone} onChange={(e) => setSection(i, { outcome_if_alone: e.target.value as "VIOLATING" | "NEEDS_REVIEW" })}>
                        <option value="VIOLATING">VIOLATING</option>
                        <option value="NEEDS_REVIEW">NEEDS_REVIEW</option>
                      </select>
                      <FieldError text={errorAt(errors, "sections", i, "outcome_if_alone")} />
                    </td>
                    <td>
                      {!readOnly ? (
                        <button type="button" className="text-ink-faint hover:text-ink" title="Remove section" onClick={() => update({ ...draft, sections: draft.sections.filter((_, j) => j !== i) })}>
                          ✕
                        </button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <FieldError text={errorAt(errors, "sections")} />
          </div>

          <div>
            <div className="mb-1 flex items-baseline justify-between">
              <h3 className="caps">Guidance (edge cases)</h3>
              {!readOnly ? (
                <button type="button" className="btn-quiet" onClick={() => update({ ...draft, guidance: [...(draft.guidance ?? []), { id: `G${(draft.guidance?.length ?? 0) + 1}`, text: "" }] })}>
                  + Add guidance
                </button>
              ) : null}
            </div>
            <div className="space-y-1">
              {(draft.guidance ?? []).map((item, i) => (
                <div key={i} className="flex items-start gap-2">
                  <input className="field w-20 font-mono" value={item.id} onChange={(e) => setGuidance(i, { id: e.target.value })} />
                  <input className="field flex-1" value={item.text} onChange={(e) => setGuidance(i, { text: e.target.value })} />
                  {!readOnly ? (
                    <button type="button" className="pt-1 text-ink-faint hover:text-ink" onClick={() => update({ ...draft, guidance: (draft.guidance ?? []).filter((_, j) => j !== i) })}>
                      ✕
                    </button>
                  ) : null}
                </div>
              ))}
            </div>
          </div>

          <div>
            <h3 className="caps mb-1">Decision rules (applied by code, from this data)</h3>
            <div className="grid gap-3 text-sm sm:grid-cols-2">
              <label className="flex items-center gap-2">
                <input
                  className="field w-16 font-mono"
                  type="number"
                  min={1}
                  value={draft.decision?.soft_sections_to_violate ?? 2}
                  onChange={(e) => update({ ...draft, decision: { ...draft.decision!, soft_sections_to_violate: Number(e.target.value) } })}
                />
                matched NEEDS_REVIEW-only sections combine into VIOLATING
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={draft.decision?.insufficient_yields_review ?? true}
                  onChange={(e) => update({ ...draft, decision: { ...draft.decision!, insufficient_yields_review: e.target.checked } })}
                />
                any INSUFFICIENT section lifts ALLOWED to NEEDS_REVIEW
              </label>
            </div>
          </div>
        </fieldset>
      )}
    </div>
  );
}

function FieldError({ text }: { text?: string }) {
  return text ? <p className="mt-0.5 text-2xs text-violating">{text}</p> : null;
}
