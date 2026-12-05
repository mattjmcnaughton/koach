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
  "chart",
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
  // A section's label (sans, semibold).
  label: ["1.0625rem", "1.375rem"],
  // A lead number, such as 420 of 2,150 kcal.
  stat: ["1.375rem", "1.75rem"],
  // A screen title on a phone; 3xl from md.
  title: ["1.75rem", "2rem"],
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
      // 14 for a card, 10 for a button or inset, 8 for an input; a sheet keeps
      // 20 on its top corners (design.md, Radius).
      borderRadius: {
        xl: "0.5rem",
        "2xl": "0.625rem",
        "3xl": "0.875rem",
        sheet: "1.25rem",
      },
      boxShadow: {
        soft: "var(--shadow-soft)",
        dock: "var(--shadow-dock)",
        pop: "var(--shadow-pop)",
        sheet: "var(--shadow-sheet)",
      },
      transitionTimingFunction: {
        out: "var(--ease-out)",
      },
    },
  },
  // A screen's own width, not the window's, decides its wide layout, so the chat
  // panel beside it narrows it back (redesign 23). A screen marks itself as the
  // container with [container-type:inline-size]; wide from 48rem, wider from 70rem, which a
  // 1440px window keeps even with a classic scrollbar.
  plugins: [
    ({ addVariant }) => {
      addVariant("wide", "@container (min-width: 48rem)");
      addVariant("wider", "@container (min-width: 70rem)");
    },
  ],
} satisfies Config;
