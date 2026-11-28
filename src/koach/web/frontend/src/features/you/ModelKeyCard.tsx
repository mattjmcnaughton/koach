import { type FormEvent, useState } from "react";
import {
  type ModelKey,
  failureMessage,
  limitLine,
  useModelKey,
  useRemoveModelKey,
  useSaveModelKey,
} from "./modelKey";

const card = "space-y-3 rounded-3xl bg-card p-4 shadow-soft";
const primary =
  "inline-flex min-h-11 items-center justify-center rounded-2xl bg-pine px-4 text-sm font-semibold text-card transition-[background-color,transform] hover:bg-pine-strong active:scale-[0.98] disabled:opacity-60";
const dangerButton =
  "inline-flex min-h-11 items-center justify-center rounded-2xl px-4 text-sm font-semibold text-danger transition-[background-color,transform] hover:bg-danger-soft active:scale-[0.98] disabled:opacity-60";

function Failure({ children }: { children: string }) {
  return (
    <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
      {children}
    </p>
  );
}

function Hint({ hint }: { hint: string }) {
  return (
    <span className="font-semibold text-ink">
      <span aria-hidden="true">•••• </span>
      <span className="sr-only">ending in </span>
      {hint}
    </span>
  );
}

/** The key screen's content: what key the agent runs on, and changing it. */
export function ModelKeyCard() {
  const key = useModelKey();
  if (key.isPending) {
    return (
      <section className={card}>
        <p className="text-sm text-muted">Loading your key…</p>
      </section>
    );
  }
  if (key.isError) {
    return (
      <section className={card}>
        <Failure>Koach couldn't load your key. Nothing has changed.</Failure>
        <button type="button" onClick={() => key.refetch()} className={primary}>
          Load again
        </button>
      </section>
    );
  }
  return (
    <>
      <Current modelKey={key.data} />
      {key.data.source !== "provisioned" && <PasteKey replacing={key.data.source === "own"} />}
      <section className="space-y-1 px-1 text-xs text-muted">
        <p>
          Koach's agent runs on OpenRouter, and only on providers that keep nothing and train on
          nothing. Each person's agent is billed to their own key.
        </p>
      </section>
    </>
  );
}

function Current({ modelKey }: { modelKey: ModelKey }) {
  const remove = useRemoveModelKey();
  if (modelKey.source === null) {
    return (
      <section aria-labelledby="key-title" className="space-y-1 rounded-3xl bg-pine-soft/70 p-4">
        <h2 id="key-title" className="font-display text-lg font-semibold text-pine-strong">
          No key yet
        </h2>
        <p className="text-sm text-ink">
          Add an OpenRouter key so Koach's agent can record from what you tell it.
        </p>
      </section>
    );
  }
  const limit = limitLine(modelKey);
  return (
    <section aria-labelledby="key-title" className={card}>
      <div className="space-y-1">
        <h2 id="key-title" className="font-display text-lg font-semibold">
          {modelKey.source === "provisioned" ? "Koach provides your key" : "Your own key"}
        </h2>
        <p className="text-sm text-muted">
          OpenRouter key {modelKey.hint && <Hint hint={modelKey.hint} />}
        </p>
        {limit && <p className="text-sm text-muted">{limit}, then the agent pauses.</p>}
      </div>
      {modelKey.source === "provisioned" ? (
        <p className="text-xs text-muted">
          To change it or its limit, ask the person who runs Koach.
        </p>
      ) : (
        <>
          {remove.isError && <Failure>{failureMessage(remove.error)}</Failure>}
          <button
            type="button"
            onClick={() => remove.mutate()}
            disabled={remove.isPending}
            className={dangerButton}
          >
            Remove key
          </button>
        </>
      )}
    </section>
  );
}

function PasteKey({ replacing }: { replacing: boolean }) {
  const save = useSaveModelKey();
  const [value, setValue] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    // What was pasted stays in the field until the key is saved (NFR-3).
    save.mutate(value, { onSuccess: () => setValue("") });
  };
  return (
    <form aria-labelledby="paste-title" onSubmit={submit} className={card}>
      <h2 id="paste-title" className="font-display text-lg font-semibold">
        {replacing ? "Use another key" : "Paste your key"}
      </h2>
      <div className="space-y-1">
        <label htmlFor="model-key" className="block text-sm font-semibold">
          OpenRouter key
        </label>
        <input
          id="model-key"
          type="password"
          autoComplete="off"
          spellCheck={false}
          autoCapitalize="none"
          placeholder="sk-or-…"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          className="min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink placeholder:text-faint"
        />
        <p className="text-xs text-muted">
          Koach checks it with OpenRouter, stores it encrypted, and never shows it again.
        </p>
      </div>
      {save.isError && <Failure>{failureMessage(save.error)}</Failure>}
      <div className="flex justify-end">
        <button type="submit" disabled={save.isPending || !value.trim()} className={primary}>
          {save.isPending ? "Checking…" : "Save key"}
        </button>
      </div>
    </form>
  );
}
