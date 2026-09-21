const API_BASE = import.meta.env.VITE_API_URL ?? "";

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    throw new Error(await errorMessage(res));
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

async function errorMessage(response: Response): Promise<string> {
  const fallback = `API error: ${response.status} ${response.statusText}`;
  try {
    const body = (await response.json()) as {
      detail?: string | Array<{ msg?: string }>;
      error?: { message?: string };
    };
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      const messages = body.detail.flatMap((item) => (item.msg ? [item.msg] : []));
      if (messages.length) return messages.join(". ");
    }
    return body.error?.message ?? fallback;
  } catch {
    return fallback;
  }
}
