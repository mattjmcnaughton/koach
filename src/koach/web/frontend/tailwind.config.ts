import type { Config } from "tailwindcss";

// Each colour reads its token from src/styles/tokens.css; color-mix keeps opacity
// modifiers such as bg-card/95 working with CSS variables.
const token = (name: string) =>
  `color-mix(in srgb, var(--color-${name}) calc(<alpha-value> * 100%), transparent)`;

const colors = [
  "cream",
  "cream-deep",
  "card",
  "ink",
  "muted",
  "faint",
  "line",
  "line-strong",
  "edge",
  "pine",
  "pine-strong",
  "pine-soft",
  "sage",
  "sage-soft",
  "honey",
  "honey-soft",
  "plum",
  "plum-soft",
  "sky",
  "sky-soft",
  "stone-soft",
  "danger",
  "danger-soft",
  "on-pine",
];

// The type scale from docs/product/design.md (Type): 12 is the floor, 15 is body,
// 16 for anything typed into, so iOS never zooms.
const fontSize: Record<string, [string, string]> = {
  "2xs": ["0.75rem", "1rem"],
  xs: ["0.8125rem", "1.125rem"],
  sm: ["0.9375rem", "1.375rem"],
  base: ["1rem", "1.5rem"],
  lg: ["1.1875rem", "1.5rem"],
  xl: ["1.375rem", "1.75rem"],
  "2xl": ["1.625rem", "2rem"],
  "3xl": ["2rem", "2.25rem"],
};

export default {
  // Hover styles apply only where a pointer can hover, so a tap on an iPhone never
  // leaves a control looking hovered.
  future: { hoverOnlyWhenSupported: true },
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: Object.fromEntries(colors.map((name) => [name, token(name)])),
      fontFamily: {
        display: "var(--font-display)",
        sans: "var(--font-sans)",
      },
      fontSize,
      // 20 for a card or sheet, 14 for a control, 12 for an input or inset.
      borderRadius: {
        xl: "0.75rem",
        "2xl": "0.875rem",
        "3xl": "1.25rem",
      },
      boxShadow: {
        soft: "var(--shadow-soft)",
        dock: "var(--shadow-dock)",
      },
    },
  },
  plugins: [],
} satisfies Config;
