import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { sessionQueryKey } from "../lib/auth";
import { AccountShell } from "./account-shell";

vi.mock("@tanstack/react-router", () => ({
  Link: ({ to, ...props }: React.AnchorHTMLAttributes<HTMLAnchorElement> & { to: string }) => (
    <a {...props} href={to} />
  ),
}));

afterEach(() => vi.unstubAllGlobals());

describe("AccountShell", () => {
  it("keeps the entered time zone when the save fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: [{ msg: "time_zone must be a valid IANA time zone" }],
          }),
          { status: 422, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    queryClient.setQueryData(sessionQueryKey, {
      authenticated: true,
      account: { id: "owner-id", time_zone: "UTC" },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <AccountShell account={{ id: "owner-id", time_zone: "UTC" }} />
      </QueryClientProvider>,
    );

    const input = screen.getByLabelText("Time zone");
    fireEvent.change(input, { target: { value: "Not/A_Real_Zone" } });
    fireEvent.click(screen.getByRole("button", { name: "Save time zone" }));

    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toContain("valid IANA time zone"),
    );
    expect((input as HTMLInputElement).value).toBe("Not/A_Real_Zone");
  });
});
