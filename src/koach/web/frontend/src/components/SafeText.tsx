import type { ReactNode } from "react";

// The one component that renders model output and free text (constitution 4.3).
// Everything is a React text node, so HTML in the input stays literal text. The
// only markup recognised is a link, `[label](https://…)` or a bare https URL, and
// only https links become anchors: any other scheme, such as javascript:, is shown
// as the text it was written as.
const LINK = /\[([^\]\n]+)\]\(([^)\s]+)\)|https:\/\/[^\s<>()[\]]+/g;
const TRAILING_PUNCTUATION = /[.,;:!?'"]+$/;

function httpsUrl(raw: string): string | null {
  try {
    const url = new URL(raw);
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

function anchor(href: string, label: string, key: number) {
  return (
    <a
      key={key}
      href={href}
      target="_blank"
      rel="noopener noreferrer nofollow"
      className="font-semibold text-pine-strong underline underline-offset-2"
    >
      {label}
    </a>
  );
}

function parts(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(LINK)) {
    const [whole, label, target] = match;
    const start = match.index;
    let end = start + whole.length;
    let node: ReactNode = null;
    if (label !== undefined) {
      const href = httpsUrl(target);
      if (href) node = anchor(href, label, start);
    } else {
      const bare = whole.replace(TRAILING_PUNCTUATION, "");
      end = start + bare.length;
      const href = httpsUrl(bare);
      if (href) node = anchor(href, bare, start);
    }
    if (node === null) continue;
    if (start > last) out.push(text.slice(last, start));
    out.push(node);
    last = end;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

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
    <p className={`whitespace-pre-line break-words ${className}`}>{plain ? text : parts(text)}</p>
  );
}
