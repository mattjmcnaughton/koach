import { StrictMode, useCallback, useEffect, useMemo, useReducer, useState } from "react";
import { createRoot } from "react-dom/client";
import { AppContext, type AppApi, type SheetRequest, type Toast } from "./src/context";
import { sampleState, todayISO } from "./src/domain";
import { EntrySheet, GoalSheet, PlanSheet, PracticeSheet, ProfileSheet, RecordSheet, SeasonSheet, TemplateSheet, UsualMealSheet, ExerciseLibrarySheet } from "./src/sheets";
import { PlannedWorkoutSheet, ProgramSheet, ProposalSheet } from "./src/plans";
import { reducer } from "./src/state";
import { Icon, type IconName } from "./src/ui";
import { LogView, SeasonView, TodayView, WeekView, YouView } from "./src/views";

type Tab = "today" | "week" | "log" | "season" | "you";

const TABS: { id: Tab; label: string; icon: IconName }[] = [
  { id: "today", label: "Today", icon: "today" },
  { id: "week", label: "Week", icon: "week" },
  { id: "log", label: "Log", icon: "log" },
  { id: "season", label: "Season", icon: "season" },
  { id: "you", label: "You", icon: "you" },
];

function SheetHost({ sheet, onClose }: { sheet: SheetRequest; onClose: () => void }) {
  switch (sheet.kind) {
    case "entry":
      return <EntrySheet date={sheet.date} entryKind={sheet.entryKind} entryId={sheet.entryId} onClose={onClose} />;
    case "record":
      return <RecordSheet planId={sheet.planId} preset={sheet.preset} onClose={onClose} />;
    case "plan":
      return <PlanSheet date={sheet.date} onClose={onClose} />;
    case "template":
      return <TemplateSheet templateId={sheet.templateId} onClose={onClose} />;
    case "goal":
      return <GoalSheet seasonId={sheet.seasonId} goalId={sheet.goalId} onClose={onClose} />;
    case "practice":
      return <PracticeSheet seasonId={sheet.seasonId} goalId={sheet.goalId} practiceId={sheet.practiceId} onClose={onClose} />;
    case "season":
      return <SeasonSheet seasonId={sheet.seasonId} onClose={onClose} />;
    case "profile":
      return <ProfileSheet onClose={onClose} />;
    case "exercises":
      return <ExerciseLibrarySheet onClose={onClose} />;
    case "proposal":
      return <ProposalSheet proposalId={sheet.proposalId} onClose={onClose} />;
    case "program":
      return <ProgramSheet programId={sheet.programId} onClose={onClose} />;
    case "plannedWorkout":
      return <PlannedWorkoutSheet planId={sheet.planId} onClose={onClose} />;
    case "usualMeal":
      return <UsualMealSheet usualMealId={sheet.usualMealId} onClose={onClose} />;
  }
}

function App() {
  const [state, dispatch] = useReducer(reducer, undefined, sampleState);
  const [tab, setTab] = useState<Tab>("today");
  const [sheets, setSheets] = useState<SheetRequest[]>([]);
  const [toast, setToast] = useState<(Toast & { id: number }) | null>(null);
  const today = todayISO();
  const [weekFocus, setWeekFocus] = useState(today);
  const showWeek = useCallback((date: string) => {
    setWeekFocus(date);
    setTab("week");
    window.scrollTo({ top: 0 });
  }, []);

  const open = useCallback((sheet: SheetRequest) => setSheets((s) => [...s, sheet]), []);
  const showToast = useCallback((t: Toast) => setToast({ ...t, id: Date.now() }), []);
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 5000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const api = useMemo<AppApi>(() => ({ state, today, dispatch, open, toast: showToast, showWeek }), [state, today, open, showToast, showWeek]);
  const top = sheets[sheets.length - 1];

  return (
    <AppContext.Provider value={api}>
      <div className="mx-auto min-h-dvh max-w-lg px-4 pt-safe pb-28">
        <p className="mt-3 inline-flex rounded-full bg-cream-deep px-3 py-1 text-xs font-medium text-muted">Koach prototype · sample data</p>
        <main className="mt-2">
          {tab === "today" && <TodayView />}
          {tab === "week" && <WeekView key={weekFocus} focus={weekFocus} />}
          {tab === "log" && <LogView />}
          {tab === "season" && <SeasonView />}
          {tab === "you" && <YouView />}
        </main>
      </div>
      <nav className="fixed inset-x-0 bottom-0 z-10 border-t border-line bg-card/95 pb-safe backdrop-blur" aria-label="Main">
        <ul className="mx-auto grid max-w-lg grid-cols-5">
          {TABS.map((t) => (
            <li key={t.id}>
              <button
                type="button"
                aria-current={tab === t.id ? "page" : undefined}
                onClick={() => {
                  if (t.id === "week") setWeekFocus(today);
                  setTab(t.id);
                  window.scrollTo({ top: 0 });
                }}
                className={`flex w-full flex-col items-center gap-0.5 py-2.5 text-xs font-semibold ${tab === t.id ? "text-pine-strong" : "text-muted hover:text-ink"}`}
              >
                <Icon name={t.icon} className="size-6" />
                {t.label}
              </button>
            </li>
          ))}
        </ul>
      </nav>
      {toast && (
        <div role="status" className="fixed inset-x-4 bottom-24 z-20 mx-auto flex max-w-md items-center gap-3 rounded-2xl bg-ink px-4 py-3 text-sm text-cream shadow-lg">
          <span className="flex-1">{toast.message}</span>
          {toast.action && (
            <button
              type="button"
              className="rounded-lg px-2 py-1 font-semibold text-pine-soft underline-offset-2 hover:underline"
              onClick={() => {
                toast.action?.run();
                setToast(null);
              }}
            >
              {toast.action.label}
            </button>
          )}
        </div>
      )}
      {top && <SheetHost key={sheets.length} sheet={top} onClose={() => setSheets((s) => s.slice(0, -1))} />}
    </AppContext.Provider>
  );
}

const root = document.getElementById("root");
if (root) {
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}
