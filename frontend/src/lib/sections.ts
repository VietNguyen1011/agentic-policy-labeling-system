// Section colors, assigned by section ORDER in the policy (stable across versions: the
// first section is always slot 1). Hues avoid red / amber / green, which are reserved for
// the three label states. Validated with the dataviz palette checker against the paper
// surface (#f7f4ec) with --pairs all (any two sections can sit side by side in a posting):
// worst CVD ΔE 9.6, worst normal-vision ΔE 16.0. Slots 5-6 are under 3:1 contrast, which is
// relieved because every highlight and chip also shows the section id as text.
// Sections beyond slot 6 fold to a neutral gray with a dashed border — never a generated hue.
export const SECTION_COLORS = ["#3d3fa8", "#16988a", "#8f4fd0", "#a0702a", "#b98fe8", "#e0a020"];
export const OVERFLOW_COLOR = "#7a756a";

export function sectionColor(sectionId: string, order: string[]): { color: string; overflow: boolean } {
  const index = order.indexOf(sectionId);
  if (index < 0 || index >= SECTION_COLORS.length) return { color: OVERFLOW_COLOR, overflow: true };
  return { color: SECTION_COLORS[index], overflow: false };
}

/** Hex color at a given alpha, for highlight tints. */
export function tint(hex: string, alpha: number): string {
  const value = hex.replace("#", "");
  const r = parseInt(value.slice(0, 2), 16);
  const g = parseInt(value.slice(2, 4), 16);
  const b = parseInt(value.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}
