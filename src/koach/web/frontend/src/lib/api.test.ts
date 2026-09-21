import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("apiFetch", () => {
  it("passes request options and decodes the response", async () => {
    const fetch = vi.fn().mockResolvedValue(new Response('{"status":"ok"}'));
    vi.stubGlobal("fetch", fetch);
    const options = { headers: { Accept: "application/json" } };
    await expect(apiFetch("/healthz", options)).resolves.toEqual({ status: "ok" });
    expect(fetch).toHaveBeenCalledWith("/healthz", options);
  });

  it("rejects a failed response instead of returning error data as success", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response('{"detail":"Database is unavailable"}', {
          status: 503,
          statusText: "Service Unavailable",
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    await expect(apiFetch("/readyz")).rejects.toThrow("Database is unavailable");
  });

  it("returns undefined for a successful no-content response", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    await expect(apiFetch<void>("/auth/logout", { method: "POST" })).resolves.toBeUndefined();
  });
});
