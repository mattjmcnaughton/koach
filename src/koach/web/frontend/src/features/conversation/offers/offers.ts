// What an offer card shows (TDD R2 9, design.md Offers), kept free of React so
// it is tested on its own. Every line is the server's; the title is the model's,
// shown as plain text (constitution 4.3).
import { AGENT_NAME } from "@/features/conversation/conversation";
import type { ApiResult } from "@/lib/api";

export type Offer = ApiResult<"/api/offers/{offer_id}">;

/** A drafting offer's lines as they stream, before its Turn is done. */
export interface DraftedLines {
  offerId: string;
  lines: { position: number; line: string }[];
}

/** An `offer` event's lines added to what streamed before; another offer starts over. */
export function addDrafted(
  drafted: DraftedLines | null,
  event: { offer_id: string; lines: DraftedLines["lines"] },
): DraftedLines {
  const before = drafted?.offerId === event.offer_id ? drafted.lines : [];
  return { offerId: event.offer_id, lines: [...before, ...event.lines] };
}

/**
 * What streamed of an offer, as a drafting offer for its Turn: shown while the
 * reply runs, and after it ends until the conversation is read again.
 */
export function draftingOffer(drafted: DraftedLines, turnId: string, agentId: string): Offer {
  return {
    id: drafted.offerId,
    turn_id: turnId,
    agent_id: agentId,
    agent_name: AGENT_NAME,
    title: null,
    status: "drafting",
    lines: drafted.lines.map((l) => ({ ...l, noun: "", tool: "" })),
    counts: [],
    refused_position: null,
    refused_code: null,
    refused_line: null,
    disconnected: false,
    decided_at: null,
    created_at: new Date().toISOString(),
  };
}

/** How many of a summary card's lines show before "Show all". */
export const LINES_SHOWN = 8;

/** The Markdown an Instructions or skill write would save, and a skill's name (6.6). */
export type Drafted = NonNullable<Offer["lines"][number]["drafted"]>;

/** Drafted Markdown as the card shows it: its first 8 lines until "Show all". */
export function draftedPreview(
  markdown: string,
  expanded: boolean,
): { text: string; total: number } {
  const lines = markdown.replace(/\s+$/, "").split("\n");
  const total = markdown.trim() ? lines.length : 0;
  const shown = expanded ? lines : lines.slice(0, LINES_SHOWN);
  return { text: shown.join("\n"), total };
}

/** A noun counted: "1 workout", "6 workouts", "2 entries", "5 rest days", "2 training maxes". */
export function counted(count: number, noun: string): string {
  if (count === 1) return `1 ${noun}`;
  const plural = /[^aeiou]y$/.test(noun)
    ? `${noun.slice(0, -1)}ies`
    : /(s|x|z|ch|sh)$/.test(noun)
      ? `${noun}es`
      : `${noun}s`;
  return `${count} ${plural}`;
}

/** What a summary touches, in the order first drafted: "6 workouts · 1 habit target". */
export function countLine(counts: Offer["counts"]): string {
  return counts.map((c) => counted(c.count, c.noun)).join(" · ");
}

/**
 * The lines a card lists: an open summary shows up to 8 until "Show all"; a
 * settled one keeps them all behind it. `more` is whether "Show all" is offered.
 */
export function shownLines(
  offer: Pick<Offer, "lines" | "status">,
  expanded: boolean,
): { lines: Offer["lines"]; more: boolean } {
  const open = offer.status === "open";
  if (expanded) return { lines: offer.lines, more: !open || offer.lines.length > LINES_SHOWN };
  if (!open) return { lines: [], more: true };
  return { lines: offer.lines.slice(0, LINES_SHOWN), more: offer.lines.length > LINES_SHOWN };
}

// The verb a write tool's name starts with, as the button says it (mock 6).
const verbs: Record<string, string> = {
  record: "Record",
  add: "Add",
  create: "Create",
  plan: "Add",
  save: "Save",
  edit: "Change",
  revise: "Change",
  set: "Set",
  remove: "Remove",
  delete: "Delete",
  clear: "Clear",
  start: "Start",
  finish: "Finish",
  adopt: "Adopt",
};

// Tools whose noun reads badly after the verb, or whose verb misdescribes the write.
const labels: Record<string, string> = {
  delete_entry: "Delete entry",
  start_program: "Start program",
  remove_goal: "End goal",
  remove_system: "End system",
  remove_habit: "End habit",
  adopt_calorie_target: "Adopt calorie target",
  edit_later_weeks: "Change later weeks",
  edit_instructions: "Save Instructions",
};

/**
 * A one-change offer's button names the change: "Add rest day", "Change
 * habit target". A tool with no plain verb, or a summary, reads "Apply".
 */
export function applyLabel(offer: Pick<Offer, "lines">): string {
  const [only, ...rest] = offer.lines;
  if (!only || rest.length > 0) return "Apply";
  if (only.tool === "edit_instructions" && only.line.startsWith("Clear")) {
    return "Clear Instructions";
  }
  if (labels[only.tool]) return labels[only.tool];
  const verb = verbs[only.tool.split("_")[0]];
  return verb && only.noun ? `${verb} ${only.noun}` : "Apply";
}

/** A summary card without a title from the agent reads "Changes from <agent>". */
export function offerTitle(offer: Pick<Offer, "title">, agentName: string): string {
  return offer.title ?? `Changes from ${agentName}`;
}

/** Why a line was refused when applied, in one sentence, from its error code. */
export function refusedWhy(code: string | null): string {
  switch (code) {
    case "offer_touches_recorded_outcome":
    case "plan_item_recorded":
      return "It has an outcome now, and recorded plans are never changed.";
    case "stale_revision":
      return "Your Instructions changed after this was offered.";
    case "skill_exists":
      return "A skill with that name exists now.";
    case "not_found":
      return "What it changes is no longer there.";
    case "ended":
      return "That has ended.";
    default:
      return "Koach couldn't make that change now.";
  }
}

/** The day an offer was applied, as the inset reads it: "Nov 28". */
export function appliedOn(decidedAt: string, timeZone: string): string {
  return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone }).format(
    new Date(decidedAt),
  );
}
