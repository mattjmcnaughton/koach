import { ApiError, apiFetch } from "@/lib/api";
import { type PushState, disable, enable, pushState } from "@/lib/push";
import { sectionTitle } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { hhmm, remindersKey, spoken, useReminders } from "./reminders";

type Times = { workout_at: string | null; logging_at: string | null };

// Suggested when a reminder is first turned on (core refactor plan, defaults).
const rows: { key: keyof Times; title: string; line: string; suggested: string }[] = [
  {
    key: "workout_at",
    title: "Workout",
    line: "If today's planned workout isn't done yet. Never on an off day.",
    suggested: "18:00",
  },
  {
    key: "logging_at",
    title: "Logging",
    line: "If no food or a daily habit is recorded today.",
    suggested: "20:30",
  },
];

/**
 * You › Reminders (T79): two times, each with a switch, and Notifications on
 * this device. Only the person sets these; no agent can.
 */
export function RemindersCard() {
  const saved = useReminders();
  const client = useQueryClient();
  // The change shows at once and stays while it saves, or after a failure.
  const [draft, setDraft] = useState<Times | null>(null);
  const save = useMutation({
    // Saves go one at a time, in order, so a later change is never overwritten
    // by an earlier one that reaches the server after it.
    scope: { id: "reminders" },
    mutationFn: (body: Times) => apiFetch("/api/reminders", { method: "put", body }),
    onSuccess: (result, body) => {
      client.setQueryData(remindersKey, result);
      // A newer change still saving stays on screen.
      setDraft((current) => (current === body ? null : current));
    },
  });

  if (saved.isError) {
    return (
      <div role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
        <p>Koach couldn't load your reminders.</p>
        <button
          type="button"
          onClick={() => saved.refetch()}
          className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
        >
          Load again
        </button>
      </div>
    );
  }
  if (!saved.data) return <p className="text-sm text-muted">Loading…</p>;

  const shown: Times = draft ?? {
    workout_at: hhmm(saved.data.workout_at),
    logging_at: hhmm(saved.data.logging_at),
  };
  const change = (next: Times) => {
    setDraft(next);
    save.mutate(next);
  };

  return (
    <div className="space-y-4">
      <section aria-labelledby="times-title" className="rounded-3xl bg-card p-4 shadow-soft">
        <h2 id="times-title" className={sectionTitle}>
          When to remind you
        </h2>
        <p className="mt-1 text-sm text-muted">
          Only when something is still open, once a day each.
        </p>
        <ul className="-mx-2 mt-2 divide-y divide-line">
          {rows.map((row) => {
            const value = shown[row.key];
            return (
              <li key={row.key} className="space-y-2 px-2 py-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-semibold">{row.title}</p>
                    <p className="text-xs text-muted">{row.line}</p>
                  </div>
                  <label className="relative inline-flex size-11 shrink-0 cursor-pointer items-center justify-center">
                    <input
                      type="checkbox"
                      role="switch"
                      aria-checked={value !== null}
                      aria-label={`${row.title} reminder`}
                      checked={value !== null}
                      onChange={() =>
                        change({ ...shown, [row.key]: value === null ? row.suggested : null })
                      }
                      className="peer absolute inset-0 size-full cursor-pointer appearance-none rounded-full"
                    />
                    <span
                      aria-hidden="true"
                      className="pointer-events-none h-6 w-10 rounded-full bg-line-strong transition-colors duration-300 peer-checked:bg-pine peer-focus-visible:ring-2 peer-focus-visible:ring-pine peer-focus-visible:ring-offset-2"
                    />
                    <span
                      aria-hidden="true"
                      className="pointer-events-none absolute left-1.5 size-5 rounded-full bg-card shadow-soft transition-transform duration-300 peer-checked:translate-x-4"
                    />
                  </label>
                </div>
                {value !== null && (
                  <label className="flex items-center justify-between gap-3 text-sm">
                    <span className="text-muted">At</span>
                    <input
                      type="time"
                      aria-label={`${row.title} reminder time`}
                      value={value}
                      step={60}
                      onChange={(event) =>
                        event.target.value && change({ ...shown, [row.key]: event.target.value })
                      }
                      className="min-h-11 rounded-2xl bg-cream-deep px-3 text-sm"
                    />
                  </label>
                )}
              </li>
            );
          })}
        </ul>
        {save.isError && draft && (
          <div role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
            <p>
              {save.error instanceof ApiError && save.error.code !== "network_error"
                ? "Koach couldn't save your reminders."
                : "That didn't reach Koach."}{" "}
              Nothing changed.
            </p>
            <button
              type="button"
              onClick={() => save.mutate(draft)}
              className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
            >
              Try again
            </button>
          </div>
        )}
        <p className="mt-2 text-xs text-muted">
          Times are in your time zone. A Focus mode on your phone can still silence them.
        </p>
      </section>
      <NotificationsSection serverKey={saved.data.vapid_public_key ?? null} times={shown} />
    </div>
  );
}

const stateLines: Record<Exclude<PushState, "hidden" | "on" | "off">, string> = {
  needs_home_screen:
    "On iPhone, reminders reach Koach only from its Home Screen icon. In Safari, tap Share, then Add to Home Screen, and open Koach from there.",
  unsupported: "This browser can't show notifications. Try Safari on iPhone, or Chrome.",
  blocked:
    "Notifications are blocked for Koach. On iPhone: Settings › Notifications › Koach › Allow Notifications.",
};

function NotificationsSection({ serverKey, times }: { serverKey: string | null; times: Times }) {
  const state = useQuery({
    queryKey: ["push-state", serverKey],
    queryFn: () => pushState(serverKey),
  });
  const client = useQueryClient();
  const [failed, setFailed] = useState<string | null>(null);
  const toggle = useMutation({
    // Called straight from the tap, so iOS shows its prompt.
    mutationFn: async (on: boolean) => {
      setFailed(null);
      if (!on) return disable();
      if (serverKey && !(await enable(serverKey))) {
        setFailed("Notifications weren't allowed, so Koach can't remind you here.");
      }
    },
    onError: () => setFailed("Couldn't turn on notifications. Try again."),
    onSettled: () => client.invalidateQueries({ queryKey: ["push-state"] }),
  });

  const current = state.data;
  if (current === "hidden") {
    return (
      <section className="rounded-3xl bg-card p-4 text-sm text-muted shadow-soft">
        Notifications aren't set up on this Koach server yet, so no reminder can be sent.
      </section>
    );
  }
  const noTimes = !times.workout_at && !times.logging_at;
  return (
    <section
      aria-labelledby="notifications-title"
      className="space-y-3 rounded-3xl bg-card p-4 shadow-soft"
    >
      <h2 id="notifications-title" className={sectionTitle}>
        Notifications on this device
      </h2>
      {current === undefined ? (
        <p className="text-sm text-muted">Checking…</p>
      ) : current === "on" ? (
        <>
          <p className="text-sm">
            <span className="font-semibold text-pine-strong">On.</span>{" "}
            {noTimes
              ? "Turn on a reminder above to choose when."
              : "Reminders come here at the times above."}
          </p>
          <button
            type="button"
            disabled={toggle.isPending}
            onClick={() => toggle.mutate(false)}
            className="inline-flex min-h-11 items-center justify-center rounded-2xl px-4 text-sm font-semibold text-muted transition-colors hover:bg-cream disabled:opacity-50"
          >
            Turn off on this device
          </button>
        </>
      ) : current === "off" ? (
        <>
          <p className="text-sm text-muted">
            Allow notifications so Koach can remind you on this device.
          </p>
          <button
            type="button"
            disabled={toggle.isPending}
            onClick={() => toggle.mutate(true)}
            className="inline-flex min-h-11 w-full items-center justify-center rounded-2xl bg-pine px-4 text-sm font-semibold text-on-pine transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50"
          >
            {toggle.isPending ? "Allowing…" : "Allow notifications"}
          </button>
        </>
      ) : (
        <p className="rounded-2xl bg-cream px-3 py-3 text-sm">{stateLines[current]}</p>
      )}
      {failed && (
        <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          {failed}
        </p>
      )}
      {current === "on" && times.workout_at && (
        <p className="text-xs text-muted">Next workout check at {spoken(times.workout_at)}.</p>
      )}
    </section>
  );
}
