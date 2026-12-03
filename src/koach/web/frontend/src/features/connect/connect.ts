// Connecting an app through OAuth (T58, R3 TDD 9): the consent page's API calls
// and wording. Everything about the client (its name and hosts) is untrusted
// text the server cut to 60 characters; it is only ever rendered as text.
import { ApiError, type ApiResult, apiFetch } from "@/lib/api";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

export type OAuthRequest = ApiResult<"/api/oauth/requests/{request_id}">;
type AgentMode = OAuthRequest["agent_mode"];

/** A consent page's path, the only place sign-in may return to (R3 TDD 5.4). */
export const CONNECT_PATH = /^\/connect\/[0-9a-f-]{36}$/;

const NAME_LENGTH = 60;

/**
 * Why a connection's name can't be used, or null when it can: 1 to 60
 * characters once trimmed, and never "Koach", so no external agent reads as the
 * built-in agent (Q5 default, awaiting Matt). The server checks it again.
 */
export function nameProblem(name: string): string | null {
  const trimmed = name.trim();
  if (!trimmed) return "Give it a name.";
  // Counted in characters, as the server counts them, not UTF-16 units.
  if ([...trimmed].length > NAME_LENGTH) return `Keep it to ${NAME_LENGTH} characters.`;
  if (trimmed.toLowerCase() === "koach")
    return "Koach is the built-in agent's name. Choose another.";
  return null;
}

export const modeLabels: Record<AgentMode, string> = {
  read_only: "Read only",
  ask_first: "Ask first",
  apply_directly: "Apply directly",
};

/** One line of what a connected app may do: allowed, offered for you to apply, or never. */
export type Ability = { kind: "yes" | "ask" | "no"; title: string; line: string };

// What depends on the mode (docs/mcp.md, What the agent can do). Instructions
// and skills are always offers (ALWAYS_OFFERS); Read only refuses them too.
const byMode: Record<AgentMode, Ability[]> = {
  read_only: [
    { kind: "no", title: "Record or change anything", line: "It can read, and that's all." },
  ],
  ask_first: [
    {
      kind: "ask",
      title: "Suggest changes",
      line: "Each one waits for you to apply it in Koach.",
    },
  ],
  apply_directly: [
    {
      kind: "yes",
      title: "Record, change and delete",
      line: "Your log, plans, seasons and profile, at once. What it records shows its name.",
    },
    {
      kind: "ask",
      title: "Suggest changes to your Instructions and skills",
      line: "They wait for you to apply them in Koach.",
    },
  ],
};

/**
 * What an app connected in `mode` can do: read everything, record per the
 * mode, and never reach PERSON_ONLY (sign-in, keys, the mode, reminders,
 * Delete all my data) or answer offers.
 */
export function abilities(mode: AgentMode): Ability[] {
  return [
    {
      kind: "yes",
      title: "Read everything in your Koach",
      line: "Your profile (birth date, height, home city), log, training, food, reflections, seasons, goals, Instructions and skills.",
    },
    ...byMode[mode],
    {
      kind: "no",
      title: "Touch your sign-in, keys or agent modes",
      line: "Nor reminders, Delete all my data, or applying its own suggestions. Those stay with you.",
    },
  ];
}

/** Why the consent page can't ask, each with its own wording (R3 TDD 9). */
export type Ended = "expired" | "answered" | "wrong_browser" | "too_many" | "not_found";

/** The ended state an error means, or null for a failure worth retrying. */
export function endedBy(error: unknown): Ended | null {
  if (!(error instanceof ApiError)) return null;
  switch (error.code) {
    case "oauth_expired":
      return "expired";
    case "oauth_answered":
      return "answered";
    case "oauth_wrong_browser":
      return "wrong_browser";
    case "too_many_approvals":
      return "too_many";
  }
  return error.status === 404 ? "not_found" : null;
}

/** Each ended state's title and line; `name` is the client's when known. */
export function endedWords(ended: Ended, name: string | undefined) {
  const app = name ?? "the app";
  switch (ended) {
    case "expired":
      return { title: "This request has expired", line: `Start again in ${app}.` };
    case "answered":
      return {
        title: "This request was already answered",
        line: `Each request is answered once. If ${app} didn't connect, start again there.`,
      };
    case "wrong_browser":
      return {
        title: "Open this link in the browser that started it",
        line: "A request to connect works only in the browser the app opened, so a link sent elsewhere can't connect it.",
      };
    case "too_many":
      return {
        title: "Too many apps connected this hour",
        line: "Koach connects at most 10 apps an hour. Try again later.",
      };
    case "not_found":
      return { title: "Koach can't find this request", line: `Start again in ${app}.` };
  }
}

// What /connect/error says for each refusal Koach made before it trusted the
// app's redirect (R3 TDD 5.4). An unknown code is never echoed.
const refusals: Record<string, string> = {
  client_not_found: "Koach couldn't find that app's details, so it can't connect it.",
  redirect_not_listed:
    "That app asked to send you back somewhere it doesn't list, so Koach stopped.",
  unsupported_request: "That app asked in a way Koach doesn't support.",
  busy: "Koach has had too many requests to connect in the last hour. Try again later.",
};

export function refusalLine(code: string | undefined): string {
  return (code && refusals[code]) || refusals.unsupported_request;
}

/** Only an http(s) address, so a bad answer can never run script. */
export function isWebAddress(url: string): boolean {
  try {
    const { protocol } = new URL(url);
    return protocol === "https:" || protocol === "http:";
  } catch {
    return false;
  }
}

export function useOAuthRequest(id: string) {
  return useQuery({
    queryKey: ["oauth-request", id],
    queryFn: () => apiFetch("/api/oauth/requests/{request_id}", { params: { request_id: id } }),
    retry: false,
    // An answered request never turns pending again; nothing to refetch.
    staleTime: Number.POSITIVE_INFINITY,
  });
}

/** Approve with a name, or deny; either returns where the browser goes next. */
export function useAnswer(id: string) {
  return useMutation({
    mutationFn: (answer: { approve: true; name: string } | { approve: false }) =>
      answer.approve
        ? apiFetch("/api/oauth/requests/{request_id}/approve", {
            method: "post",
            params: { request_id: id },
            body: { name: answer.name.trim() },
          })
        : apiFetch("/api/oauth/requests/{request_id}/deny", {
            method: "post",
            params: { request_id: id },
          }),
  });
}

/** How long the page must be visible and focused before Connect works. */
export const ARM_DELAY_MS = 600;

/**
 * Whether Connect may be tapped: only once this page has been visible and
 * focused for a moment, and never while it isn't. Framing is refused (R3 TDD
 * 5.8), but a hostile page can still open the consent page in a popup or tab
 * under the pointer, so the second click of a double-click lands on Connect;
 * a click that arrives as the page appears is never an answer.
 */
export function useArmed(): boolean {
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const update = () => {
      clearTimeout(timer);
      setArmed(false);
      if (document.visibilityState === "visible" && document.hasFocus()) {
        timer = setTimeout(() => setArmed(true), ARM_DELAY_MS);
      }
    };
    update();
    window.addEventListener("focus", update);
    window.addEventListener("blur", update);
    document.addEventListener("visibilitychange", update);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("focus", update);
      window.removeEventListener("blur", update);
      document.removeEventListener("visibilitychange", update);
    };
  }, []);
  return armed;
}

// The consent page a sign-in started from, kept for this tab only, so a
// refused sign-in (whose redirect carries only `refused`) can try again and
// still come back to the request.
const RETURN_KEY = "koach.connect.return_to";

export function rememberReturn(path: string | undefined): void {
  if (path) sessionStorage.setItem(RETURN_KEY, path);
  else sessionStorage.removeItem(RETURN_KEY);
}

export function rememberedReturn(): string | undefined {
  const path = sessionStorage.getItem(RETURN_KEY) ?? undefined;
  return path && CONNECT_PATH.test(path) ? path : undefined;
}
