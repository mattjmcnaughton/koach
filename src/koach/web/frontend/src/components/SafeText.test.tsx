import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SafeText } from "./SafeText";

function renderText(text: string) {
  return render(<SafeText text={text} />).container;
}

describe("SafeText", () => {
  it("renders HTML as inert text", () => {
    const container = renderText("<script>alert(1)</script><img src=x onerror=alert(1)>");
    expect(container.querySelector("script, img")).toBeNull();
    expect(container.textContent).toBe("<script>alert(1)</script><img src=x onerror=alert(1)>");
  });

  it.each([
    "[x](javascript:alert(1))",
    "[x](JavaScript:alert(1))",
    "[x](data:text/html,<b>hi</b>)",
    "[x](http://example.com)",
    "[x](//example.com)",
  ])("shows %s as the text it was written as", (text) => {
    const container = renderText(text);
    expect(container.querySelector("a")).toBeNull();
    expect(container.textContent).toBe(text);
  });

  it("renders an https Markdown link as a link", () => {
    const container = renderText("See [the plan](https://example.com/plan?a=1) today.");
    const link = container.querySelector("a");
    expect(link?.getAttribute("href")).toBe("https://example.com/plan?a=1");
    expect(link?.getAttribute("rel")).toBe("noopener noreferrer nofollow");
    expect(link?.textContent).toBe("the plan");
    expect(container.textContent).toBe("See the plan today.");
  });

  it("links a bare https URL without its trailing punctuation", () => {
    const container = renderText("Read https://example.com/a, then rest.");
    expect(container.querySelector("a")?.getAttribute("href")).toBe("https://example.com/a");
    expect(container.textContent).toBe("Read https://example.com/a, then rest.");
  });

  it("plain shows even an https link as the text it was written as", () => {
    const text = "Tap [Apply](https://example.com/x) or https://example.com/y <b>now</b>";
    const { container } = render(<SafeText text={text} plain />);
    expect(container.querySelector("a, b")).toBeNull();
    expect(container.textContent).toBe(text);
  });
});
