import { createContext, useContext } from "react";
import type { EntryKind, OutcomeKind, State } from "./domain";
import type { Action } from "./state";

export type SheetRequest =
  | { kind: "entry"; date: string; entryKind?: EntryKind; entryId?: string }
  | { kind: "record"; planId: string; preset?: OutcomeKind }
  | { kind: "plan"; date: string }
  | { kind: "template"; templateId?: string }
  | { kind: "goal"; seasonId: string; goalId?: string }
  | { kind: "practice"; seasonId: string; goalId: string; practiceId?: string }
  | { kind: "season"; seasonId?: string }
  | { kind: "profile" }
  | { kind: "usualMeal"; usualMealId: string }
  | { kind: "exercises" };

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
}

export const AppContext = createContext<AppApi | null>(null);

export function useApp(): AppApi {
  const api = useContext(AppContext);
  if (!api) throw new Error("useApp outside AppContext");
  return api;
}
