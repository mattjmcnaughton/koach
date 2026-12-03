import { useSyncExternalStore } from "react";

// Light or dark follows the phone unless the person picks one in You. index.html
// applies the same rule before the first paint; this keeps it current after.
export type ThemeChoice = "system" | "light" | "dark";

const KEY = "koach.theme";
const query = () => window.matchMedia("(prefers-color-scheme: dark)");
const listeners = new Set<() => void>();
// Where storage is unavailable, such as some private windows, the choice lasts the visit.
let unsaved: ThemeChoice | null = null;

function read(): ThemeChoice {
  if (unsaved) return unsaved;
  try {
    const saved = localStorage.getItem(KEY);
    return saved === "light" || saved === "dark" ? saved : "system";
  } catch {
    return "system";
  }
}

/** Sets data-theme on <html> and the status bar's colour from the choice and the system. */
export function applyTheme(choice: ThemeChoice = read()) {
  const dark = choice === "dark" || (choice === "system" && query().matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute(
      "content",
      getComputedStyle(document.documentElement).getPropertyValue("--color-cream").trim(),
    );
}

export function setThemeChoice(choice: ThemeChoice) {
  try {
    if (choice === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, choice);
  } catch {
    unsaved = choice;
  }
  applyTheme(choice);
  for (const listener of listeners) listener();
}

/** Follows the system's light or dark while the choice is "system"; called once at start. */
export function watchSystemTheme() {
  applyTheme();
  query().addEventListener("change", () => applyTheme());
}

/** The person's choice of theme, for the control in You. */
export function useTheme(): [ThemeChoice, (choice: ThemeChoice) => void] {
  const choice = useSyncExternalStore((listener) => {
    listeners.add(listener);
    return () => listeners.delete(listener);
  }, read);
  return [choice, setThemeChoice];
}
