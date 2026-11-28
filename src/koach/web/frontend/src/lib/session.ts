// The signed-in User, loaded once per app start (ADR 0001). Every screen but
// sign-in needs it; the server still checks the Sign-in on every request.
import { ApiError, type ApiResult, apiFetch } from "./api";

export type Me = ApiResult<"/api/auth/me">;

let current: Promise<Me | null> | null = null;

// A Home Screen app stays open for days. When it comes back to the front, the
// next screen asks again, so a Sign-in ended elsewhere leads to sign-in (ACC-2).
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") current = null;
});

/** The signed-in User, or null when signed out. Other failures reject. */
export function signedIn(): Promise<Me | null> {
  current ??= apiFetch("/api/auth/me").catch((error: unknown) => {
    current = null;
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  });
  return current;
}

/** End this Sign-in, or every one, then end the provider's session too. */
export async function signOut(everywhere = false): Promise<void> {
  const { logout_url } = await apiFetch(
    everywhere ? "/api/auth/sign-out-everywhere" : "/api/auth/sign-out",
    { method: "post" },
  );
  current = null;
  window.location.assign(logout_url ?? "/sign-in");
}
