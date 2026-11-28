import { StrictMode, useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { AppContext, type AppApi, type SheetRequest, type Toast } from "./src/context";
import { sampleState, todayISO } from "./src/domain";
import { EntrySheet, GoalSheet, GoalValueSheet, PlanSheet, HabitSheet, ProfileSheet, ProgressionRuleSheet, RecordSheet, SeasonSheet, SystemSheet, TemplateSheet, UsualMealSheet, ExerciseLibrarySheet } from "./src/sheets";
import { ConfirmSheet, LibrarySheet, PlannedWorkoutSheet, ProgramSheet } from "./src/plans";
import { reducer } from "./src/state";
import { converse } from "./src/agent";
import { ConversationSheet } from "./src/agentView";
import { QuickChips, TellKoachBar } from "./src/shell";
import { Icon, type IconName } from "./src/ui";
import { SeasonView, TodayView, WeekView, YouView } from "./src/views";

type Tab = "today" | "week" | "season" | "you";

const TABS: { id: Tab; label: string; icon: IconName }[] = [
  { id: "today", label: "Today", icon: "today" },
  { id: "week", label: "Week", icon: "week" },
  { id: "season", label: "Season", icon: "season" },
  { id: "you", label: "You", icon: "you" },
];

function SheetHost({ sheet, onClose }: { sheet: SheetRequest; onClose: () => void }) {
  switch (sheet.kind) {
    case "entry":
      return <EntrySheet date={sheet.date} entryKind={sheet.entryKind} entryId={sheet.entryId} measurement={sheet.measurement} onClose={onClose} />;
    case "record":
      return <RecordSheet planId={sheet.planId} preset={sheet.preset} onClose={onClose} />;
    case "plan":
      return <PlanSheet date={sheet.date} onClose={onClose} />;
    case "template":
      return <TemplateSheet templateId={sheet.templateId} onClose={onClose} />;
    case "goal":
      return <GoalSheet seasonId={sheet.seasonId} goalId={sheet.goalId} onClose={onClose} />;
    case "habit":
      return <HabitSheet systemId={sheet.systemId} habitId={sheet.habitId} onClose={onClose} />;
    case "system":
      return <SystemSheet goalId={sheet.goalId} systemId={sheet.systemId} onClose={onClose} />;
    case "season":
      return <SeasonSheet seasonId={sheet.seasonId} onClose={onClose} />;
    case "profile":
      return <ProfileSheet onClose={onClose} />;
    case "exercises":
      return <ExerciseLibrarySheet onClose={onClose} />;
    case "goalValue":
      return <GoalValueSheet goalId={sheet.goalId} on={sheet.on} onClose={onClose} />;
    case "confirm":
      return <ConfirmSheet change={sheet.change} onClose={onClose} />;
    case "program":
      return <ProgramSheet programId={sheet.programId} onClose={onClose} />;
    case "plannedWorkout":
      return <PlannedWorkoutSheet planId={sheet.planId} onClose={onClose} />;
    case "usualMeal":
      return <UsualMealSheet usualMealId={sheet.usualMealId} onClose={onClose} />;
    case "progressionRule":
      return <ProgressionRuleSheet activity={sheet.activity} onClose={onClose} />;
    case "conversation":
      return <ConversationSheet focusId={sheet.turnId} compose={sheet.compose} onClose={onClose} />;
    case "library":
      return <LibrarySheet section={sheet.section} onClose={onClose} />;
  }
}

/** A popover, so it shows above an open sheet too. */
function ToastView({ toast, onDone }: { toast: Toast; onDone: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    el?.showPopover?.();
    return () => {
      if (el?.isConnected) el.hidePopover?.();
    };
  }, []);
  return (
    <div
      ref={ref}
      popover="manual"
      role="status"
      className="inset-x-4 top-auto bottom-52 mx-auto mb-0 flex w-auto max-w-md items-center gap-2 rounded-2xl border-0 bg-ink py-1.5 pr-2 pl-4 text-sm text-cream shadow-dock sm:bottom-60"
    >
      <span className="flex-1 py-1.5">{toast.message}</span>
      {toast.action && (
        <button
          type="button"
          className="min-h-11 shrink-0 rounded-xl px-3 font-semibold text-pine-soft hover:bg-white/10"
          onClick={() => {
            toast.action?.run();
            onDone();
          }}
        >
          {toast.action.label}
        </button>
      )}
    </div>
  );
}

function App() {
  const [state, dispatch] = useReducer(reducer, undefined, sampleState);
  const [tab, setTab] = useState<Tab>("today");
  const [sheets, setSheets] = useState<SheetRequest[]>([]);
  const [toast, setToast] = useState<(Toast & { id: number }) | null>(null);
  const [failNext, setFailNext] = useState(false);
  const today = todayISO();
  const [weekFocus, setWeekFocus] = useState(today);
  const showWeek = useCallback((date: string) => {
    setWeekFocus(date);
    setTab("week");
    window.scrollTo({ top: 0 });
  }, []);

  const showConversation = useCallback((turnId?: string) => setSheets([{ kind: "conversation", turnId }]), []);
  const askAgent = useCallback(
    (text: string) => {
      // On top of whatever is open, so closing the conversation returns there.
      setSheets((s) => [...s, { kind: "conversation" }]);
      converse(state, today, dispatch, text);
    },
    [state, today],
  );

  const open = useCallback((sheet: SheetRequest) => setSheets((s) => [...s, sheet]), []);
  const showToast = useCallback((t: Toast) => setToast({ ...t, id: Date.now() }), []);
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 5000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const api = useMemo<AppApi>(
    () => ({ state, today, dispatch, open, toast: showToast, showWeek, showConversation, askAgent, failNext, setFailNext }),
    [state, today, open, showToast, showWeek, showConversation, askAgent, failNext],
  );
  const top = sheets[sheets.length - 1];

  return (
    <AppContext.Provider value={api}>
      <div className="mx-auto min-h-dvh max-w-lg px-4 pt-safe pb-52">
        <main className="pt-2">
          {tab === "today" && <TodayView />}
          {tab === "week" && <WeekView key={weekFocus} focus={weekFocus} />}
          {tab === "season" && <SeasonView />}
          {tab === "you" && <YouView />}
        </main>
      </div>
      {/* The dock: quick-add chips, the Tell Koach bar and the tabs. Edge to edge on a phone; a panel rising from the bottom edge, a little wider than the column, on wider screens. */}
      <div className="fixed inset-x-0 bottom-0 z-10 sm:px-4">
        <nav className="mx-auto border-t border-line bg-card pb-safe sm:max-w-xl sm:rounded-t-3xl sm:border-0 sm:pb-2 sm:shadow-dock" aria-label="Main">
          <div className="mx-auto max-w-lg px-4 pt-2.5">
            <QuickChips />
            <TellKoachBar />
          </div>
          <ul className="mx-auto grid max-w-lg grid-cols-4 px-2 pt-1">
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
                  className={`flex min-h-13 w-full flex-col items-center justify-center gap-0.5 text-2xs font-semibold ${tab === t.id ? "text-pine-strong" : "text-muted hover:text-ink"}`}
                >
                  <span className={`grid h-7 w-14 place-items-center rounded-full transition-colors ${tab === t.id ? "bg-pine-soft" : ""}`}>
                    <Icon name={t.icon} className="size-5.5" />
                  </span>
                  {t.label}
                </button>
              </li>
            ))}
          </ul>
        </nav>
      </div>
      {toast && <ToastView key={toast.id} toast={toast} onDone={() => setToast(null)} />}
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
