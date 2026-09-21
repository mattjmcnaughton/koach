import { QueryClient } from "@tanstack/react-query";
import { afterEach, describe, expect, expectTypeOf, it, vi } from "vitest";
import { type Account, type Session, logout, sessionQueryKey, sessionQueryOptions } from "./auth";

afterEach(() => vi.unstubAllGlobals());

describe("session cache", () => {
  it("models authenticated and anonymous sessions without contradictory account states", () => {
    expectTypeOf<Extract<Session, { authenticated: true }>["account"]>().toEqualTypeOf<Account>();
    expectTypeOf<Extract<Session, { authenticated: false }>["account"]>().toEqualTypeOf<null>();
  });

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
      queryClient.ensureQueryData(sessionQueryOptions),
      queryClient.ensureQueryData(sessionQueryOptions),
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
