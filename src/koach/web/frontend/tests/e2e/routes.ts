import type { Page, Route } from "@playwright/test";

/**
 * Handles the first request to `url` with `handle`, then lets every later one
 * through. Use it instead of `page.route(..., { times: 1 })`: a route with
 * `times: 1` turns interception off as it expires, and Chromium can then hold
 * the app's next request for about 30 s.
 */
export async function routeOnce(
  page: Page,
  url: string,
  handle: (route: Route) => Promise<void> | void,
) {
  let used = false;
  await page.route(url, (route) => {
    if (used) return route.fallback();
    used = true;
    return handle(route);
  });
}
