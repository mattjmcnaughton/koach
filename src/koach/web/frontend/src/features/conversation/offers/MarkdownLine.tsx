import { SafeText } from "@/components/SafeText";
import { useState } from "react";
import { type Drafted, LINES_SHOWN, draftedPreview } from "./offers";

/**
 * The Markdown an offered Instructions or skill write would save (TDD R2 6.6),
 * under its line: a skill's name and when to use it, then the text through
 * `SafeText`, so nothing in it is markup but an https link (constitution 4.3).
 * Past 8 lines it shows the first 8 and "Show all".
 */
export function MarkdownLine({ drafted }: { drafted: Drafted }) {
  const [expanded, setExpanded] = useState(false);
  const { text, total } = draftedPreview(drafted.markdown ?? "", expanded);
  return (
    <div className="mt-1.5 space-y-1.5 rounded-xl bg-cream p-2.5" data-drafted>
      {(drafted.name !== null || drafted.when_to_use !== null) && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-0.5 text-xs">
          {drafted.name !== null && (
            <>
              <dt className="text-muted">Name</dt>
              <dd className="min-w-0 font-semibold">
                <SafeText text={drafted.name} />
              </dd>
            </>
          )}
          {drafted.when_to_use !== null && (
            <>
              <dt className="text-muted">When to use</dt>
              <dd className="min-w-0">
                <SafeText text={drafted.when_to_use} />
              </dd>
            </>
          )}
        </dl>
      )}
      {text && <SafeText text={text} className="text-xs text-ink" />}
      {total > LINES_SHOWN && (
        <button
          type="button"
          aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}
          className="tap-44 text-xs font-semibold text-pine-strong [@media(hover:hover)]:hover:underline"
        >
          {expanded ? "Show less" : `Show all ${total} lines`}
        </button>
      )}
    </div>
  );
}
