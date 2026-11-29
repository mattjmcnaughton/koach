import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { type Agent, agentLine, ending, useAgents, useRevokeApiKey } from "./apiKeys";
import { failureMessage } from "./modelKey";

const card = "space-y-3 rounded-3xl bg-card p-4 shadow-soft";
const secondary =
  "inline-flex min-h-11 items-center justify-center rounded-2xl border border-line-strong bg-card px-4 text-sm font-semibold text-ink transition-[background-color,transform] [@media(hover:hover)]:hover:bg-cream active:scale-[0.98] disabled:opacity-50";
const dangerButton =
  "inline-flex min-h-11 min-w-11 items-center justify-center rounded-2xl px-3 text-sm font-semibold text-danger transition-[background-color,transform] [@media(hover:hover)]:hover:bg-danger-soft active:scale-[0.98] disabled:opacity-60";

function Failure({ children }: { children: string }) {
  return (
    <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
      {children}
    </p>
  );
}

/**
 * You › External agents (T58, UI-8, PLAT-6): how to connect an app, then every
 * connection and key together, newest first, each ended only by the person
 * behind a confirmation (PERSON_ONLY, ADR 0008).
 */
export function ConnectionsCard() {
  return (
    <>
      <ConnectApp />
      <AgentList />
    </>
  );
}

function ConnectApp() {
  const url = `${window.location.origin}/mcp`;
  const [copied, setCopied] = useState<boolean | null>(null);
  const copy = () =>
    (navigator.clipboard?.writeText(url) ?? Promise.reject()).then(
      () => setCopied(true),
      () => setCopied(false),
    );
  return (
    <section aria-labelledby="connect-app-title" className={card}>
      <div className="space-y-1">
        <h2 id="connect-app-title" className="font-display text-lg font-semibold">
          Connect an app
        </h2>
        <p className="text-sm text-muted">In Claude, add a custom connector with this URL.</p>
      </div>
      {/* On a phone the URL takes its own line, so it never breaks mid-word. */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <code
          aria-label="MCP URL"
          className="min-w-0 flex-1 rounded-xl bg-cream px-3 py-2.5 font-mono text-sm text-ink [overflow-wrap:anywhere]"
        >
          {url}
        </code>
        <button type="button" onClick={copy} className={`${secondary} self-end sm:self-auto`}>
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      {copied === false && <Failure>Koach couldn't copy it. Select the URL and copy it.</Failure>}
    </section>
  );
}

function AgentList() {
  const agents = useAgents();
  const [ending, setEnding] = useState<Agent | null>(null);
  return (
    <section aria-labelledby="agents-title" className={card}>
      <h2 id="agents-title" className="font-display text-lg font-semibold">
        Connected
      </h2>
      {agents.isPending ? (
        <p className="text-sm text-muted">Loading your connections and keys…</p>
      ) : agents.isError ? (
        <>
          <Failure>Koach couldn't load your connections and keys. Nothing has changed.</Failure>
          <button type="button" onClick={() => agents.refetch()} className={secondary}>
            Load again
          </button>
        </>
      ) : agents.data.length === 0 ? (
        <p className="text-sm text-muted">No agents connected yet.</p>
      ) : (
        <ul className="divide-y divide-line">
          {agents.data.map((agent) => (
            <AgentRow key={agent.id} agent={agent} onEnd={() => setEnding(agent)} />
          ))}
        </ul>
      )}
      {ending && <ConfirmEnd agent={ending} onClose={() => setEnding(null)} />}
    </section>
  );
}

function AgentRow({ agent, onEnd }: { agent: Agent; onEnd: () => void }) {
  const ended = agent.revoked_at !== null;
  const words = ending[agent.kind];
  return (
    <li className="flex items-center justify-between gap-3 py-2 first:pt-0 last:pb-0">
      <div className="min-w-0">
        <p
          className={`truncate font-display text-base font-semibold ${ended ? "text-muted" : "text-ink"}`}
        >
          {agent.name}
        </p>
        <p className="break-words text-xs text-muted">{agentLine(agent)}</p>
      </div>
      {!ended && (
        <button
          type="button"
          onClick={onEnd}
          aria-label={words.button(agent.name)}
          className={dangerButton}
        >
          {words.verb}
        </button>
      )}
    </li>
  );
}

// A bottom sheet on a phone and a centred dialog from md up (design.md, Sheet):
// one line of what it does, the destructive action at the bottom left.
function ConfirmEnd({ agent, onClose }: { agent: Agent; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const revoke = useRevokeApiKey();
  const words = ending[agent.kind];
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  const confirm = () => revoke.mutate(agent.id, { onSuccess: onClose });
  return createPortal(
    <dialog
      ref={dialog}
      aria-labelledby="confirm-end-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!revoke.isPending) onClose();
      }}
      className="fixed inset-x-0 top-auto bottom-0 m-0 h-fit w-full max-w-none rounded-t-3xl bg-card p-0 text-ink shadow-dock backdrop:bg-ink/40 md:inset-0 md:m-auto md:max-w-md md:rounded-3xl"
    >
      <div className="space-y-4 p-5 pb-[max(var(--safe-bottom),1.25rem)] md:pb-5">
        <h2 id="confirm-end-title" className="break-words font-display text-xl font-semibold">
          {words.title(agent.name)}
        </h2>
        <p className="text-sm text-muted">{words.line(agent.name)}</p>
        {revoke.isError && <Failure>{failureMessage(revoke.error)}</Failure>}
        <div className="flex items-center justify-between gap-2">
          <button
            type="button"
            disabled={revoke.isPending}
            onClick={confirm}
            className="inline-flex min-h-11 items-center justify-center rounded-2xl bg-danger px-4 text-sm font-semibold text-white transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50"
          >
            {revoke.isPending ? words.busy : words.verb}
          </button>
          <button type="button" disabled={revoke.isPending} onClick={onClose} className={secondary}>
            Cancel
          </button>
        </div>
      </div>
    </dialog>,
    document.body,
  );
}
