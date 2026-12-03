import { SafeText } from "@/components/SafeText";
import { useConversationOpener } from "@/components/TellKoach";
import { STARTS } from "@/features/conversation/conversation";
import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  INSTRUCTIONS_MAX,
  type Instructions,
  instructionsKey,
  lengthNote,
  tooLong,
  useInstructions,
} from "./instructions";

const primary =
  "inline-flex min-h-11 items-center justify-center rounded-2xl bg-pine px-5 text-sm font-semibold text-on-pine transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50 [@media(hover:hover)]:hover:brightness-110";

/** The Instructions screen: write them, see them as the agent's text renders, save. */
export function InstructionsEditor() {
  const saved = useInstructions();
  if (saved.data) return <Editor saved={saved.data} />;
  if (saved.isError) {
    return (
      <div
        role="alert"
        className="space-y-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger"
      >
        <p>Koach couldn't load your instructions.</p>
        <button
          type="button"
          onClick={() => saved.refetch()}
          className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
        >
          Load again
        </button>
      </div>
    );
  }
  return <p className="text-sm text-muted">Loading your instructions…</p>;
}

// The draft is the person's from the first keystroke: a newer revision from the
// server, such as a save in another tab, never replaces it. Saving names the
// revision it was edited from, so that other save is not silently overwritten.
function Editor({ saved }: { saved: Instructions }) {
  const client = useQueryClient();
  const [text, setText] = useState(saved.text);
  const [base, setBase] = useState(saved.revision);
  const [stored, setStored] = useState(saved.text);
  const [conflict, setConflict] = useState(false);
  // The newer version couldn't be read after a conflict, so nothing is known yet.
  const [unread, setUnread] = useState(false);
  const save = useMutation({
    mutationFn: () =>
      apiFetch("/api/agent/instructions", {
        method: "put",
        body: { text, expected_revision: base },
      }),
    onMutate: () => setUnread(false),
    onSuccess: (result) => {
      client.setQueryData(instructionsKey, result);
      setBase(result.revision);
      setStored(result.text);
      setConflict(false);
    },
    onError: async (error) => {
      if (!(error instanceof ApiError && error.code === "stale_revision")) return;
      // Another tab or device saved first. Keep this text and edit from theirs,
      // so Save again replaces it knowingly.
      let latest: Instructions;
      try {
        latest = await client.fetchQuery({
          queryKey: instructionsKey,
          queryFn: () => apiFetch("/api/agent/instructions"),
          staleTime: 0,
        });
      } catch {
        setUnread(true);
        return;
      }
      setBase(latest.revision);
      setStored(latest.text);
      setConflict(true);
    },
  });
  const changed = text !== stored;
  const long = tooLong(text, INSTRUCTIONS_MAX);
  const note = lengthNote(text, INSTRUCTIONS_MAX);
  const failed = save.isError && !save.isPending;

  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      <InterviewMe />
      <section className="space-y-3 rounded-3xl bg-card p-4 shadow-soft">
        <div className="md:grid md:grid-cols-2 md:gap-4">
          <div className="space-y-1.5">
            <label htmlFor="instructions-text" className="block text-sm font-semibold">
              Your instructions
            </label>
            <textarea
              id="instructions-text"
              aria-describedby="instructions-help"
              rows={12}
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder={
                "Such as:\nI train early, so a workout before 7 am counts for that day.\nCall my Saturday long ride “the long one”."
              }
              className="block w-full resize-y rounded-xl border border-edge bg-card px-3 py-2 text-base text-ink md:min-h-80"
            />
            <p id="instructions-help" className="text-xs text-muted">
              Markdown. The agent follows these every time you talk to it, below its own rules. They
              never widen what it may do.
            </p>
            {note && (
              <p className={`text-xs tabular-nums ${long ? "text-danger" : "text-muted"}`}>
                {note}
              </p>
            )}
          </div>
          <div className="mt-4 space-y-1.5 md:mt-0">
            <h2 id="preview-title" className="text-sm font-semibold">
              Preview
            </h2>
            {text.trim() ? (
              <section
                aria-labelledby="preview-title"
                className="max-h-80 overflow-y-auto rounded-2xl bg-cream p-3 text-sm md:max-h-none md:min-h-80"
              >
                <SafeText text={text} />
              </section>
            ) : (
              <p className="rounded-2xl bg-cream p-3 text-sm text-muted md:min-h-80">
                Nothing yet. What you write shows here as the agent reads it.
              </p>
            )}
          </div>
        </div>

        {failed && (
          <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
            {save.error instanceof ApiError && save.error.code === "stale_revision" && !unread
              ? "These were changed in another tab or on another device since you opened them. What you typed is still here; Save again replaces that version."
              : save.error instanceof ApiError && save.error.status === 422
                ? `Keep your instructions to ${INSTRUCTIONS_MAX.toLocaleString("en-US")} characters.`
                : "That didn't reach Koach. What you typed is still here."}
          </p>
        )}
        {save.isSuccess && !changed && (
          <output className="block text-sm text-pine-strong">Saved.</output>
        )}
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={(!changed && !conflict) || long || save.isPending}
            className={primary}
          >
            {save.isPending ? "Saving…" : failed ? "Save again" : "Save"}
          </button>
        </div>
      </section>
      <p className="px-1 text-xs text-muted">
        External agents can read them too, and can only offer changes: nothing changes until you
        apply one.
      </p>
    </form>
  );
}

/** Q12 default: the Instructions interview starts here, and ends in an offer. */
function InterviewMe() {
  const { start } = useConversationOpener();
  return (
    <section className="flex items-center gap-3 rounded-3xl bg-plum-soft/60 p-4">
      <p className="min-w-0 flex-1 text-sm text-muted">
        Not sure what to write? Koach asks one question at a time, then offers the whole draft.
        Nothing is saved until you apply it.
      </p>
      <button
        type="button"
        onClick={() =>
          start({ starter: "interview_instructions", text: STARTS.interview_instructions.text })
        }
        className="inline-flex min-h-11 shrink-0 items-center rounded-2xl border border-plum/30 bg-card px-4 text-sm font-semibold text-plum [@media(hover:hover)]:hover:border-plum"
      >
        Interview me
      </button>
    </section>
  );
}
