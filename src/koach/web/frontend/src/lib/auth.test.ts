import { QueryClient } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import { type Session, loadSession, logout, sessionQueryKey } from "./auth";

afterEach(() => vi.unstubAllGlobals());

describe("session cache", () => {
  it("shares one session request and refreshes the canonical value on logout", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            authenticated: true,
            account: { id: "owner-id", time_zone: "UTC" },
          }),
        ),
      )
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetch);
    const queryClient = new QueryClient();

    const [rootSession, accountSession] = await Promise.all([
      loadSession(queryClient),
      loadSession(queryClient),
    ]);
    expect(rootSession.authenticated).toBe(true);
    expect(accountSession).toEqual(rootSession);
    expect(fetch).toHaveBeenCalledTimes(1);

    await logout(queryClient);
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(queryClient.getQueryData<Session>(sessionQueryKey)).toEqual({
      authenticated: false,
      account: null,
    });
  });
});
