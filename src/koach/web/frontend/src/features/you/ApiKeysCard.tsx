import { type FormEvent, useState } from "react";
import { setupLine, useCreateApiKey } from "./apiKeys";
import { failureMessage } from "./modelKey";

const card = "space-y-3 rounded-3xl bg-card p-4 shadow-soft";
const primary =
  "inline-flex min-h-11 items-center justify-center rounded-2xl bg-pine px-4 text-sm font-semibold text-card transition-[background-color,transform] hover:bg-pine-strong active:scale-[0.98] disabled:opacity-60";
const secondary =
  "inline-flex min-h-11 items-center justify-center rounded-2xl border border-line-strong bg-card px-4 text-sm font-semibold text-ink transition-[background-color,transform] hover:bg-cream active:scale-[0.98]";

function Failure({ children }: { children: string }) {
  return (
    <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
      {children}
    </p>
  );
}

/** Creating a key, below the list of connections and keys (R1, R3 TDD 9). */
export function ApiKeysCard() {
  const [shown, setShown] = useState<{ name: string; key: string } | null>(null);
  return (
    <>
      {shown ? (
        <ShownOnce name={shown.name} apiKey={shown.key} onDone={() => setShown(null)} />
      ) : (
        <CreateKey onCreated={setShown} />
      )}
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
    <form aria-labelledby="create-key-title" onSubmit={submit} className={card}>
      <div className="space-y-1">
        <h2 id="create-key-title" className="font-display text-lg font-semibold">
          Create a key
        </h2>
        <p className="text-sm text-muted">
          For an agent that takes a key instead, such as Codex. It can do what you can in Koach,
          with the same tools and rules as Koach's own agent, as your agent mode allows. Only you
          change your agent mode, API keys, model key, Instructions and skills, or delete your data.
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
          {unseen}'s key was already created, so Koach can't show it again. Revoke it above and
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
