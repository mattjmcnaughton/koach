import { Markdown } from "@/components/Markdown";
import { SafeText } from "@/components/SafeText";
import type { Units } from "@/features/log/measurements";
import type { ToolCallEvent } from "@/lib/agentStream";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChartCard } from "./ChartCard";
import { EntryRow } from "./EntryRow";
import {
  AGENT_NAME,
  type ToolCall,
  type Turn,
  asksQuestion,
  changePlace,
  chartsOf,
  joinWords,
  toolStep,
  viewCalls,
} from "./conversation";
import { DraftingCard, OfferCard } from "./offers/OfferCard";
import type { Offer } from "./offers/offers";

/** Everything a Turn read, as one quiet line (AGT-2). */
function LookedAt({ reads }: { reads: string[] }) {
  if (reads.length === 0) return null;
  return <p className="text-xs text-faint">Looked at {joinWords(reads)}</p>;
}

/** A skill the Turn loaded, by its current name; a deleted one reads "a skill". */
function LookedAtSkill({ skillId }: { skillId: string }) {
  const skill = useQuery({
    queryKey: ["skills", skillId],
    queryFn: () => apiFetch("/api/agent/skills/{skill_id}", { params: { skill_id: skillId } }),
    retry: false,
  });
  const name = skill.data?.name;
  return (
    <p className="text-xs text-faint">
      Looked at skill {name ? <span className="font-semibold text-muted">{name}</span> : "a skill"}
    </p>
  );
}

/**
 * The agent's clarifying question (AGT-10): two to four answers to tap, or a
 * typed answer in the composer. Answered, it reads back what was said.
 */
export function ClarifyingQuestion({
  question,
  options,
  answer,
  onAnswer,
}: {
  question: string;
  options: string[];
  answer?: string;
  /** Absent when the question can no longer be answered here. */
  onAnswer?: (option: string) => void;
}) {
  return (
    <fieldset className="rounded-2xl border border-plum/25 bg-card p-3">
      <legend className="sr-only">Question from {AGENT_NAME}</legend>
      <p className="text-sm font-semibold text-plum">{question}</p>
      {answer !== undefined ? (
        <p className="mt-1 text-xs text-muted">You answered: {answer}</p>
      ) : (
        <div className="mt-2 flex flex-wrap gap-2">
          {options.map((option) => (
            <button
              key={option}
              type="button"
              disabled={!onAnswer}
              onClick={() => onAnswer?.(option)}
              className="inline-flex min-h-11 items-center rounded-2xl border border-plum/30 bg-plum-soft px-3.5 text-sm font-semibold text-plum disabled:opacity-50 [@media(hover:hover)]:enabled:hover:border-plum"
            >
              {option}
            </button>
          ))}
        </div>
      )}
      {answer === undefined && onAnswer && (
        <p className="mt-2 text-xs text-faint">Or type your answer below.</p>
      )}
    </fieldset>
  );
}

/** A Turn's tool calls: the reads line, then a row for each write, in order. */
export function ToolCalls({
  calls,
  units,
  answer,
  onAnswer,
}: {
  calls: (ToolCall | ToolCallEvent)[];
  units: Units;
  answer?: string;
  onAnswer?: (option: string) => void;
}) {
  const { reads, skills, rows } = viewCalls(calls);
  return (
    <>
      <LookedAt reads={reads} />
      {skills.map((id) => (
        <LookedAtSkill key={id} skillId={id} />
      ))}
      {rows.map((row) => {
        if (row.kind === "question")
          return (
            <ClarifyingQuestion
              key={row.call.position}
              question={row.question}
              options={row.options}
              answer={answer}
              onAnswer={onAnswer}
            />
          );
        if (row.kind === "entry")
          return (
            <EntryRow
              key={row.call.position}
              entryId={row.call.entry_id}
              verb={row.verb}
              units={units}
            />
          );
        if (row.kind === "refused")
          return (
            <p key={row.call.position} className="text-xs text-muted">
              <span className="line-through">{row.sentence}</span> · Not done
            </p>
          );
        if (row.kind === "change") {
          const place = changePlace(row.call.tool);
          return (
            <div
              key={row.call.position}
              className="flex items-center gap-2.5 rounded-2xl bg-cream/70 px-3 py-2 text-sm"
            >
              <span className="size-2 shrink-0 rounded-full bg-pine" aria-hidden="true" />
              <span className="min-w-0 flex-1 font-semibold">{row.sentence}</span>
              {place && (
                <Link
                  to={place}
                  className="tap-44 text-xs font-semibold text-pine-strong [@media(hover:hover)]:hover:underline"
                >
                  See it
                  <span className="sr-only"> in {place === "/season" ? "Season" : "You"}</span>
                </Link>
              )}
            </div>
          );
        }
        return null;
      })}
    </>
  );
}

/** The agent's mark: plum for Koach, ink with an initial for an external agent. */
function Mark({ name, external }: { name: string; external: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={`mt-0.5 grid size-7 shrink-0 place-items-center rounded-full text-xs font-semibold ${
        external ? "bg-ink text-cream" : "bg-plum text-card"
      }`}
    >
      {name.charAt(0).toUpperCase()}
    </span>
  );
}

export function PersonBubble({ text, photos = 0 }: { text: string | null; photos?: number }) {
  return (
    <div className="flex flex-col items-end gap-1">
      {photos > 0 && (
        <span className="rounded-2xl rounded-br-md bg-pine-soft px-3 py-2 text-sm font-semibold text-pine-strong">
          {photos === 1 ? "Photo" : `${photos} photos`}
        </span>
      )}
      {text && (
        <p className="max-w-[85%] whitespace-pre-line break-words rounded-2xl rounded-br-md bg-pine px-3.5 py-2 text-sm text-on-pine">
          {text}
        </p>
      )}
    </div>
  );
}

/**
 * An agent's Turn: its name and time, what it read and changed, then its words,
 * then its offer, which the words explain (design.md Offers).
 */
export function AgentTurn({
  name,
  external,
  time,
  calls,
  text,
  status,
  units,
  timeZone,
  offer,
  answer,
  onAnswer,
  kind,
  step = null,
}: {
  name: string;
  external: boolean;
  time: string;
  calls: (ToolCall | ToolCallEvent)[];
  text: string | null;
  status: Turn["status"] | "streaming";
  units: Units;
  timeZone: string;
  /** The Turn's offer: drafting, then a card to apply; a dropped one never shows. */
  offer?: Offer | null;
  answer?: string;
  onAnswer?: (option: string) => void;
  /** A suggestion is a Turn Koach started on its own, after a session (TDD R2 7). */
  kind: Turn["kind"];
  /** The tool step running now, shown live while the reply streams (T81). */
  step?: string | null;
}) {
  const live = status === "streaming" || status === "running";
  return (
    <div className="flex gap-2">
      <Mark name={name} external={external} />
      <div className="min-w-0 flex-1 space-y-2">
        <p className="text-xs text-faint">
          {name}
          {external && " · external agent"} · {time}
        </p>
        <ToolCalls calls={calls} units={units} answer={answer} onAnswer={onAnswer} />
        {step && (
          <p className="flex items-center gap-1.5 text-xs text-muted" aria-live="polite">
            <span
              className="size-2.5 animate-spin rounded-full border-2 border-line-strong border-t-plum"
              aria-hidden="true"
            />
            {toolStep(step)}
          </p>
        )}
        {text ? (
          external ? (
            // An external agent's words are plain text: it is not the person's Koach (Q3).
            <SafeText text={text} plain className="text-sm leading-relaxed" />
          ) : (
            <Markdown text={text} streaming={live} className="text-sm leading-relaxed" />
          )
        ) : live && !step && !asksQuestion(calls) ? (
          <p className="text-sm text-faint" aria-live="polite">
            {AGENT_NAME} is answering…
          </p>
        ) : null}
        {chartsOf(calls).map(({ position, chart }) => (
          <ChartCard key={position} series={chart} units={units} />
        ))}
        {status === "failed" &&
          (kind === "suggestion" ? (
            // Quiet: nobody asked for it, and nothing retries it (constitution 1.9).
            <p className="text-xs text-muted">
              {name}'s suggestion after your session didn't finish. Nothing was changed.
            </p>
          ) : (
            <p className="text-xs text-danger">This reply didn't finish. Nothing else was saved.</p>
          ))}
        {offer?.status === "drafting" ? (
          <DraftingCard offer={offer} />
        ) : offer && offer.status !== "dropped" ? (
          <OfferCard offer={offer} agentName={name} timeZone={timeZone} />
        ) : null}
      </div>
    </div>
  );
}
