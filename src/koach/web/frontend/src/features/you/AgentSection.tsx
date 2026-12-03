import { ApiError, type ApiResult, apiFetch } from "@/lib/api";
import { sectionTitle } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiKeysRow } from "./ApiKeysRow";
import { LinkRow, summaryOf } from "./LinkRow";
import { ModelKeyRow } from "./ModelKeyRow";
import { instructionsSummary, useInstructions } from "./instructions/instructions";
import { skillsSummary, useSkills } from "./skills/skills";

type AgentMode = ApiResult<"/api/agent-mode">["agent_mode"];

// Three modes (AGT-20, design.md Agent mode), narrowest first.
const modes: { value: AgentMode; label: string; line: Record<Which, string> }[] = [
  {
    value: "read_only",
    label: "Read only",
    line: {
      agent: "Koach reads and answers. It records and changes nothing.",
      external: "External agents read and answer. They record and change nothing.",
    },
  },
  {
    value: "ask_first",
    label: "Ask first",
    line: {
      agent: "Koach offers every change for you to apply.",
      external: "External agents offer every change for you to apply here.",
    },
  },
  {
    value: "apply_directly",
    label: "Apply directly",
    line: {
      agent: "Koach can do what you can, except these settings.",
      external: "External agents can do what you can, except these settings.",
    },
  },
];

/** Which mode: the built-in agent's, or external agents' over MCP (T80). */
type Which = "agent" | "external";

const field = {
  agent: { key: "agent_mode", legend: "Agent mode" },
  external: { key: "external_agent_mode", legend: "External agents' mode" },
} as const;

const note: Record<Which, string> = {
  agent:
    "Applies to Koach's own agent. External agents have their own mode, on their screen. No agent can change either, or any setting on this card.",
  external:
    "Applies to every app and key you connect. Changes to your Instructions and skills are always offered, in every mode. No agent can change this.",
};

/**
 * You's agent group (UI-8, TDD 8b): the agent mode, then the agent's Instructions,
 * skills and model key, then external agents. Settings call it "the agent".
 */
export function AgentSection() {
  return (
    <section
      aria-labelledby="agent-title"
      className="space-y-3 rounded-3xl bg-card p-4 shadow-soft"
    >
      <h2 id="agent-title" className={sectionTitle}>
        Agent
      </h2>
      <AgentModeChoice which="agent" />
      <div className="-mx-2 divide-y divide-line border-t border-line pt-1">
        <InstructionsRow />
        <SkillsRow />
        <ModelKeyRow />
        <ApiKeysRow />
      </div>
    </section>
  );
}

const modeKey = ["agent-mode"] as const;

/** One agent mode's three choices, saved as soon as one is picked. */
export function AgentModeChoice({ which }: { which: Which }) {
  const client = useQueryClient();
  const { key, legend } = field[which];
  const saved = useQuery({
    queryKey: modeKey,
    queryFn: () => apiFetch("/api/agent-mode"),
    select: (data) => data[key],
  });
  // The choice stays on screen while it saves, and after a failure (NFR-3).
  const [chosen, setChosen] = useState<AgentMode | null>(null);
  const save = useMutation({
    mutationFn: (mode: AgentMode) =>
      which === "agent"
        ? apiFetch("/api/agent-mode", { method: "put", body: { agent_mode: mode } })
        : apiFetch("/api/agent-mode/external", {
            method: "put",
            body: { external_agent_mode: mode },
          }),
    onSuccess: (result) => {
      client.setQueryData(modeKey, result);
      setChosen(null);
      // The profile and the conversation carry the modes too.
      client.invalidateQueries({ queryKey: ["profile"] });
      client.invalidateQueries({ queryKey: ["conversation"] });
    },
  });
  const shown = chosen ?? saved.data;

  return (
    <fieldset aria-describedby={`${key}-note`} className="space-y-1">
      <legend className="mb-1 text-sm font-semibold">{legend}</legend>
      {saved.isError ? (
        <div role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          <p>Koach couldn't load the {legend.toLowerCase()}.</p>
          <button
            type="button"
            onClick={() => saved.refetch()}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </div>
      ) : shown === undefined ? (
        <p className="text-sm text-muted">Loading…</p>
      ) : (
        <ul className="-mx-2">
          {modes.map((mode) => (
            <li key={mode.value}>
              {/* The radio covers its whole row, so the tap target is the row (NFR-4). */}
              <label className="relative flex min-h-11 cursor-pointer items-start gap-3 rounded-2xl p-2 transition-colors [@media(hover:hover)]:hover:bg-cream">
                <input
                  type="radio"
                  name={key}
                  value={mode.value}
                  checked={shown === mode.value}
                  disabled={save.isPending}
                  onChange={() => {
                    setChosen(mode.value);
                    save.mutate(mode.value);
                  }}
                  className="peer absolute inset-0 size-full cursor-pointer appearance-none rounded-2xl focus-visible:outline focus-visible:outline-2 focus-visible:outline-pine"
                />
                <span
                  aria-hidden="true"
                  className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border-2 border-line-strong peer-checked:border-pine peer-checked:[&>span]:block"
                >
                  <span className="hidden size-2.5 rounded-full bg-pine" />
                </span>
                <span className="min-w-0">
                  <span className="block text-sm font-semibold">{mode.label}</span>
                  <span className="block text-xs text-muted">{mode.line[which]}</span>
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
      {save.isError && chosen && (
        <div role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          <p>
            {save.error instanceof ApiError && save.error.code !== "network_error"
              ? `Koach couldn't change the ${legend.toLowerCase()}.`
              : "That didn't reach Koach."}{" "}
            The {legend.toLowerCase()} is still {modes.find((m) => m.value === saved.data)?.label}.
          </p>
          <button
            type="button"
            onClick={() => save.mutate(chosen)}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Try again
          </button>
        </div>
      )}
      <p id={`${key}-note`} className="text-xs text-muted">
        {note[which]}
      </p>
    </fieldset>
  );
}

function InstructionsRow() {
  const instructions = useInstructions();
  return (
    <LinkRow
      to="/you/instructions"
      title="Instructions"
      summary={summaryOf(instructions, () => instructionsSummary(instructions.data?.text ?? ""))}
    />
  );
}

function SkillsRow() {
  const skills = useSkills();
  return (
    <LinkRow
      to="/you/skills"
      title="Skills"
      summary={summaryOf(skills, () => skillsSummary(skills.data ?? []))}
    />
  );
}
