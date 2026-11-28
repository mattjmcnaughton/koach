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
];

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
      boxShadow: {
        soft: "var(--shadow-soft)",
      },
    },
  },
  plugins: [],
} satisfies Config;
