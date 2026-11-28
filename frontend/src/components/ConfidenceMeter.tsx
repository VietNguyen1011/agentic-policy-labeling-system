// A thin magnitude bar + the number. Ink, not a status color: confidence is not a verdict.
export function ConfidenceMeter({ value, width = 56 }: { value: number | null | undefined; width?: number }) {
  if (value === null || value === undefined) return <span className="font-mono text-2xs text-ink-faint">—</span>;
  const clamped = Math.max(0, Math.min(1, value));
  return (
    <span className="inline-flex items-center gap-1.5" title={`confidence ${clamped.toFixed(2)} (self-report adjusted by observable penalties)`}>
      <span className="relative inline-block h-[3px] bg-rule" style={{ width }}>
        <span className="absolute inset-y-0 left-0 rounded-r-sm bg-ink" style={{ width: `${clamped * 100}%` }} />
      </span>
      <span className="font-mono text-2xs text-ink-soft">{clamped.toFixed(2)}</span>
    </span>
  );
}
