// The one fetch helper. Typed by path and method from api.gen.ts, which is
// generated from docs/openapi.json (`just gen-api`).
import type { components, paths } from "./api.gen";

const API_BASE = import.meta.env.VITE_API_URL ?? "";

export type ErrorEnvelope = components["schemas"]["ErrorEnvelope"];
export type ErrorDetail = components["schemas"]["ErrorDetail"];

/** A failure: never shown as an empty result (constitution 1.9). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: ErrorDetail[] = [],
    readonly requestId: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Method = "get" | "post" | "put" | "patch" | "delete";
type Path = keyof paths;
export type MethodOf<P extends Path> = {
  [M in Method]: NonNullable<paths[P][M]> extends never ? never : M;
}[Method];
type Operation<P extends Path, M extends MethodOf<P>> = NonNullable<paths[P][M]>;

type Json<R> = R extends { content: { "application/json": infer T } } ? T : undefined;
type Responses<O> = O extends { responses: infer R } ? R : never;
export type ApiResult<P extends Path, M extends MethodOf<P> = "get" & MethodOf<P>> = {
  [S in keyof Responses<Operation<P, M>>]: S extends 200 | 201 | 204
    ? Json<Responses<Operation<P, M>>[S]>
    : never;
}[keyof Responses<Operation<P, M>>];
type Body<O> = O extends { requestBody: { content: { "application/json": infer B } } }
  ? B
  : O extends { requestBody?: { content: { "application/json": infer B } } }
    ? B
    : never;

export interface ApiOptions<P extends Path, M extends MethodOf<P>> {
  method?: M;
  /** Values for the path's `{name}` placeholders. */
  params?: Record<string, string>;
  /** Query-string values, such as `{ from: "2026-11-29" }`; a list repeats its key. */
  query?: Record<string, string | string[]>;
  body?: Body<Operation<P, M>>;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

function isEnvelope(value: unknown): value is ErrorEnvelope {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const error = (value as { error: unknown }).error;
  return (
    typeof error === "object" &&
    error !== null &&
    typeof (error as { code?: unknown }).code === "string" &&
    typeof (error as { message?: unknown }).message === "string"
  );
}

export async function apiFetch<P extends Path, M extends MethodOf<P> = "get" & MethodOf<P>>(
  path: P,
  options: ApiOptions<P, M> = {},
): Promise<ApiResult<P, M>> {
  const url = String(path).replace(/\{(\w+)\}/g, (_, name: string) => {
    const value = options.params?.[name];
    if (value === undefined) throw new Error(`Missing path parameter: ${name}`);
    return encodeURIComponent(value);
  });
  const search = options.query
    ? `?${new URLSearchParams(
        Object.entries(options.query).flatMap(([key, value]) =>
          (Array.isArray(value) ? value : [value]).map((one) => [key, one]),
        ),
      )}`
    : "";
  const headers: Record<string, string> = { Accept: "application/json", ...options.headers };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${url}${search}`, {
      method: (options.method ?? "get").toUpperCase(),
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError(0, "network_error", "Koach could not be reached.");
  }
  const requestId = res.headers.get("X-Request-ID");

  if (res.status === 204) return undefined as ApiResult<P, M>;
  let data: unknown;
  try {
    data = await res.json();
  } catch {
    throw new ApiError(
      res.status,
      res.ok ? "invalid_response" : "unexpected_response",
      `Unexpected response: ${res.status} ${res.statusText}`.trim(),
      [],
      requestId,
    );
  }
  if (!res.ok) {
    if (isEnvelope(data)) {
      const { code, message, details } = data.error;
      throw new ApiError(res.status, code, message, details, requestId);
    }
    throw new ApiError(
      res.status,
      "unexpected_response",
      `Unexpected response: ${res.status} ${res.statusText}`.trim(),
      [],
      requestId,
    );
  }
  return data as ApiResult<P, M>;
}
