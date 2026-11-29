import { SafeText } from "@/components/SafeText";
import type { Units } from "@/features/log/measurements";
import type { ToolCallEvent } from "@/lib/agentStream";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { EntryRow } from "./EntryRow";
import {
  AGENT_NAME,
  type ToolCall,
  type Turn,
  changePlace,
  joinWords,
  viewCalls,
} from "./conversation";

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

/** A Turn's tool calls: the reads line, then a row for each write, in order. */
export function ToolCalls({ calls, units }: { calls: (ToolCall | ToolCallEvent)[]; units: Units }) {
  const { reads, skills, rows } = viewCalls(calls);
  return (
    <>
      <LookedAt reads={reads} />
      {skills.map((id) => (
        <LookedAtSkill key={id} skillId={id} />
      ))}
      {rows.map((row) => {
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
        external ? "bg-ink text-cream" : "bg-plum text-white"
      }`}
    >
      {name.charAt(0).toUpperCase()}
    </span>
  );
}

export function PersonBubble({ text, photo }: { text: string | null; photo?: boolean }) {
  return (
    <div className="flex flex-col items-end gap-1">
      {photo && (
        <span className="rounded-2xl rounded-br-md bg-pine-soft px-3 py-2 text-sm font-semibold text-pine-strong">
          Photo
        </span>
      )}
      {text && (
        <p className="max-w-[85%] whitespace-pre-line break-words rounded-2xl rounded-br-md bg-pine px-3.5 py-2 text-sm text-white">
          {text}
        </p>
      )}
    </div>
  );
}

/** An agent's Turn: its name and time, what it read and changed, then its words. */
export function AgentTurn({
  name,
  external,
  time,
  calls,
  text,
  status,
  units,
}: {
  name: string;
  external: boolean;
  time: string;
  calls: (ToolCall | ToolCallEvent)[];
  text: string | null;
  status: Turn["status"] | "streaming";
  units: Units;
}) {
  return (
    <div className="flex gap-2">
      <Mark name={name} external={external} />
      <div className="min-w-0 flex-1 space-y-2">
        <p className="text-xs text-faint">
          {name}
          {external && " · external agent"} · {time}
        </p>
        <ToolCalls calls={calls} units={units} />
        {text ? (
          <SafeText text={text} className="text-sm leading-relaxed" />
        ) : status === "streaming" || status === "running" ? (
          <p className="text-sm text-faint" aria-live="polite">
            {AGENT_NAME} is answering…
          </p>
        ) : null}
        {status === "failed" && (
          <p className="text-xs text-danger">This reply didn't finish. Nothing else was saved.</p>
        )}
      </div>
    </div>
  );
}
