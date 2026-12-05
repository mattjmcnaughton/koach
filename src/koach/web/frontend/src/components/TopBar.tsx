import { TellField } from "@/components/TellKoach";
import { WIDE } from "@/features/conversation/ConversationSheet";
import { EntrySheet, type Open } from "@/features/log/EntryRows";
import { type Units, todayIn } from "@/features/log/measurements";
import { logChoices } from "@/features/today/TodayLog";
import { useDayLog } from "@/features/today/dayLog";
import { apiFetch } from "@/lib/api";
import { useMedia } from "@/lib/useMedia";
import { Icon, primaryButton } from "@/ui";
import { useQuery } from "@tanstack/react-query";
import { useRouterState } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { screenWidth } from "./screenWidth";

const short = (iso: string, withDay = false) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    ...(withDay ? { weekday: "short" } : {}),
    day: "numeric",
    month: "short",
  });

// The web's top bar (mock 7, audit A7): the screen's day or range, the Tell
// Koach field with ⌘K, and one primary, Log, which adds to today in Week's
// words. It is not on a phone, which has the Koach tab and Today's add row.
export function TopBar({ workout }: { workout: boolean }) {
  return useMedia(WIDE) ? <Bar workout={workout} /> : null;
}

function Bar({ workout }: { workout: boolean }) {
  const path = useRouterState({ select: (state) => state.location.pathname });
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const today = profile.data ? todayIn(profile.data.time_zone) : null;
  const tree = useQuery({
    queryKey: ["season", "current", today],
    enabled: today !== null,
    queryFn: () => apiFetch("/api/seasons/current", { query: { on: today ?? "" } }),
  });
  const season = tree.data?.current?.season;
  const label =
    path === "/today" && today
      ? short(today, true)
      : path === "/season" && season
        ? `${short(season.starts_on)} – ${season.ends_on ? short(season.ends_on) : "open"}`
        : null;
  return (
    <header className="sticky top-0 z-10 h-[3.75rem] border-b border-line bg-cream/95 backdrop-blur">
      {/* The screen's own column, so the bar's edges line up with it. */}
      <div
        className={`mx-auto flex h-full w-full items-center gap-4 pr-[max(var(--safe-right),2rem)] pl-8 ${screenWidth(path)}`}
      >
        {label && <p className="shrink-0 text-sm font-semibold tabular-nums">{label}</p>}
        {!workout && <TellField />}
        <span className="flex-1" />
        {today && profile.data && <LogMenu today={today} units={profile.data.units} />}
      </div>
    </header>
  );
}

function LogMenu({ today, units }: { today: string; units: Units }) {
  const [menu, setMenu] = useState(false);
  const [open, setOpen] = useState<Open>(null);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!menu) return;
    const away = (event: Event) => {
      if (!box.current?.contains(event.target as Node)) setMenu(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setMenu(false);
      button.current?.focus();
    };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", away);
      document.removeEventListener("keydown", onKey);
    };
  }, [menu]);
  return (
    <div ref={box} className="relative">
      <button
        ref={button}
        type="button"
        aria-haspopup="true"
        aria-expanded={menu}
        aria-controls={menu ? "log-menu" : undefined}
        onClick={() => setMenu(!menu)}
        className={primaryButton}
      >
        <Icon name="plus" />
        Log
      </button>
      {menu && (
        <LogList
          today={today}
          onPick={(add) => {
            setMenu(false);
            setOpen(add);
          }}
        />
      )}
      {open && <EntrySheet open={open} units={units} onClose={() => setOpen(null)} />}
    </div>
  );
}

// The day's log is read only once the menu opens, so other screens' reads stay their own.
function LogList({ today, onPick }: { today: string; onPick: (add: Open) => void }) {
  const log = useDayLog(today);
  const steps = log.data?.entries.find((e) => e.measurement?.kind === "steps");
  return (
    <ul
      id="log-menu"
      aria-label="Add to today"
      className="absolute top-full right-0 z-20 mt-2 w-52 overflow-hidden rounded-2xl border border-line bg-card py-1 shadow-dock"
    >
      {logChoices(today, steps).map(([label, add]) => (
        <li key={label}>
          <button
            type="button"
            onClick={() => onPick(add)}
            className="flex min-h-11 w-full items-center px-4 text-left text-sm font-semibold [@media(hover:hover)]:hover:bg-cream"
          >
            {label}
          </button>
        </li>
      ))}
    </ul>
  );
}
