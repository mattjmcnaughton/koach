import { nodes } from "./Markdown";
import { links } from "./markdownBlocks";

// The one component that renders free text (constitution 4.3). Everything is a
// React text node, so HTML in the input stays literal text. The only markup
// recognised is a link, `[label](https://…)` or a bare https URL, and only
// https links become anchors: any other scheme, such as javascript:, is shown
// as the text it was written as. Its grammar is the agent's Markdown links
// (./markdownBlocks), so the two can't disagree on what is a safe link.

export function SafeText({
  text,
  className = "",
  plain = false,
}: {
  text: string;
  className?: string;
  /** No links at all, such as an external agent's message (TDD R3 Q3). */
  plain?: boolean;
}) {
  return (
    <p className={`whitespace-pre-line break-words ${className}`}>
      {plain ? text : nodes(links(text))}
    </p>
  );
}
