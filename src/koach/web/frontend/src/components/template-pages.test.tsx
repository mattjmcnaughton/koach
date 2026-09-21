import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TemplateDetailPage, TemplateEditor, TemplatesPage } from "./template-pages";

vi.mock("@tanstack/react-router", () => ({
  Link: ({
    to,
    params,
    ...props
  }: React.AnchorHTMLAttributes<HTMLAnchorElement> & {
    to: string;
    params?: { templateId: string };
  }) => <a {...props} href={to.replace("$templateId", params?.templateId ?? "")} />,
}));

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderWithQuery(ui: React.ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
  return queryClient;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("TemplatesPage", () => {
  it("shows active templates and explicitly includes archived templates", async () => {
    const active = {
      id: "strength",
      name: "Strength A",
      activity_type: "strength",
      prescription: { schema_version: 1, exercises: [{ name: "Squat", sets: [{ reps: 5 }] }] },
      archived_at: null,
    };
    const archived = {
      id: "ride",
      name: "Easy ride",
      activity_type: "ride",
      prescription: { schema_version: 1, distance: { value: "12.250", unit: "mi" } },
      archived_at: "2026-09-21T12:00:00Z",
    };
    const open = {
      id: "open",
      name: "Open ride",
      activity_type: "ride",
      prescription: { schema_version: 1 },
      archived_at: null,
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse([active, open]))
      .mockResolvedValueOnce(jsonResponse([active, open, archived]));
    vi.stubGlobal("fetch", fetchMock);
    renderWithQuery(<TemplatesPage />);

    expect(await screen.findByRole("link", { name: "Strength A" })).not.toBeNull();
    expect(screen.getByText("Targets set during planning")).not.toBeNull();
    expect(screen.queryByText("Easy ride")).toBeNull();
    fireEvent.click(screen.getByLabelText("Include archived templates"));
    expect(await screen.findByRole("link", { name: "Easy ride" })).not.toBeNull();
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/templates?include_archived=true", undefined);
  });
});

describe("TemplateEditor", () => {
  it("preserves the full failed strength draft and sends exact ordered values", async () => {
    const saved = vi.fn();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ detail: [{ msg: "load is invalid" }] }, 422))
      .mockResolvedValueOnce(jsonResponse({ id: "template" }, 201));
    vi.stubGlobal("fetch", fetchMock);
    const queryClient = renderWithQuery(<TemplateEditor onSaved={saved} onCancel={vi.fn()} />);
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");

    fireEvent.change(screen.getByLabelText("Template name"), { target: { value: "Strength A" } });
    fireEvent.change(screen.getByLabelText("Exercise 1 name"), { target: { value: "Squat" } });
    fireEvent.change(screen.getByLabelText("Exercise 1 set 1 reps"), { target: { value: "5" } });
    fireEvent.change(screen.getByLabelText("Exercise 1 set 1 load"), {
      target: { value: "100.500" },
    });
    fireEvent.change(screen.getByLabelText("Exercise 1 set 1 unit"), {
      target: { value: "lb" },
    });
    fireEvent.change(screen.getByLabelText("Exercise 1 set 1 basis"), {
      target: { value: "per_hand" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add set" }));
    fireEvent.change(screen.getByLabelText("Exercise 1 set 2 reps"), { target: { value: "8" } });
    fireEvent.click(screen.getByRole("button", { name: "Move exercise 1 set 2 up" }));
    fireEvent.click(screen.getByRole("button", { name: "Add set" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove exercise 1 set 3" }));
    fireEvent.click(screen.getByRole("button", { name: "Add exercise" }));
    fireEvent.change(screen.getByLabelText("Exercise 2 name"), { target: { value: "Bench" } });
    fireEvent.click(screen.getByRole("button", { name: "Move Bench up" }));
    fireEvent.click(screen.getByRole("button", { name: "Save template" }));

    expect((await screen.findByRole("alert")).textContent).toContain("load is invalid");
    expect((screen.getByLabelText("Template name") as HTMLInputElement).value).toBe("Strength A");
    expect((screen.getByLabelText("Exercise 2 set 1 reps") as HTMLInputElement).value).toBe("8");
    expect((screen.getByLabelText("Exercise 2 set 2 load") as HTMLInputElement).value).toBe(
      "100.500",
    );
    expect((screen.getByLabelText("Exercise 2 set 2 unit") as HTMLSelectElement).value).toBe("lb");
    expect((screen.getByLabelText("Exercise 2 set 2 basis") as HTMLSelectElement).value).toBe(
      "per_hand",
    );
    fireEvent.click(screen.getByRole("button", { name: "Save template" }));
    await waitFor(() => expect(saved).toHaveBeenCalled());
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["templates"] });
    expect(fetchMock).toHaveBeenLastCalledWith(
      "/api/v1/templates",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          name: "Strength A",
          activity_type: "strength",
          prescription: {
            schema_version: 1,
            exercises: [
              { name: "Bench", sets: [{}] },
              {
                name: "Squat",
                sets: [
                  { reps: 8 },
                  { reps: 5, load: { value: "100.500", unit: "lb", basis: "per_hand" } },
                ],
              },
            ],
          },
        }),
      }),
    );
  });

  it("replaces incompatible drafts, omits blanks, and cancels without saving", () => {
    const cancel = vi.fn();
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    renderWithQuery(<TemplateEditor onSaved={vi.fn()} onCancel={cancel} />);
    fireEvent.change(screen.getByLabelText("Activity type"), { target: { value: "ride" } });
    expect(screen.queryByLabelText("Exercise 1 name")).toBeNull();
    expect(screen.getByLabelText("Distance (optional)")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(cancel).toHaveBeenCalledOnce();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("sends exact cardio strings while omitting blank optional targets", async () => {
    const saved = vi.fn();
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: "ride" }, 201));
    vi.stubGlobal("fetch", fetchMock);
    renderWithQuery(<TemplateEditor onSaved={saved} onCancel={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Template name"), { target: { value: "Easy ride" } });
    fireEvent.change(screen.getByLabelText("Activity type"), { target: { value: "ride" } });
    fireEvent.change(screen.getByLabelText("Distance (optional)"), { target: { value: "12.250" } });
    fireEvent.change(screen.getByLabelText("Distance unit"), { target: { value: "mi" } });
    fireEvent.click(screen.getByRole("button", { name: "Save template" }));
    await waitFor(() => expect(saved).toHaveBeenCalled());
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/templates",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          name: "Easy ride",
          activity_type: "ride",
          prescription: {
            schema_version: 1,
            distance: { value: "12.250", unit: "mi" },
          },
        }),
      }),
    );
  });

  it.each([
    ["Exercise 1 set 1 reps", "5.5", "Reps must be a whole number from 1 to 1000"],
    ["Exercise 1 set 1 reps", "5extra", "Reps must be a whole number from 1 to 1000"],
    ["Duration in minutes (optional)", "45.5", "Duration must be a whole number from 1 to 1440"],
    ["Duration in minutes (optional)", "45min", "Duration must be a whole number from 1 to 1440"],
  ])("rejects and preserves malformed %s value %s", async (label, value, message) => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    renderWithQuery(<TemplateEditor onSaved={vi.fn()} onCancel={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Template name"), { target: { value: "Draft" } });
    if (label.startsWith("Exercise")) {
      fireEvent.change(screen.getByLabelText("Exercise 1 name"), { target: { value: "Squat" } });
    } else {
      fireEvent.change(screen.getByLabelText("Activity type"), { target: { value: "ride" } });
    }
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
    fireEvent.click(screen.getByRole("button", { name: "Save template" }));

    expect((await screen.findByRole("alert")).textContent).toContain(message);
    expect((screen.getByLabelText(label) as HTMLInputElement).value).toBe(value);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("TemplateDetailPage", () => {
  it("archives once, invalidates canonical template queries, and shows archive state", async () => {
    const template = {
      id: "ride",
      name: "Easy ride",
      activity_type: "ride",
      prescription: { schema_version: 1, duration_minutes: 45 },
      archived_at: null,
    };
    const archived = { ...template, archived_at: "2026-09-21T12:00:00Z" };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(template))
      .mockResolvedValueOnce(jsonResponse(archived))
      .mockResolvedValueOnce(jsonResponse(archived));
    vi.stubGlobal("fetch", fetchMock);
    const queryClient = renderWithQuery(<TemplateDetailPage templateId="ride" />);
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    fireEvent.click(await screen.findByRole("button", { name: "Archive template" }));
    expect(await screen.findByText("Archived")).not.toBeNull();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/templates/ride/archive",
      expect.objectContaining({ method: "POST" }),
    );
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["templates"] });
    expect(screen.queryByRole("button", { name: "Archive template" })).toBeNull();
  });
});
