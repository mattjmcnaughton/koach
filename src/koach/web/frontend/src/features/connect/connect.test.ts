import { ApiError } from "@/lib/api";
import { describe, expect, it } from "vitest";
import { CONNECT_PATH, endedBy, isWebAddress, nameProblem, refusalLine } from "./connect";

describe("a connection's name", () => {
  it("takes 1 to 60 characters once trimmed", () => {
    expect(nameProblem("Claude")).toBeNull();
    expect(nameProblem("  Claude  ")).toBeNull();
    expect(nameProblem("")).toBe("Give it a name.");
    expect(nameProblem("   ")).toBe("Give it a name.");
    expect(nameProblem("a".repeat(60))).toBeNull();
    expect(nameProblem("a".repeat(61))).toBe("Keep it to 60 characters.");
    // Padding doesn't count, as the server strips it before counting.
    expect(nameProblem(` ${"a".repeat(60)} `)).toBeNull();
  });

  it("counts characters as the server does, not UTF-16 units", () => {
    // Each emoji is two UTF-16 units: 60 of them is 120 units but 60 characters.
    expect(nameProblem("🏃".repeat(60))).toBeNull();
    expect(nameProblem("🏃".repeat(61))).toBe("Keep it to 60 characters.");
  });

  it('refuses "Koach" in any case, but not a name that only contains it', () => {
    for (const name of ["Koach", "koach", "KOACH", " kOaCh "]) {
      expect(nameProblem(name)).toMatch(/built-in agent/);
    }
    expect(nameProblem("Koach helper")).toBeNull();
    expect(nameProblem("Claude for Koach")).toBeNull();
  });
});

describe("the consent page's states", () => {
  const api = (status: number, code: string) => new ApiError(status, code, "synthetic");

  it("tells each ended request apart, and leaves other failures to retry", () => {
    expect(endedBy(api(410, "oauth_expired"))).toBe("expired");
    expect(endedBy(api(409, "oauth_answered"))).toBe("answered");
    expect(endedBy(api(403, "oauth_wrong_browser"))).toBe("wrong_browser");
    expect(endedBy(api(429, "too_many_approvals"))).toBe("too_many");
    expect(endedBy(api(404, "not_found"))).toBe("not_found");
    expect(endedBy(api(0, "network_error"))).toBeNull();
    expect(endedBy(api(503, "storage_unavailable"))).toBeNull();
    // A name the server refused is fixed on the page, not an ended request.
    expect(endedBy(api(422, "validation_error"))).toBeNull();
  });

  it("never echoes an unknown error code", () => {
    expect(refusalLine("redirect_not_listed")).toMatch(/doesn't list/);
    expect(refusalLine("<script>")).toBe(refusalLine("unsupported_request"));
    expect(refusalLine(undefined)).toBe(refusalLine("unsupported_request"));
  });

  it("follows only web addresses back to the app", () => {
    expect(isWebAddress("https://claude.example.test/cb?code=x")).toBe(true);
    expect(isWebAddress("http://localhost:3333/callback?code=x")).toBe(true);
    expect(isWebAddress("javascript:alert(1)")).toBe(false);
    expect(isWebAddress("data:text/html,x")).toBe(false);
    expect(isWebAddress("/today")).toBe(false);
  });

  it("returns from sign-in only to a consent page", () => {
    expect(CONNECT_PATH.test("/connect/00000000-0000-4000-8000-000000000001")).toBe(true);
    expect(CONNECT_PATH.test("/connect/error")).toBe(false);
    expect(CONNECT_PATH.test("//example.com/connect/00000000-0000-4000-8000-000000000001")).toBe(
      false,
    );
    expect(CONNECT_PATH.test("/connect/00000000-0000-4000-8000-000000000001?x")).toBe(false);
  });
});
