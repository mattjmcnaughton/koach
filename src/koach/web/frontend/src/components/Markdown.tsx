import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { type Block, type Inline, blocks, inline } from "./markdownBlocks";
import "./markdown.css";

// An agent's reply in the safe Markdown subset (T86, plan 4.6), parsed by
// ./markdownBlocks. Only React text nodes and the elements below are rendered, so
// HTML in a reply stays text (constitution 4.3). Its look lives in the --md-*
// tokens (tokens.css), so a redesign restyles it there.

function anchor(href: string, label: ReactNode, key: number | string) {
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

/** Parsed inline text as React nodes: text nodes and the elements it names. */
export function nodes(parts: Inline[]): ReactNode[] {
  // A part has no identity but its place, and a reply's parts only grow at the end.
  return parts.map((part, place) => {
    const key = `${part.t}-${place}`;
    switch (part.t) {
      case "text":
        return part.v;
      case "code":
        return <code key={key}>{part.v}</code>;
      case "strong":
        return <strong key={key}>{nodes(part.c)}</strong>;
      case "em":
        return <em key={key}>{nodes(part.c)}</em>;
      case "link":
        return anchor(part.href, nodes(part.c), key);
      case "screen":
        return (
          <Link key={key} to={part.to}>
            {nodes(part.c)}
          </Link>
        );
    }
  });
}

const text = (line: string) => nodes(inline(line));

function BlockView({ block }: { block: Block }) {
  switch (block.kind) {
    case "paragraph":
      return <p>{text(block.lines.join("\n"))}</p>;
    case "heading":
      return (
        <p>
          <strong>{text(block.text)}</strong>
        </p>
      );
    case "list": {
      const items = block.items.map((item, n) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: items have no identity but their place
        <li key={n}>{text(item)}</li>
      ));
      return block.ordered ? (
        <ol start={block.start === 1 ? undefined : block.start}>{items}</ol>
      ) : (
        <ul>{items}</ul>
      );
    }
    case "table":
      return (
        <div className="md-table">
          <table>
            <thead>
              <tr>
                {block.header.map((cell, n) => (
                  // biome-ignore lint/suspicious/noArrayIndexKey: a column is its place
                  <th key={n} scope="col" style={{ textAlign: block.align[n] ?? undefined }}>
                    {text(cell)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row, r) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: a row is its place
                <tr key={r}>
                  {row.map((cell, n) => (
                    // biome-ignore lint/suspicious/noArrayIndexKey: a column is its place
                    <td key={n} style={{ textAlign: block.align[n] ?? undefined }}>
                      {text(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
  }
}

export function Markdown({
  text: source,
  streaming = false,
  className = "",
}: {
  text: string;
  /** Still streaming: a list or table being written shows as plain lines. */
  streaming?: boolean;
  className?: string;
}) {
  return (
    <div className={`md ${className}`}>
      {blocks(source, streaming).map((block, n) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: blocks only grow at the end
        <BlockView key={n} block={block} />
      ))}
    </div>
  );
}
