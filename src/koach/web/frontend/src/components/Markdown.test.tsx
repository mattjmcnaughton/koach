import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Markdown } from "./Markdown";
import { blocks, inline, plainText } from "./markdownBlocks";

const html = (text: string, streaming = false) =>
  render(<Markdown text={text} streaming={streaming} />).container;

const TABLE = "| Day | Squat |\n| --- | ---: |\n| 30 Nov | 100 kg |\n| 1 Dec | 105 kg |";

describe("Markdown", () => {
  it("renders a list, a table, bold, italic, code and an https link", () => {
    const c = html(
      `Your **squat** is *up*:\n\n- 100 kg\n- 105 kg\n\n${TABLE}\n\nSee \`e1RM\` at [the guide](https://example.com/g).`,
    );
    expect([...c.querySelectorAll("li")].map((li) => li.textContent)).toEqual(["100 kg", "105 kg"]);
    expect(c.querySelector("strong")?.textContent).toBe("squat");
    expect(c.querySelector("em")?.textContent).toBe("up");
    expect(c.querySelector("code")?.textContent).toBe("e1RM");
    expect([...c.querySelectorAll("th")].map((th) => th.textContent)).toEqual(["Day", "Squat"]);
    expect([...c.querySelectorAll("tbody tr")].map((tr) => tr.textContent)).toEqual([
      "30 Nov100 kg",
      "1 Dec105 kg",
    ]);
    expect(c.querySelector("td:last-child")?.getAttribute("style")).toContain("right");
    const link = c.querySelector("a");
    expect(link?.getAttribute("href")).toBe("https://example.com/g");
    expect(link?.getAttribute("rel")).toBe("noopener noreferrer nofollow");
  });

  it("shows raw HTML as text and never renders it", () => {
    const text = "<script>alert(1)</script> **<img src=x onerror=alert(1)>**";
    const c = html(text);
    expect(c.querySelector("script, img")).toBeNull();
    expect(c.textContent).toBe("<script>alert(1)</script> <img src=x onerror=alert(1)>");
  });

  it.each([
    "[x](javascript:alert(1))",
    "[x](JavaScript:alert(1))",
    "[x](data:text/html,<b>hi</b>)",
    "[x](http://example.com)",
    "[x](//example.com)",
    "[x](/admin)",
  ])("shows %s as the text it was written as", (text) => {
    const c = html(text);
    expect(c.querySelector("a")).toBeNull();
    expect(c.textContent).toBe(text);
  });

  it("links a Koach screen, and only a real one", () => {
    expect(inline("Open [Season](/season).")).toEqual([
      { t: "text", v: "Open " },
      { t: "screen", to: "/season", c: [{ t: "text", v: "Season" }] },
      { t: "text", v: "." },
    ]);
    expect(inline("[Review](/week/review/)")[0]).toMatchObject({ t: "screen", to: "/week/review" });
    expect(inline("[x](/season/../you?x=1)")).toEqual([
      { t: "text", v: "[x](/season/../you?x=1)" },
    ]);
  });

  it("renders bold italic, bold inside italic, and links inside bold", () => {
    const c = html(
      "***both*** and *it **b** x* and **see https://example.com/a** and **[Season](https://example.com/s)**",
    );
    expect(c.textContent).toBe("both and it b x and see https://example.com/a and Season");
    expect(c.querySelector("strong > em")?.textContent).toBe("both");
    expect(c.querySelector("em > strong")?.textContent).toBe("b");
    expect([...c.querySelectorAll("strong > a")].map((a) => a.getAttribute("href"))).toEqual([
      "https://example.com/a",
      "https://example.com/s",
    ]);
    expect(inline("**[Season](/season)**")).toEqual([
      { t: "strong", c: [{ t: "screen", to: "/season", c: [{ t: "text", v: "Season" }] }] },
    ]);
  });

  it("shows where a link goes when its label poses as another address", () => {
    const c = html(
      "[https://koach.example/you](https://evil.example/x) and [https://a.example](https://a.example/)",
    );
    expect([...c.querySelectorAll("a")].map((a) => a.textContent)).toEqual([
      "https://evil.example/x",
      "https://a.example",
    ]);
  });

  it("parses long, hostile lines in linear time", () => {
    const hostile = [
      `# a${" ".repeat(20_000)}b`,
      `${"**a ".repeat(5_000)}`,
      `${"[".repeat(20_000)}`,
      `|${" ".repeat(20_000)}-`,
      `*${" *a".repeat(5_000)}`,
    ];
    for (const line of hostile) {
      const started = performance.now();
      plainText(line);
      for (const b of blocks(line, true)) if (b.kind === "paragraph") inline(b.lines.join("\n"));
      expect(performance.now() - started).toBeLessThan(250);
    }
  });

  it("reads a heading's words without its closing hashes", () => {
    expect(blocks("## Squat ##")).toEqual([{ kind: "heading", text: "Squat" }]);
    expect(blocks("# C#")).toEqual([{ kind: "heading", text: "C#" }]);
  });

  it("leaves snake_case and a lone star alone", () => {
    expect(inline("read_series at 5 * 3")).toEqual([{ t: "text", v: "read_series at 5 * 3" }]);
  });

  it("shows a list or table still streaming as plain lines until a line ends it", () => {
    const half = "Here:\n\n| Day | Squat |\n| --- | --- |\n| 30 Nov | 10";
    expect(blocks(half, true).map((b) => b.kind)).toEqual(["paragraph", "paragraph"]);
    expect(html(half, true).querySelector("table")).toBeNull();
    // A trailing newline could still be followed by another row.
    expect(blocks(`${TABLE}\n`, true).map((b) => b.kind)).toEqual(["paragraph"]);
    expect(blocks(`${TABLE}\n\nThat's 5 kg up.`, true).map((b) => b.kind)).toEqual([
      "table",
      "paragraph",
    ]);
    expect(blocks("- 100 kg\n- 10", true).map((b) => b.kind)).toEqual(["paragraph"]);
    // Done, the same text is a table.
    expect(blocks(TABLE).map((b) => b.kind)).toEqual(["table"]);
  });

  it("starts a list under a paragraph line and keeps an ordered list's number", () => {
    expect(blocks("The plan:\n3. Squat\n4. Bench\n   heavy")).toEqual([
      { kind: "paragraph", lines: ["The plan:"] },
      { kind: "list", ordered: true, start: 3, items: ["Squat", "Bench heavy"] },
    ]);
  });
});
