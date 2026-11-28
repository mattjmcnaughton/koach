import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiFetch } from "./api";

afterEach(() => vi.unstubAllGlobals());

function respondWith(response: Response | Error) {
  const fetch =
    response instanceof Error
      ? vi.fn().mockRejectedValue(response)
      : vi.fn().mockResolvedValue(response);
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  const error = await promise.then(
    (value) => {
      throw new Error(`Expected a failure, got ${JSON.stringify(value)}`);
    },
    (e: unknown) => e,
  );
  expect(error).toBeInstanceOf(ApiError);
  return error as ApiError;
}

const envelope = {
  error: {
    code: "validation_failed",
    message: "The request is not valid.",
    details: [{ field: "body.title", problem: "Input should be a valid string" }],
  },
};

describe("apiFetch", () => {
  it("decodes a successful response, typed by path and method", async () => {
    const fetch = respondWith(new Response('{"status":"ok"}'));
    const result: { [key: string]: unknown } = await apiFetch("/healthz");
    expect(result).toEqual({ status: "ok" });
    expect(fetch).toHaveBeenCalledWith(
      "/healthz",
      expect.objectContaining({ method: "GET", headers: { Accept: "application/json" } }),
    );
  });

  it("only accepts documented paths and methods", () => {
    respondWith(new Response("{}"));
    // @ts-expect-error not a path in docs/openapi.json
    void apiFetch("/no/such/path").catch(() => {});
    // @ts-expect-error /healthz has no POST
    void apiFetch("/healthz", { method: "post" }).catch(() => {});
  });

  it("returns the envelope as a typed error with its request ID", async () => {
    respondWith(
      new Response(JSON.stringify(envelope), {
        status: 422,
        headers: { "X-Request-ID": "req-1" },
      }),
    );
    const error = await failure(apiFetch("/healthz"));
    expect(error).toMatchObject({
      status: 422,
      code: "validation_failed",
      message: "The request is not valid.",
      details: envelope.error.details,
      requestId: "req-1",
    });
  });

  it("treats an error without an envelope as a failure, not data", async () => {
    respondWith(new Response('{"items":[]}', { status: 502, statusText: "Bad Gateway" }));
    const error = await failure(apiFetch("/readyz"));
    expect(error).toMatchObject({ status: 502, code: "unexpected_response" });
  });

  it("never turns an unreadable success into an empty result", async () => {
    respondWith(new Response("", { status: 200 }));
    const error = await failure(apiFetch("/healthz"));
    expect(error).toMatchObject({ status: 200, code: "invalid_response" });
  });

  it("reports an unreachable server as a failure", async () => {
    respondWith(new TypeError("Failed to fetch"));
    const error = await failure(apiFetch("/healthz"));
    expect(error).toMatchObject({ status: 0, code: "network_error" });
  });
});
