import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";

export const card = "space-y-4 rounded-3xl bg-card p-4 shadow-soft";
export const primary =
  "inline-flex min-h-11 items-center justify-center rounded-2xl bg-pine px-4 text-sm font-semibold text-card transition-[background-color,transform] [@media(hover:hover)]:hover:bg-pine-strong active:scale-[0.98] disabled:opacity-60";
export const secondary =
  "inline-flex min-h-11 items-center justify-center rounded-2xl border border-line-strong bg-card px-4 text-sm font-semibold text-ink transition-[background-color,transform] [@media(hover:hover)]:hover:bg-cream active:scale-[0.98] disabled:opacity-60";

/**
 * The connect pages' frame: outside the tabs, as sign-in is, since the person
 * arrives from another app. One column at most 512 wide at every width, centred,
 * with no sidebar (R3 TDD 9, design.md).
 */
export function ConnectFrame({ children }: { children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-lg flex-col justify-center gap-4 px-4 pt-safe pb-safe md:py-10">
      <div className="flex items-center gap-3 px-1">
        <img src="/icons/favicon.svg" alt="" className="size-10" />
        <span className="font-display text-2xl font-semibold text-pine-strong">Koach</span>
      </div>
      {children}
    </main>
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
      <div className="space-y-1">
        <h1 id="ended-title" className="font-display text-2xl font-semibold">
          {title}
        </h1>
        <p className="text-sm text-muted">{line}</p>
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        {children}
        <Link to="/today" className={primary}>
          {back}
        </Link>
      </div>
    </section>
  );
}
