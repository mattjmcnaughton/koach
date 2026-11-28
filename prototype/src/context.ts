import { createContext, useContext } from "react";
import type { Activity, EntryKind, MeasurementName, OutcomeKind, State } from "./domain";
import type { PersonChange } from "./offers";
import type { Action } from "./state";

export type SheetRequest =
  | { kind: "entry"; date: string; entryKind?: EntryKind; entryId?: string; measurement?: MeasurementName }
  | { kind: "record"; planId: string; preset?: OutcomeKind }
  | { kind: "plan"; date: string }
  | { kind: "template"; templateId?: string }
  | { kind: "goal"; seasonId: string; goalId?: string }
  | { kind: "system"; goalId: string; systemId?: string }
  | { kind: "habit"; systemId: string; habitId?: string }
  | { kind: "season"; seasonId?: string }
  | { kind: "profile" }
  | { kind: "usualMeal"; usualMealId: string }
  | { kind: "exercises" }
  | { kind: "goalValue"; goalId: string; on?: string }
  /** The person's own multi-item change, listed before it applies. */
  | { kind: "confirm"; change: PersonChange }
  | { kind: "program"; programId: string }
  | { kind: "plannedWorkout"; planId: string }
  | { kind: "conversation"; turnId?: string; compose?: boolean }
  | { kind: "progressionRule"; activity?: Activity }
  | { kind: "library"; section: "workouts" | "programs" };

export interface Toast {
  message: string;
  action?: { label: string; run: () => void };
}

export interface AppApi {
  state: State;
  today: string;
  dispatch: (action: Action) => void;
  open: (sheet: SheetRequest) => void;
  toast: (toast: Toast) => void;
  /** Switch to the week view, showing the week containing the date. */
  showWeek: (date: string) => void;
  /** Open the conversation sheet, optionally scrolled to one turn. Closes any other open sheets. */
  showConversation: (turnId?: string) => void;
  /** Prototype only: the next request typed to Koach fails once, to show that nothing typed is lost. */
  failNext: boolean;
  setFailNext: (fail: boolean) => void;
  /** Open the conversation over the current sheet and send a request in the person's words. */
  askAgent: (text: string) => void;
}

export const AppContext = createContext<AppApi | null>(null);

export function useApp(): AppApi {
  const api = useContext(AppContext);
  if (!api) throw new Error("useApp outside AppContext");
  return api;
}
