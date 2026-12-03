import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";

export const card = "space-y-5 rounded-2xl bg-card p-5 shadow-soft";
export const primary =
  "inline-flex min-h-11 items-center justify-center rounded-xl bg-pine px-4 text-base font-semibold text-on-pine transition-[filter,transform] [@media(hover:hover)]:hover:brightness-110 active:scale-[0.98] disabled:opacity-50";
export const secondary =
  "inline-flex min-h-11 items-center justify-center rounded-xl bg-cream-deep px-4 text-base font-semibold text-ink transition-[filter,transform] [@media(hover:hover)]:hover:brightness-95 active:scale-[0.98] disabled:opacity-50";

/**
 * The connect pages' frame: outside the tabs, as sign-in is, since the person
 * arrives from another app. One column at most 480 wide at every width, centred,
 * with no sidebar (R3 TDD 9, design.md). `connect-theme` puts it on the
 * redesign's Figtree and dark values (tokens.css).
 */
export function ConnectFrame({ children }: { children: ReactNode }) {
  return (
    <div className="connect-theme min-h-dvh bg-cream text-ink">
      <main className="mx-auto flex min-h-dvh w-full max-w-[30rem] flex-col gap-4 px-4 pt-[max(var(--safe-top),1.5rem)] pb-[max(var(--safe-bottom),1.5rem)] md:justify-center md:py-10">
        <div className="flex items-center gap-2.5 px-1">
          <img src="/icons/favicon.svg" alt="" className="size-8" />
          <span className="font-display text-xl font-medium text-pine-strong">Koach</span>
        </div>
        {children}
      </main>
    </div>
  );
}

/** A page that can't ask anything: what happened, and a way back to Koach. */
export function EndedCard({
  title,
  line,
  back = "Back to Today",
  children,
}: {
  title: string;
  line: string;
  back?: string;
  children?: ReactNode;
}) {
  return (
    <section aria-labelledby="ended-title" className={card}>
      <div className="space-y-2">
        <h1 id="ended-title" className="font-display text-2xl font-medium">
          {title}
        </h1>
        <p className="text-base text-muted">{line}</p>
      </div>
      <div className="flex flex-col gap-2 sm:flex-row sm:justify-end">
        {children}
        <Link to="/today" className={primary}>
          {back}
        </Link>
      </div>
    </section>
  );
}
