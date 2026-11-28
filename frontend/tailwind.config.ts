import type { Config } from "tailwindcss";

// Case-file palette. Color carries meaning only: the three label states, the section
// palette (validated for CVD, see src/lib/sections.ts), and neutral ink on paper.
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: { DEFAULT: "#f7f4ec", deep: "#efeadd", card: "#fbf9f4" },
        ink: { DEFAULT: "#1c1b18", soft: "#4a4740", faint: "#7a756a" },
        rule: { DEFAULT: "#d9d2c1", strong: "#b9b09b" },
        violating: { DEFAULT: "#b42318", tint: "#fbe9e7" },
        review: { DEFAULT: "#b54708", tint: "#fdf0e3" },
        allowed: { DEFAULT: "#067647", tint: "#e5f3ec" },
      },
      fontFamily: {
        sans: ["var(--font-plex-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-plex-mono)", "ui-monospace", "monospace"],
      },
      fontSize: { "2xs": ["0.6875rem", "1rem"] },
    },
  },
  plugins: [],
};
export default config;
