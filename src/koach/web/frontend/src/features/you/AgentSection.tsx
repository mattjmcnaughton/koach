import { ApiError, type ApiResult, apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiKeysRow } from "./ApiKeysRow";
import { LinkRow, summaryOf } from "./LinkRow";
import { ModelKeyRow } from "./ModelKeyRow";
import { instructionsSummary, useInstructions } from "./instructions/instructions";
import { skillsSummary, useSkills } from "./skills/skills";

type AgentMode = ApiResult<"/api/agent-mode">["agent_mode"];

// Three modes (AGT-20, design.md Agent mode), narrowest first.
const modes: { value: AgentMode; label: string; line: string }[] = [
  {
    value: "read_only",
    label: "Read only",
    line: "Agents read and answer. They record and change nothing.",
  },
  {
    value: "ask_first",
    label: "Ask first",
    line: "Agents offer every change for you to apply, including agents you connect.",
  },
  {
    value: "apply_directly",
    label: "Apply directly",
    line: "Agents can do what you can in Koach, except these settings.",
  },
];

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
      <h2 id="agent-title" className="font-display text-lg font-semibold">
        Agent
      </h2>
      <AgentModeChoice />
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

function AgentModeChoice() {
  const client = useQueryClient();
  const saved = useQuery({
    queryKey: modeKey,
    queryFn: () => apiFetch("/api/agent-mode"),
    select: (data) => data.agent_mode,
  });
  // The choice stays on screen while it saves, and after a failure (NFR-3).
  const [chosen, setChosen] = useState<AgentMode | null>(null);
  const save = useMutation({
    mutationFn: (agent_mode: AgentMode) =>
      apiFetch("/api/agent-mode", { method: "put", body: { agent_mode } }),
    onSuccess: (result) => {
      client.setQueryData(modeKey, result);
      setChosen(null);
      // The profile and the conversation carry the mode too.
      client.invalidateQueries({ queryKey: ["profile"] });
      client.invalidateQueries({ queryKey: ["conversation"] });
    },
  });
  const shown = chosen ?? saved.data;

  return (
    <fieldset aria-describedby="agent-mode-note" className="space-y-1">
      <legend className="mb-1 text-sm font-semibold">Agent mode</legend>
      {saved.isError ? (
        <div role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          <p>Koach couldn't load the agent mode.</p>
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
                  name="agent-mode"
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
                  <span className="block text-xs text-muted">{mode.line}</span>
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
              ? "Koach couldn't change the agent mode."
              : "That didn't reach Koach."}{" "}
            The agent mode is still {modes.find((m) => m.value === saved.data)?.label}.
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
      <p id="agent-mode-note" className="text-xs text-muted">
        Applies to the agent and to external agents. No agent can change it, or any setting on this
        card.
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
