import { useConversationOpener, useTell } from "@/components/TellKoach";
import { WIDE } from "@/features/conversation/ConversationSheet";
import { AGENT_NAME } from "@/features/conversation/conversation";
import { todayIn } from "@/features/log/measurements";
import { seasonWeek } from "@/features/today/today";
import { apiFetch } from "@/lib/api";
import { signedIn } from "@/lib/session";
import { useMedia } from "@/lib/useMedia";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";

const tabs: { to: "/today" | "/week" | "/season" | "/you"; label: string; icon: ReactNode }[] = [
  {
    to: "/today",
    label: "Today",
    icon: (
      <>
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
      </>
    ),
  },
  {
    to: "/week",
    label: "Week",
    icon: (
      <>
        <rect x="3" y="4.5" width="18" height="16" rx="3" />
        <path d="M3 9.5h18M8 2.5v4M16 2.5v4" />
      </>
    ),
  },
  {
    to: "/season",
    label: "Season",
    icon: <path d="M12 21c-4.5-2.5-7-6-7-10a7 7 0 0 1 14 0c0 4-2.5 7.5-7 10zM12 21V10" />,
  },
  {
    to: "/you",
    label: "You",
    icon: (
      <>
        <circle cx="12" cy="8" r="4" />
        <path d="M4 21c0-4 3.6-7 8-7s8 3 8 7" />
      </>
    ),
  },
];

// One navigation for every width, as in accanto: on a phone it is the tab bar at the
// bottom edge, with Koach in the centre; from md (768 px) up it is a sidebar with the
// logo and the four screens as rows, and Koach opens from the Tell Koach field at the
// top bar (mock 7). The sidebar's foot holds the season's progress and the account.
export function TabBar({ hideOnPhone = false }: { hideOnPhone?: boolean }) {
  const wide = useMedia(WIDE);
  const link = (tab: (typeof tabs)[number]) => (
    <li key={tab.to}>
      <Link
        to={tab.to}
        className="group flex min-h-14 w-full flex-col items-center justify-center gap-0.5 text-2xs font-semibold md:min-h-11 md:flex-row md:justify-start md:gap-3 md:rounded-2xl md:px-3 md:text-sm"
        activeProps={{ className: "text-pine-strong md:bg-pine-soft" }}
        inactiveProps={{ className: "text-muted hover:text-ink md:hover:bg-cream" }}
      >
        {/* On a phone the current tab is its colour alone (A5); in the sidebar the whole row is tinted. */}
        <span className="grid h-7 w-14 place-items-center md:h-auto md:w-auto">
          <TabIcon>{tab.icon}</TabIcon>
        </span>
        {tab.label}
      </Link>
    </li>
  );
  return (
    <nav
      aria-label="Main"
      className={`${hideOnPhone ? "hidden md:block" : ""} fixed inset-x-0 bottom-0 z-10 border-t border-line bg-card pb-safe md:sticky md:top-0 md:flex md:h-dvh md:w-[13.75rem] md:flex-col md:border-t-0 md:border-r md:bg-card md:pt-[max(var(--safe-top),1.5rem)] md:pr-3 md:pl-[max(var(--safe-left),0.75rem)]`}
    >
      <p className="hidden items-center gap-2.5 px-3 pb-6 font-display text-2xl font-medium text-pine-strong md:flex">
        <img src="/icons/favicon.svg" alt="" className="size-7" />
        Koach
      </p>
      <ul className="mx-auto grid max-w-lg grid-cols-5 px-2 md:mx-0 md:flex md:w-full md:max-w-none md:flex-col md:gap-1 md:p-0">
        {tabs.slice(0, 2).map(link)}
        {!wide && <KoachTab />}
        {tabs.slice(2).map(link)}
      </ul>
      {wide && <SidebarFoot />}
    </nav>
  );
}

function TabIcon({ children }: { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      className="size-[1.375rem] md:size-5"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

/** The phone's way into Koach, full screen over the tabs; a dot while it answers or a send failed. */
function KoachTab() {
  const { opened, open } = useConversationOpener();
  const { pending, failure } = useTell();
  const status = pending ? `${AGENT_NAME} is answering…` : failure ? "Not sent" : "";
  return (
    <li>
      <button
        type="button"
        aria-haspopup="dialog"
        aria-expanded={opened !== null}
        aria-describedby={status ? "koach-tab-status" : undefined}
        onClick={() => open()}
        className="flex min-h-14 w-full flex-col items-center justify-center gap-0.5 text-2xs font-semibold text-plum"
      >
        <span className="relative grid h-7 w-14 place-items-center">
          <TabIcon>
            <path d="M4 5.5h16v10H9l-5 4z" />
            <path d="M8.5 10.5h.01M12 10.5h.01M15.5 10.5h.01" strokeWidth={2.4} />
          </TabIcon>
          {pending && (
            <span
              aria-hidden="true"
              className="absolute top-0 right-3 size-2 animate-pulse rounded-full bg-plum ring-2 ring-card"
            />
          )}
          {/* A failed send is a "!" badge, a shape as well as a colour. */}
          {!pending && failure && (
            <span
              aria-hidden="true"
              className="absolute -top-1 right-2 grid size-4 place-items-center rounded-full bg-danger text-[0.625rem] leading-none font-bold text-card ring-2 ring-card"
            >
              !
            </span>
          )}
        </span>
        {AGENT_NAME}
      </button>
      {status && (
        <span id="koach-tab-status" className="sr-only">
          {status}
        </span>
      )}
    </li>
  );
}

/** The season by name, its week and a bar for how far through it is; then who is signed in. */
function SidebarFoot() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => signedIn() });
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const today = profile.data ? todayIn(profile.data.time_zone) : null;
  const tree = useQuery({
    queryKey: ["season", "current", today],
    enabled: today !== null,
    queryFn: () => apiFetch("/api/seasons/current", { query: { on: today ?? "" } }),
  });
  const season = tree.data?.current?.season;
  const week = season && today ? seasonWeek(season.starts_on, today) : null;
  // ends_on is the season's last day, so its week is the season's count.
  const weeks = season?.ends_on ? seasonWeek(season.starts_on, season.ends_on) : null;
  return (
    <div className="mt-auto space-y-3 px-3 pb-[max(var(--safe-bottom),1.25rem)]">
      {season && week !== null && (
        <Link to="/season" className="block">
          <span className="block font-display text-base font-medium">{season.name}</span>
          <span className="block text-sm text-muted">
            Week {week}
            {weeks ? ` of ${weeks}` : ""}
          </span>
          {weeks ? (
            <span className="mt-2 block h-1.5 overflow-hidden rounded-full bg-line-strong">
              <span
                className="block h-full rounded-full bg-pine"
                style={{ width: `${Math.min(100, (week / weeks) * 100)}%` }}
              />
            </span>
          ) : null}
        </Link>
      )}
      {me.data && (
        <p className="truncate border-t border-line pt-3 text-xs text-muted">{me.data.email}</p>
      )}
    </div>
  );
}
