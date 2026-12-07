import { apiFetch } from "@/lib/api";
import { FailureNote, Field, Sheet, failureText, inputClass, saveLabel, toast } from "@/ui";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useMatches } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";

// Report (issue #34, ADR 0022), after accanto's features/bugReport and aleph's
// report-bug.tsx: a button in the corner of every signed-in screen, and Ctrl/⌘ + .,
// open a one-line note. Koach keeps it as the person's own data, with this
// screen's name and route and nothing else; You › Reports lists them.

/** Each screen's name, as its title reads; the route is the template, never the URL. */
const SCREENS: Record<string, string> = {
  "/today": "Today",
  "/week": "Week",
  "/week/log": "Log",
  "/week/review": "Weekly review",
  "/season": "Season",
  "/workout": "Workout",
  "/you": "You",
  "/you/agents": "You › External agents",
  "/you/body-weight": "You › Body weight",
  "/you/data": "You › Where your data goes",
  "/you/instructions": "You › Instructions",
  "/you/model-key": "You › Model key",
  "/you/profile": "You › Profile and calories",
  "/you/progression-rules": "You › Progression rules",
  "/you/off-days": "You › Off days",
  "/you/reminders": "You › Reminders",
  "/you/reports": "You › Reports",
  "/you/skills": "You › Skills",
  "/you/usual-meals": "You › Usual meals",
};

const MAC = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
const SHORTCUT = MAC ? "⌘ ." : "Ctrl .";

/** Where the person is: the leaf route's template and its screen's name. */
export const reportsKey = ["reports"] as const;
/** The person's reports, for You's row and You › Reports. */
export const reportsQuery = {
  queryKey: reportsKey,
  queryFn: () => apiFetch("/api/reports"),
};

export function useHere(): { route: string; screen: string } {
  const route = useMatches({ select: (matches) => matches[matches.length - 1]?.fullPath ?? "/" });
  const path = route.length > 1 ? route.replace(/\/$/, "") : route;
  return { route: path, screen: SCREENS[path] ?? "Koach" };
}

export function ReportButton({ workout }: { workout: boolean }) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  // Ctrl/⌘ + . opens it from anywhere, over a sheet too.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!(event.metaKey || event.ctrlKey) || event.altKey || event.key !== ".") return;
      event.preventDefault();
      setOpen(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return (
    <>
      <button
        ref={button}
        type="button"
        aria-haspopup="dialog"
        aria-keyshortcuts="Control+. Meta+."
        title={`Report (${SHORTCUT})`}
        onClick={() => setOpen(true)}
        // Above the tab bar on a phone, or the workout's own bar; the corner from md up.
        className={`group fixed right-3 z-10 flex h-11 min-w-11 items-center justify-center gap-2 rounded-full border border-line bg-card/95 px-2.5 text-sm font-semibold text-muted shadow-soft backdrop-blur [@media(hover:hover)]:hover:border-pine [@media(hover:hover)]:hover:text-pine-strong md:right-5 md:bottom-5 ${
          workout
            ? "bottom-[calc(5.5rem+var(--safe-bottom))]"
            : "bottom-[calc(5rem+var(--safe-bottom))]"
        }`}
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.8}
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
          className="size-5"
        >
          <path d="M5 21V4M5 4h12l-2.5 4.5L17 13H5" />
        </svg>
        <span className="sr-only md:not-sr-only">Report</span>
        <kbd className="hidden rounded-md border border-line px-1.5 font-sans text-2xs text-faint md:inline">
          {SHORTCUT}
        </kbd>
      </button>
      {open && (
        <ReportSheet
          onClose={() => {
            setOpen(false);
            button.current?.focus({ preventScroll: true });
          }}
        />
      )}
    </>
  );
}

function ReportSheet({ onClose }: { onClose: () => void }) {
  const here = useHere();
  const [note, setNote] = useState("");
  // One ID per sheet: saving again after a failure can't keep it twice (3.4).
  const [id] = useState(() => crypto.randomUUID());
  const queryClient = useQueryClient();
  const file = useMutation({
    mutationFn: () =>
      apiFetch("/api/reports", {
        method: "post",
        body: { id, note: note.trim(), screen: here.screen, route: here.route },
      }),
    onSuccess: () => {
      toast("Report saved.");
      void queryClient.invalidateQueries({ queryKey: reportsKey });
      onClose();
    },
  });
  return (
    <Sheet
      title="Report"
      busy={file.isPending}
      onClose={onClose}
      onSubmit={() => note.trim() && !file.isPending && file.mutate()}
      submitLabel={saveLabel("Save", file.isPending, file.error)}
    >
      <Field label="What happened, or what should change?">
        {(id) => (
          <input
            id={id}
            type="text"
            required
            maxLength={280}
            autoComplete="off"
            enterKeyHint="send"
            value={note}
            onChange={(event) => setNote(event.target.value)}
            className={inputClass}
          />
        )}
      </Field>
      <div className="space-y-1.5 rounded-2xl bg-cream px-3 py-3 text-sm">
        <p className="text-muted">
          Saved to Koach with this screen and its route, and nothing else. Only you see it, in You ›
          Reports.
        </p>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 pt-1 text-xs">
          <dt className="text-muted">Screen</dt>
          <dd>{here.screen}</dd>
          <dt className="text-muted">Route</dt>
          <dd className="font-mono">{here.route}</dd>
        </dl>
      </div>
      {file.error != null && <FailureNote>{failureText(file.error)}</FailureNote>}
    </Sheet>
  );
}
