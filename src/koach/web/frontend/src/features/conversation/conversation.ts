// What the conversation shows, kept free of React so it is tested on its own.
import { plainText } from "@/components/markdownBlocks";
import type { ApiResult } from "@/lib/api";

/**
 * The built-in agent's name in conversation. Settings call it "the agent";
 * this is the one place the name it goes by is written, so changing it is one line.
 */
export const AGENT_NAME = "Koach";
/** The built-in agent's ID on its Turns; any other agent ID is an external agent's API key. */
export const AGENT_ID = "koach";

/**
 * The words that start the interview and skill drafting, and what the sheet
 * calls each while it runs (TDD R2 6.6, Q12 default).
 */
export const STARTS = {
  interview_instructions: {
    text: "Interview me about how you should work with me.",
    running: "Instructions interview",
  },
  draft_skill: { text: "Help me draft a new skill.", running: "Drafting a skill" },
} as const;

/** The first words when drafting starts from an existing skill's edit form. */
export const improveSkill = (name: string) => `Help me improve my skill “${name}”.`;

export type Conversation = ApiResult<"/api/conversations/{conversation_id}">;
export type Turn = Conversation["turns"][number];
export type Conversations = ApiResult<"/api/conversations">;
export type Summary = Conversations["conversations"][number];

/** One conversation's Turns, cached by its ID. */
export const conversationKey = (id: string) => ["conversation", id] as const;
/** The list, the 2-hour rule's answer and the open offers count. */
export const conversationsKey = ["conversations"] as const;
/** At most this many photos go with one message (T81). */
/** Conversations the list reads at a time: the server's default page. */
export const LIST_PAGE = 30;

export const MAX_PHOTOS = 4;
export type ToolCall = Turn["tool_calls"][number];
export type AgentMode = Conversation["agent_mode"];

export const agentModeLabels: Record<AgentMode, string> = {
  apply_directly: "Apply directly",
  ask_first: "Ask first",
  read_only: "Read only",
};

/** What a read tool looked at, for the quiet "Looked at …" line (AGT-2). */
const READS: Record<string, string> = {
  read_profile: "your profile",
  list_entries: "your log",
  read_entry: "an entry",
  read_usual_meals: "your usual meals",
  read_current_season: "the current season",
  read_season: "a season",
  list_seasons: "your seasons",
  read_instructions: "your instructions",
  list_skills: "your skills",
};

/** What a write that is not an entry changed, as a row's sentence. */
const CHANGES: Record<string, string> = {
  create_season: "Started a season",
  edit_season: "Changed a season",
  make_season_current: "Made a season current",
  add_goal: "Added a goal",
  edit_goal: "Changed a goal",
  remove_goal: "Removed a goal",
  add_system: "Added a system",
  edit_system: "Changed a system",
  remove_system: "Removed a system",
  add_habit: "Added a habit",
  edit_habit: "Changed a habit",
  remove_habit: "Removed a habit",
  set_habit_target: "Changed a habit target",
  answer_check_in: "Answered a check-in",
  clear_check_in: "Cleared a check-in",
  edit_profile: "Changed your profile",
  save_usual_meal: "Saved a usual meal",
  edit_usual_meal: "Changed a usual meal",
  delete_usual_meal: "Removed a usual meal",
  delete_entry: "Deleted an entry",
  // T13's tool, before delete_entry replaced it: its saved calls still show.
  delete_training_session: "Deleted a training session",
};

/** How an entry row begins: an agent's edit changed an entry it may not have recorded. */
export type EntryVerb = "Recorded" | "Changed";

export function entryVerb(tool: string): EntryVerb {
  return tool.startsWith("edit_") ? "Changed" : "Recorded";
}

/** Where to see what a change touched. */
export function changePlace(tool: string): "/season" | "/you" | "/you/usual-meals" | null {
  if (/season|goal|system|habit|check_in/.test(tool)) return "/season";
  if (/usual_meal/.test(tool)) return "/you/usual-meals";
  if (/profile/.test(tool)) return "/you";
  return null;
}

/** The screen's name, for "See it in …". */
export const placeName = { "/season": "Season", "/you": "You", "/you/usual-meals": "Usual meals" };

/** "set_habit_target" reads "Set habit target" when no sentence is written for it. */
function humanize(tool: string): string {
  const words = tool.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function isExternal(turn: Turn): boolean {
  return turn.agent_id !== null && turn.agent_id !== AGENT_ID;
}

/** The tool whose reply is a chart card under the agent's words (T86). */
export const SHOW_CHART = "show_chart";

export type ShownChart = NonNullable<ToolCall["chart"]>;

/** The charts a Turn showed, in the order it showed them; a failed one draws nothing. */
export function chartsOf(calls: { position: number; tool: string; chart?: ShownChart | null }[]): {
  position: number;
  chart: ShownChart;
}[] {
  return [...calls]
    .sort((a, b) => a.position - b.position)
    .flatMap((c) =>
      c.tool === SHOW_CHART && c.chart ? [{ position: c.position, chart: c.chart }] : [],
    );
}

/** The built-in agent's question, answered by a tap; it ends the reply (AGT-10). */
export const CLARIFY = "ask_clarifying_question";

/** Whether a reply ended by asking, so its answer goes with the same photo. */
export function asksQuestion(calls: { tool: string; status: string }[]): boolean {
  const last = calls[calls.length - 1];
  return last?.tool === CLARIFY && last.status === "done";
}

export type CallView =
  | { kind: "entry"; call: ToolCall & { entry_id: string }; verb: EntryVerb }
  | { kind: "question"; call: ToolCall; question: string; options: string[] }
  | { kind: "change"; call: ToolCall; sentence: string }
  | { kind: "refused"; call: ToolCall; sentence: string };

const READ_PREFIX = /^(read|list|load)_/;

/**
 * How each tool call of a Turn reads: all its reads as one line, then each
 * recorded entry and each other change as a row, in the order they were made.
 * A failed write is a quiet refusal; a failed read is left out, as nothing was seen.
 * Writes drafted into an offer have no row: the Turn's offer card shows them,
 * and nothing changed yet (constitution 2.1).
 */
export function viewCalls(calls: ToolCall[]): {
  reads: string[];
  skills: string[];
  rows: CallView[];
} {
  const reads: string[] = [];
  // Loaded skills each get their own line, named by re-reading the skill (TDD 8b).
  const skills: string[] = [];
  const rows: CallView[] = [];
  // A shown chart is a card under the reply's words (chartsOf), not a row.
  const listed = calls.filter((c) => c.tool !== SHOW_CHART);
  for (const call of listed.sort((a, b) => a.position - b.position)) {
    if (call.tool === CLARIFY) {
      if (call.question && call.options?.length)
        rows.push({ kind: "question", call, question: call.question, options: call.options });
    } else if (call.tool === "load_skill") {
      const id = call.skill_id;
      if (call.status === "done" && id && !skills.includes(id)) skills.push(id);
    } else if (READ_PREFIX.test(call.tool)) {
      const what = READS[call.tool] ?? call.tool.replace(READ_PREFIX, "").replace(/_/g, " ");
      if (call.status === "done" && !reads.includes(what)) reads.push(what);
    } else if (call.offer_id) {
      // Shown on the offer card, never as done.
    } else if (call.status === "failed") {
      const sentence = CHANGES[call.tool] ?? humanize(call.tool);
      rows.push({ kind: "refused", call, sentence });
    } else if (call.entry_id) {
      rows.push({
        kind: "entry",
        call: { ...call, entry_id: call.entry_id },
        verb: entryVerb(call.tool),
      });
    } else {
      rows.push({ kind: "change", call, sentence: CHANGES[call.tool] ?? humanize(call.tool) });
    }
  }
  return { reads, skills, rows };
}

/** "your log and the current season", "a, b and c". */
export function joinWords(words: string[]): string {
  if (words.length <= 1) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

/** A Turn's local date and time in the profile's time zone. */
export function localParts(iso: string, timeZone: string): { date: string; time: string } {
  const at = new Date(iso);
  const date = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(at);
  // One clock everywhere: "7:03 am", as Today's log reads (audit 12).
  const time = new Intl.DateTimeFormat("en-US", { timeZone, hour: "numeric", minute: "2-digit" })
    .format(at)
    .replace(/\s?([AP])M$/, (_, p: string) => ` ${p.toLowerCase()}m`);
  return { date, time };
}

/** "Today", "Yesterday", or "Mon, Nov 23". */
export function dayLabel(date: string, today: string): string {
  if (date === today) return "Today";
  const day = new Date(`${date}T12:00:00Z`);
  const yesterday = new Date(`${today}T12:00:00Z`);
  yesterday.setUTCDate(yesterday.getUTCDate() - 1);
  if (day.getTime() === yesterday.getTime()) return "Yesterday";
  return day.toLocaleDateString("en-US", {
    timeZone: "UTC",
    weekday: "short",
    month: "short",
    day: "numeric",
  });
}

/**
 * The answer each question was given: the text of the person's next Turn, or
 * that a photo came with it. A question with no Turn after it is still open.
 */
export function answers(turns: Turn[]): Map<string, string> {
  const answered = new Map<string, string>();
  turns.forEach((turn, i) => {
    if (turn.author !== "agent" || !asksQuestion(turn.tool_calls)) return;
    const next = turns.slice(i + 1).find((t) => t.author === "person");
    if (next) answered.set(turn.id, next.text ?? "a photo");
  });
  return answered;
}

/** The reply to the person's Turn `id` that decides its outcome: the newest one. */
export function replyTo(turns: Turn[], id: string): Turn | undefined {
  const replies = turns.filter((t) => t.reply_to === id);
  return replies[replies.length - 1];
}

/** A tool step while it runs, as a plain line: "Checking your plan…" (T81). */
export function toolStep(tool: string): string {
  if (tool === CLARIFY) return "Asking…";
  if (tool === "load_skill") return "Reading a skill…";
  if (tool === SHOW_CHART) return "Drawing a chart…";
  if (READ_PREFIX.test(tool)) {
    const what = READS[tool] ?? tool.replace(READ_PREFIX, "").replace(/_/g, " ");
    return `Checking ${what}…`;
  }
  if (/plan|workout|session/.test(tool)) return "Working on your plan…";
  if (/offer/.test(tool)) return "Drafting an offer…";
  return `${CHANGES[tool] ?? humanize(tool)}…`;
}

/**
 * No mic on iPhone or iPad: the keyboard's own dictation key is the voice
 * there, as in Accanto, where WebKit's recognizer hears only silence after its
 * first session. Elsewhere the mic shows only where the browser can dictate.
 */
export function showsMic(userAgent: string, touchPoints: number, canDictate: boolean): boolean {
  const ios =
    /iPhone|iPad|iPod/.test(userAgent) || (/Macintosh/.test(userAgent) && touchPoints > 1);
  return canDictate && !ios;
}

/** "40 min ago", "5 h ago", "yesterday" or "3 days ago": a last message's age. */
export function ago(iso: string, now: Date): string {
  const minutes = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 60_000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

/** What a row's preview says: who spoke, then the words, or the photos. */
export function previewLine(preview: Summary["preview"]): string {
  if (!preview) return "";
  const who = preview.author === "person" ? "You" : (preview.agent_name ?? AGENT_NAME);
  const photos =
    preview.photo_count > 0
      ? `${preview.photo_count} photo${preview.photo_count > 1 ? "s" : ""}`
      : "";
  // Koach's own reply is Markdown (T86): its preview is the words alone.
  const text =
    preview.agent_id === AGENT_ID && preview.text ? plainText(preview.text) : preview.text;
  const words = text?.replace(/\s+/g, " ").trim() ?? "";
  return `${who}: ${[photos, words].filter(Boolean).join(" · ")}`;
}
