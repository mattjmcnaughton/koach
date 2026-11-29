import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ConnectScreen } from "./ConnectScreen";

const { navigate } = vi.hoisted(() => ({ navigate: vi.fn() }));
vi.mock("@tanstack/react-router", () => ({
  useNavigate: () => navigate,
  Link: ({ to, className, children }: { to: string; className?: string; children: ReactNode }) => (
    <a href={to} className={className}>
      {children}
    </a>
  ),
}));

const ID = "00000000-0000-4000-8000-0000000000aa";
const pending = {
  id: ID,
  client_name: "Claude",
  client_host: "claude.example.test",
  redirect_host: "claude.example.test",
  loopback: false,
  agent_mode: "apply_directly",
  status: "pending",
};
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const failure = (status: number, code: string) =>
  json(status, { error: { code, message: "Synthetic.", details: [] } });

let assign: ReturnType<typeof vi.fn>;

function renderScreen(...responses: Response[]) {
  const fetch = vi.fn();
  for (const response of responses) fetch.mockResolvedValueOnce(response);
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ConnectScreen requestId={ID} />
    </QueryClientProvider>,
  );
  return fetch;
}

/** Connect, once it is armed: polled, never a fixed wait. */
async function armedConnect() {
  const connect = await screen.findByRole("button", { name: "Connect" });
  await waitFor(() => expect(connect).toBeEnabled(), { timeout: 2000 });
  return connect;
}

beforeEach(() => {
  vi.spyOn(document, "hasFocus").mockReturnValue(true);
  assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  navigate.mockReset();
});

describe("ConnectScreen", () => {
  it("arms Connect only after the page has been focused a moment, and disarms it on blur", async () => {
    renderScreen(json(200, pending));
    const connect = await screen.findByRole("button", { name: "Connect" });
    // A click arriving as the page appears is not an answer.
    expect(connect).toBeDisabled();
    await armedConnect();

    vi.mocked(document.hasFocus).mockReturnValue(false);
    fireEvent.blur(window);
    expect(connect).toBeDisabled();
    vi.mocked(document.hasFocus).mockReturnValue(true);
    fireEvent.focus(window);
    expect(connect).toBeDisabled();
    await waitFor(() => expect(connect).toBeEnabled(), { timeout: 2000 });
  });

  it("sends the trimmed name and goes back to the app", async () => {
    const back = "https://claude.example.test/callback?code=synthetic&state=s";
    const fetch = renderScreen(json(200, pending), json(200, { redirect_to: back }));
    await screen.findByRole("button", { name: "Connect" });
    fireEvent.change(screen.getByLabelText("Its name in Koach"), {
      target: { value: "  My Claude " },
    });
    fireEvent.click(await armedConnect());
    await waitFor(() => expect(assign).toHaveBeenCalledWith(back));
    expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({ name: "My Claude" });
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Returning you to the app");
  });

  it("never follows an answer that isn't a web address", async () => {
    renderScreen(json(200, pending), json(200, { redirect_to: "javascript:alert(1)" }));
    fireEvent.click(await armedConnect());
    expect(
      await screen.findByRole("heading", { level: 1, name: "Koach can't find this request" }),
    ).toBeInTheDocument();
    expect(assign).not.toHaveBeenCalled();
  });

  it("keeps the request open when Koach fails to answer, so the person can answer again", async () => {
    renderScreen(json(200, pending), failure(503, "storage_unavailable"));
    fireEvent.click(await armedConnect());
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Koach didn't get your answer, so nothing has changed. Try again.",
    );
    expect(screen.getByRole("button", { name: "Connect" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled();
  });

  it("asks for another name when Koach refuses the name", async () => {
    renderScreen(json(200, pending), failure(422, "validation_error"));
    fireEvent.click(await armedConnect());
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Koach didn't accept that name. Choose another.",
    );
    expect(screen.getByLabelText("Its name in Koach")).toBeInTheDocument();
  });

  it("ends the page when the request was answered elsewhere meanwhile", async () => {
    renderScreen(json(200, pending), failure(409, "oauth_answered"));
    fireEvent.click(await armedConnect());
    expect(
      await screen.findByRole("heading", { level: 1, name: "This request was already answered" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Today" })).toHaveAttribute("href", "/today");
  });

  it("says a malformed request can't be found", async () => {
    renderScreen(failure(422, "validation_error"));
    expect(
      await screen.findByRole("heading", { level: 1, name: "Koach can't find this request" }),
    ).toBeInTheDocument();
  });

  it("offers to load again when Koach fails to load the request", async () => {
    renderScreen(failure(503, "storage_unavailable"), json(200, pending));
    fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
    expect(
      await screen.findByRole("heading", { level: 1, name: "Connect Claude?" }),
    ).toBeInTheDocument();
  });

  it("sends a person whose sign-in ended to sign in and back to this request", async () => {
    renderScreen(failure(401, "not_signed_in"));
    await waitFor(() =>
      expect(navigate).toHaveBeenCalledWith({
        to: "/sign-in",
        search: { return_to: `/connect/${ID}` },
        replace: true,
      }),
    );
  });
});
