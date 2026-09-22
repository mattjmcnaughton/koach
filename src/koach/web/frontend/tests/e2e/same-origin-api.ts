import type { APIRequestContext, APIResponse, Page } from "@playwright/test";

type PostOptions = NonNullable<Parameters<APIRequestContext["post"]>[1]>;

export function sameOriginPost(
  page: Page,
  path: string,
  options?: PostOptions,
): Promise<APIResponse> {
  return page.request.post(path, {
    ...options,
    headers: {
      ...options?.headers,
      Origin: new URL(page.url()).origin,
    },
  });
}
