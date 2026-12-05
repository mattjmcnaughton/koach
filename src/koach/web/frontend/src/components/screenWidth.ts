/** Screens with a layout for a wide window, which fill up to 96rem (redesign 23). */
const WIDE_SCREENS = new Set([
  "/today",
  "/week",
  "/week/log",
  "/week/review",
  "/season",
  "/you",
  "/you/profile",
  "/you/instructions",
]);

/**
 * A screen's column from md, which the top bar's row shares so the two line
 * up: 96rem for a screen laid out for a wide window, 64rem for a short form or
 * list, centred beside the tabs either way (redesign 25).
 */
export function screenWidth(path: string): string {
  return WIDE_SCREENS.has(path) ? "md:max-w-[96rem]" : "md:max-w-[64rem]";
}
