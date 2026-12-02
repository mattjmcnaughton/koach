// The one grammar for text from a model or the log (constitution 4.3), parsed
// without React so it is tested on its own. `links` is SafeText's: only
// https links. `blocks` and `inline` are an agent reply's safe Markdown subset
// (T86, plan 4.6): paragraphs, **bold**, *italic*, lists, tables, `code`, and
// links to https URLs or Koach screens. Everything else, raw HTML included,
// stays the text it was written as; Markdown.tsx renders only React text
// nodes and the elements these name. A heading reads as a bold line.
//
// Every pattern here runs on each streamed piece of a reply, so none may
// backtrack badly: no two adjacent quantifiers over the same characters.
import type { FileRoutesByTo } from "@/routeTree.gen";

/** The Koach screens a reply may link to: router paths, checked by the type. */
export const SCREENS = [
  "/today",
  "/week",
  "/week/review",
  "/season",
  "/you",
  "/you/agents",
  "/you/instructions",
  "/you/skills",
  "/you/model-key",
] as const satisfies readonly (keyof FileRoutesByTo)[];
export type Screen = (typeof SCREENS)[number];

export type Inline =
  | { t: "text"; v: string }
  | { t: "code"; v: string }
  | { t: "strong"; c: Inline[] }
  | { t: "em"; c: Inline[] }
  | { t: "link"; href: string; c: Inline[] }
  | { t: "screen"; to: Screen; c: Inline[] };

export type Align = "left" | "center" | "right" | null;

export type Block =
  | { kind: "paragraph"; lines: string[] }
  | { kind: "heading"; text: string }
  | { kind: "list"; ordered: boolean; start: number; items: string[] }
  | { kind: "table"; header: string[]; align: Align[]; rows: string[][] };

export function httpsUrl(raw: string): string | null {
  try {
    const url = new URL(raw);
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

// --- links ---------------------------------------------------------------------

const LINK_SOURCE = String.raw`\[(?<label>[^\]\n]+)\]\((?<target>[^)\s]+)\)|(?<bare>https:\/\/[^\s<>()[\]]+)`;
const LINK = new RegExp(LINK_SOURCE, "g");
const TRAILING_PUNCTUATION = /[.,;:!?'"]+$/;
const LOOKS_LIKE_URL = /^\s*(https?:|www\.)/i;

type Found = { node: Inline; end: number };

/**
 * A link match as a node, or null when it is no link: a target that is not an
 * https URL (or, with `screens`, a Koach screen) stays the text it was
 * written as. A label that looks like a URL shows where the link goes, so it
 * can't pose as another address.
 */
function link(
  groups: Record<string, string | undefined>,
  start: number,
  whole: string,
  label: (text: string) => Inline[],
  screens: boolean,
): Found | null {
  if (groups.bare !== undefined) {
    const bare = groups.bare.replace(TRAILING_PUNCTUATION, "");
    const href = httpsUrl(bare);
    return href
      ? { node: { t: "link", href, c: [{ t: "text", v: bare }] }, end: start + bare.length }
      : null;
  }
  const text = groups.label ?? "";
  const target = groups.target ?? "";
  const end = start + whole.length;
  const href = httpsUrl(target);
  if (href) {
    const c =
      LOOKS_LIKE_URL.test(text) && httpsUrl(text.trim()) !== href
        ? [{ t: "text" as const, v: href }]
        : label(text);
    return { node: { t: "link", href, c }, end };
  }
  const to = screens ? screen(target) : null;
  return to ? { node: { t: "screen", to, c: label(text) }, end } : null;
}

function screen(target: string): Screen | null {
  const path = target.replace(/\/+$/, "") || "/";
  return (SCREENS as readonly string[]).includes(path) ? (path as Screen) : null;
}

function scan(
  text: string,
  pattern: RegExp,
  each: (match: RegExpMatchArray) => Found | null,
): Inline[] {
  const out: Inline[] = [];
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    const start = match.index ?? 0;
    if (start < last) continue;
    const found = each(match);
    if (!found) continue;
    if (start > last) out.push({ t: "text", v: text.slice(last, start) });
    out.push(found.node);
    last = found.end;
  }
  if (last < text.length) out.push({ t: "text", v: text.slice(last) });
  return out;
}

/** Free text with only its https links as links: SafeText's grammar. */
export function links(text: string): Inline[] {
  return scan(text, LINK, (m) =>
    link(m.groups ?? {}, m.index ?? 0, m[0], (label) => [{ t: "text", v: label }], false),
  );
}

// --- inline Markdown ---------------------------------------------------------------

const INLINE = new RegExp(
  [
    String.raw`\x60(?<code>[^\x60\n]+)\x60`,
    String.raw`\*\*\*(?=\S)(?<both>[^*\n]*[^\s*])\*\*\*`,
    String.raw`\*\*(?=\S)(?<bold>[^\n]*?\S)\*\*`,
    LINK_SOURCE,
    String.raw`(?<![\w*])\*(?=[^\s*])(?<italic>(?:[^*\n]|\*\*[^*\n]+\*\*)*?[^\s*])\*(?![\w*])`,
    String.raw`(?<![\w_])_(?=[^\s_])(?<underscored>[^_\n]*?[^\s_])_(?![\w_])`,
  ].join("|"),
  "g",
);

/** Past this, a paragraph is plain text: its patterns are not worth the time. */
const MAX_INLINE = 4000;

/** A line's inline Markdown; `links` false inside a link's own label. */
export function inline(text: string, withLinks = true): Inline[] {
  if (text.length > MAX_INLINE) return [{ t: "text", v: text }];
  return scan(text, INLINE, (m) => {
    const g = m.groups ?? {};
    const start = m.index ?? 0;
    const end = start + m[0].length;
    if (g.code !== undefined) return { node: { t: "code", v: g.code }, end };
    if (g.both !== undefined)
      return { node: { t: "strong", c: [{ t: "em", c: inline(g.both, withLinks) }] }, end };
    if (g.bold !== undefined) return { node: { t: "strong", c: inline(g.bold, withLinks) }, end };
    const italic = g.italic ?? g.underscored;
    if (italic !== undefined) return { node: { t: "em", c: inline(italic, withLinks) }, end };
    return withLinks ? link(g, start, m[0], (label) => inline(label, false), true) : null;
  });
}

// --- blocks --------------------------------------------------------------------------

const ITEM = /^\s{0,6}([-*+]|\d{1,9}[.)])\s+(.*)$/;
const HEADING = /^ {0,3}#{1,6}[ \t]+(.*)$/;
const SEPARATOR_CELL = /^:?-{3,}:?$/;

/** A heading's words, without the closing #s some write after them. */
function headingText(raw: string): string {
  let end = raw.trimEnd().length;
  let hashes = end;
  while (hashes > 0 && raw[hashes - 1] === "#") hashes--;
  if (hashes < end && (hashes === 0 || /\s/.test(raw[hashes - 1]))) end = hashes;
  return raw.slice(0, end).trim();
}

/** A table row's cells: outer pipes dropped, `\|` kept as a pipe. */
function cells(line: string): string[] {
  const inner = line
    .trim()
    .replace(/^\|/, "")
    .replace(/(?<!\\)\|$/, "");
  return inner.split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
}

function isSeparator(line: string): boolean {
  return line.includes("|") && cells(line).every((c) => SEPARATOR_CELL.test(c));
}

function startsTable(lines: string[], at: number): boolean {
  const next = lines[at + 1];
  return (
    lines[at].includes("|") &&
    next !== undefined &&
    isSeparator(next) &&
    cells(lines[at]).length === cells(next).length
  );
}

function alignOf(cell: string): Align {
  const left = cell.startsWith(":");
  const right = cell.endsWith(":");
  return left && right ? "center" : right ? "right" : left ? "left" : null;
}

const blank = (line: string) => line.trim() === "";

/**
 * The reply's blocks. While it streams, a list or table still being written
 * (the last block) reads as plain lines until a line after it ends it, so
 * nothing jumps from text to a half-built table and back.
 */
export function blocks(text: string, streaming = false): Block[] {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const found: Block[] = [];
  let lastStart = 0;
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (blank(line)) {
      i++;
      continue;
    }
    const start = i;
    lastStart = start;
    const heading = HEADING.exec(line);
    const item = ITEM.exec(line);
    if (heading) {
      i++;
      found.push({ kind: "heading", text: headingText(heading[1]) });
    } else if (startsTable(lines, i)) {
      const header = cells(line);
      const align = cells(lines[i + 1]).map(alignOf);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && !blank(lines[i]) && lines[i].includes("|")) {
        const row = cells(lines[i]);
        rows.push(header.map((_, n) => row[n] ?? ""));
        i++;
      }
      found.push({ kind: "table", header, align, rows });
    } else if (item) {
      const ordered = /\d/.test(item[1]);
      const items: string[] = [];
      while (i < lines.length && !blank(lines[i])) {
        const next = ITEM.exec(lines[i]);
        if (next) {
          if (/\d/.test(next[1]) !== ordered) break;
          items.push(next[2]);
        } else if (/^\s/.test(lines[i]) && items.length > 0) {
          // An indented line carries on the item before it.
          items[items.length - 1] += ` ${lines[i].trim()}`;
        } else break;
        i++;
      }
      found.push({
        kind: "list",
        ordered,
        start: ordered ? Number.parseInt(item[1], 10) : 1,
        items,
      });
    } else {
      i++;
      while (
        i < lines.length &&
        !blank(lines[i]) &&
        !ITEM.test(lines[i]) &&
        !HEADING.test(lines[i]) &&
        !startsTable(lines, i)
      )
        i++;
      found.push({ kind: "paragraph", lines: lines.slice(start, i) });
    }
  }
  const last = found[found.length - 1];
  if (streaming && last && (last.kind === "list" || last.kind === "table")) {
    // Still being written: a line after it, not a trailing newline, ends it.
    found[found.length - 1] = { kind: "paragraph", lines: lines.slice(lastStart, i) };
  }
  return found;
}

/** A reply's words without their Markdown, for a one-line preview. */
export function plainText(text: string): string {
  const flat = (parts: Inline[]): string =>
    parts.map((p) => (p.t === "text" || p.t === "code" ? p.v : flat(p.c))).join("");
  return blocks(text)
    .flatMap((b) => {
      switch (b.kind) {
        case "paragraph":
          return b.lines;
        case "heading":
          return [b.text];
        case "list":
          return b.items;
        case "table":
          return [b.header, ...b.rows].map((row) => row.join(" "));
      }
    })
    .map((line) => flat(inline(line)))
    .join("\n");
}
