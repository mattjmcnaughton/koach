import { type FormEvent, useState } from "react";
import {
  type ApiKey,
  keyLine,
  setupLine,
  useApiKeys,
  useCreateApiKey,
  useRevokeApiKey,
} from "./apiKeys";
import { failureMessage } from "./modelKey";

const card = "space-y-3 rounded-3xl bg-card p-4 shadow-soft";
const primary =
  "inline-flex min-h-11 items-center justify-center rounded-2xl bg-pine px-4 text-sm font-semibold text-card transition-[background-color,transform] hover:bg-pine-strong active:scale-[0.98] disabled:opacity-60";
const secondary =
  "inline-flex min-h-11 items-center justify-center rounded-2xl border border-line-strong bg-card px-4 text-sm font-semibold text-ink transition-[background-color,transform] hover:bg-cream active:scale-[0.98]";
const dangerButton =
  "inline-flex min-h-11 min-w-11 items-center justify-center rounded-2xl px-3 text-sm font-semibold text-danger transition-[background-color,transform] hover:bg-danger-soft active:scale-[0.98] disabled:opacity-60";

function Failure({ children }: { children: string }) {
  return (
    <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
      {children}
    </p>
  );
}

/** The external agents screen: connect one with a key, see and revoke keys. */
export function ApiKeysCard() {
  const [shown, setShown] = useState<{ name: string; key: string } | null>(null);
  return (
    <>
      {shown ? (
        <ShownOnce name={shown.name} apiKey={shown.key} onDone={() => setShown(null)} />
      ) : (
        <CreateKey onCreated={setShown} />
      )}
      <KeyList />
    </>
  );
}

function CreateKey({ onCreated }: { onCreated: (shown: { name: string; key: string }) => void }) {
  const create = useCreateApiKey();
  const [name, setName] = useState("");
  // One ID per key being created, so a retry after a dropped reply repeats it;
  // a new name after a failure is a new key.
  const [id, setId] = useState(() => crypto.randomUUID());
  const [unseen, setUnseen] = useState<string | null>(null);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate(
      { id, name },
      {
        onSuccess: (created) => {
          setId(crypto.randomUUID());
          setName("");
          if (created.key) onCreated({ name: created.name, key: created.key });
          // A retry of a create that had already worked: its key was sent once.
          else setUnseen(created.name);
        },
      },
    );
  };
  return (
    <form aria-labelledby="connect-title" onSubmit={submit} className={card}>
      <div className="space-y-1">
        <h2 id="connect-title" className="font-display text-lg font-semibold">
          Connect an agent
        </h2>
        <p className="text-sm text-muted">
          An agent such as Claude Code or Codex can do what you can in Koach, with the same tools
          and rules as Koach's own agent, as your agent mode allows. Only you change your agent
          mode, API keys, model key, Instructions and skills, or delete your data.
        </p>
      </div>
      <div className="space-y-1">
        <label htmlFor="key-name" className="block text-sm font-semibold">
          Agent's name
        </label>
        <input
          id="key-name"
          autoComplete="off"
          maxLength={60}
          placeholder="Claude Code"
          value={name}
          onChange={(event) => {
            setName(event.target.value);
            if (create.isError) setId(crypto.randomUUID());
          }}
          className="min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink placeholder:text-faint"
        />
        <p className="text-xs text-muted">
          Everything this agent reads goes to its provider. Its name appears on what it records and
          in the history of what it changes.
        </p>
      </div>
      {create.isError && <Failure>{failureMessage(create.error)}</Failure>}
      {unseen && (
        <output className="block rounded-xl bg-cream px-3 py-2 text-sm text-ink">
          {unseen}'s key was already created, so Koach can't show it again. Revoke it below and
          create another.
        </output>
      )}
      <div className="flex justify-end">
        <button type="submit" disabled={create.isPending || !name.trim()} className={primary}>
          {create.isPending ? "Creating…" : "Create key"}
        </button>
      </div>
    </form>
  );
}

function ShownOnce({
  name,
  apiKey,
  onDone,
}: {
  name: string;
  apiKey: string;
  onDone: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const copy = () =>
    navigator.clipboard?.writeText(apiKey).then(
      () => setCopied(true),
      () => setCopied(false),
    );
  return (
    <section aria-labelledby="shown-title" className="space-y-3 rounded-3xl bg-pine-soft/70 p-4">
      <h2 id="shown-title" className="font-display text-lg font-semibold text-pine-strong">
        {name}'s key
      </h2>
      <p className="text-sm text-ink">
        Copy it now. Koach keeps only a fingerprint of it and can't show it again.
      </p>
      <code
        aria-label="API key"
        className="block break-all rounded-xl bg-card px-3 py-2 font-mono text-sm text-ink"
      >
        {apiKey}
      </code>
      <p className="text-xs text-muted">Then, for Claude Code:</p>
      <code className="block break-all rounded-xl bg-card px-3 py-2 font-mono text-xs text-ink">
        {setupLine(window.location.origin)}
      </code>
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" onClick={copy} className={secondary}>
          {copied ? "Copied" : "Copy key"}
        </button>
        <button type="button" onClick={onDone} className={primary}>
          Done
        </button>
      </div>
    </section>
  );
}

function KeyList() {
  const keys = useApiKeys();
  return (
    <section aria-labelledby="keys-title" className={card}>
      <h2 id="keys-title" className="font-display text-lg font-semibold">
        Keys
      </h2>
      {keys.isPending ? (
        <p className="text-sm text-muted">Loading your keys…</p>
      ) : keys.isError ? (
        <>
          <Failure>Koach couldn't load your keys. Nothing has changed.</Failure>
          <button type="button" onClick={() => keys.refetch()} className={secondary}>
            Load again
          </button>
        </>
      ) : keys.data.length === 0 ? (
        <p className="text-sm text-muted">No agents connected yet.</p>
      ) : (
        <ul className="divide-y divide-line">
          {keys.data.map((key) => (
            <KeyRow key={key.id} apiKey={key} />
          ))}
        </ul>
      )}
    </section>
  );
}

function KeyRow({ apiKey }: { apiKey: ApiKey }) {
  const revoke = useRevokeApiKey();
  const revoked = apiKey.revoked_at !== null;
  return (
    <li className="space-y-2 py-2 first:pt-0 last:pb-0">
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <p className={`truncate text-sm font-semibold ${revoked ? "text-muted" : "text-ink"}`}>
            {apiKey.name}
          </p>
          <p className="text-xs text-muted">{keyLine(apiKey)}</p>
        </div>
        {!revoked && (
          <button
            type="button"
            onClick={() => revoke.mutate(apiKey.id)}
            disabled={revoke.isPending}
            aria-label={`Revoke ${apiKey.name}'s key`}
            className={dangerButton}
          >
            Revoke
          </button>
        )}
      </div>
      {revoke.isError && <Failure>{failureMessage(revoke.error)}</Failure>}
    </li>
  );
}
