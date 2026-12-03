import { ApiError, apiFetch } from "@/lib/api";
import { failureText, ghostButton } from "@/ui";
import { useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import type { Tree } from "./format";

type Item = { id: string; title: string };

type CurrentTree = { current: Tree | null } | undefined;

// One queue per system, so each save starts from what the one before it left
// and two quick taps never overwrite each other (constitution 3.4).
const queues = new Map<string, Promise<unknown>>();

/**
 * Link or unlink one goal and one system (T75). The change goes into the cached
 * season at once, saves are queued per system and each sends the goals the
 * cache holds then, and Season reads the server back once the last one lands.
 */
export function useServe() {
  const queryClient = useQueryClient();
  return (systemId: string, goalId: string, on: boolean): Promise<void> => {
    let sent: string[] = [];
    const set = (goalIds: (current: string[]) => string[]) =>
      queryClient.setQueriesData<CurrentTree>({ queryKey: ["season", "current"] }, (data) => {
        if (!data?.current) return data;
        return {
          current: {
            ...data.current,
            goals: data.current.goals.map((g) => ({
              ...g,
              systems: g.systems.map((s) =>
                s.system.id === systemId
                  ? { ...s, system: { ...s.system, goal_ids: goalIds(s.system.goal_ids) } }
                  : s,
              ),
            })),
          },
        };
      });
    const run = async () => {
      await queryClient.cancelQueries({ queryKey: ["season", "current"] });
      set((ids) => {
        const others = ids.filter((g) => g !== goalId);
        sent = on ? [...others, goalId] : others;
        return sent;
      });
      await apiFetch("/api/systems/{system_id}", {
        method: "patch",
        params: { system_id: systemId },
        body: { goal_ids: sent },
      });
    };
    const before = queues.get(systemId) ?? Promise.resolve();
    const mine = before.catch(() => undefined).then(run);
    queues.set(systemId, mine);
    const settle = async () => {
      if (queues.get(systemId) !== mine) return;
      queues.delete(systemId);
      await queryClient.invalidateQueries({ queryKey: ["season"] });
    };
    return mine.then(settle, async (error: unknown) => {
      await settle();
      throw error;
    });
  };
}

const chip =
  "inline-flex min-h-9 items-center gap-1 rounded-full px-3 text-xs font-semibold transition-[background-color,border-color,color,transform] duration-300 tap-44";

/**
 * The links between a goal and the systems serving it, edited in place (T75):
 * read as quiet chips, and after Change every candidate as a toggle that saves
 * at once. The chip shows the change on the tap; the server confirms it. A
 * refusal is named beside the chips, and a lost request offers Try again.
 */
export function LinkChips({
  label,
  name,
  items,
  linked,
  save,
  guard,
  extra,
}: {
  /** "Served by", "Serves". */
  label: string;
  /** Whose links these are, for the controls' spoken names. */
  name: string;
  items: Item[];
  linked: Set<string>;
  save: (id: string, on: boolean) => Promise<void>;
  /** Why a change can't be made, said without asking the server; null if it can. */
  guard?: (id: string, on: boolean, shown: Set<string>) => string | null;
  /** One more control shown while changing, such as + New system. */
  extra?: ReactNode;
}) {
  const [editing, setEditing] = useState(false);
  const [failed, setFailed] = useState<{
    id: string;
    on: boolean;
    text: string;
    retry: boolean;
  } | null>(null);
  const shown = linked;
  const toggle = (id: string, on: boolean) => {
    const refused = guard?.(id, on, shown);
    if (refused) {
      setFailed({ id, on, text: refused, retry: false });
      return;
    }
    setFailed(null);
    save(id, on).catch((error: unknown) => {
      // A refusal fails the same way again; only a lost request is worth retrying.
      const refused = error instanceof ApiError && error.status < 500;
      setFailed({ id, on, text: failureText(error), retry: !refused });
    });
  };

  const titled = items.filter((i) => shown.has(i.id));
  return (
    <div className="mt-2 flex flex-wrap items-center gap-x-1.5 gap-y-1">
      <span className="mr-0.5 text-xs text-muted">{label}</span>
      {editing ? (
        <fieldset className="contents">
          <legend className="sr-only">{`${label}: ${name}`}</legend>
          {items.map((item) => {
            const on = shown.has(item.id);
            return (
              <button
                key={item.id}
                type="button"
                aria-pressed={on}
                onClick={() => toggle(item.id, !on)}
                className={`${chip} border active:scale-95 ${
                  on
                    ? "border-transparent bg-pine-soft text-pine-strong"
                    : "border-transparent bg-cream-deep text-ink [@media(hover:hover)]:hover:bg-line"
                }`}
              >
                {on && <span aria-hidden="true">✓</span>}
                {item.title}
              </button>
            );
          })}
          {extra}
        </fieldset>
      ) : (
        titled.map((item) => (
          <span key={item.id} className={`${chip} bg-cream text-ink`}>
            {item.title}
          </span>
        ))
      )}
      <button
        type="button"
        aria-expanded={editing}
        aria-label={
          editing
            ? `Done changing what ${name} links to`
            : `Change ${label.toLowerCase()} for ${name}`
        }
        onClick={() => {
          setEditing(!editing);
          setFailed(null);
        }}
        className={`${ghostButton} -my-1 min-h-9 px-2 text-xs tap-44`}
      >
        {editing ? "Done" : "Change"}
      </button>
      {failed && (
        <p role="alert" className="w-full rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          {failed.text}{" "}
          {failed.retry && (
            <button
              type="button"
              onClick={() => toggle(failed.id, failed.on)}
              className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
            >
              Try again
            </button>
          )}
        </p>
      )}
    </div>
  );
}
