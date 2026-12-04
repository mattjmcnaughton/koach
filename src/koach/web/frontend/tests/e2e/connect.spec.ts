import { createHash, randomBytes, randomUUID } from "node:crypto";
import { type Server, createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { type BrowserContext, type Page, expect, test } from "@playwright/test";

// Connecting an app through OAuth on screen (T58, R3 TDD 9), against the real
// API. The fake client's metadata documents are served from loopback, which
// the server allows only with the test-only OAUTH_ALLOW_LOOPBACK_METADATA
// (R3 TDD 5.3). Its redirect to https://claude.example.test is caught here, so
// nothing leaves the machine. Synthetic data only.

const CALLBACK = "https://claude.example.test/callback";

let server: Server;
let meta: string;

test.beforeAll(async () => {
  server = createServer((request, response) => {
    const docs: Record<string, object> = {
      "/claude.json": { client_name: "Claude", redirect_uris: [CALLBACK] },
      "/code.json": { client_name: "Claude Code", redirect_uris: ["http://127.0.0.1/callback"] },
    };
    const doc = docs[request.url ?? ""];
    if (!doc) {
      response.writeHead(404).end();
      return;
    }
    response.writeHead(200, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ client_id: `${meta}${request.url}`, ...doc }));
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  meta = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});

test.afterAll(async () => {
  await new Promise((resolve) => server.close(resolve));
});

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: test.info().outputPath(`${test.info().project.name}-connect-${name}.png`),
    fullPage: true,
  });
}

function pkce() {
  const verifier = randomBytes(32).toString("base64url");
  const challenge = createHash("sha256").update(verifier).digest("base64url");
  return { verifier, challenge };
}

function authorizeUrl(client: string, redirectUri: string, challenge: string, state: string) {
  const query = new URLSearchParams({
    response_type: "code",
    client_id: `${meta}/${client}`,
    redirect_uri: redirectUri,
    code_challenge: challenge,
    code_challenge_method: "S256",
    state,
  });
  return `/oauth/authorize?${query}`;
}

/** Catch the browser's return to the fake client; resolves with its URL. */
function catchReturn(context: BrowserContext): Promise<URL> {
  return new Promise((resolve) => {
    context.route("https://claude.example.test/**", (route) => {
      resolve(new URL(route.request().url()));
      return route.fulfill({ contentType: "text/html", body: "<p>Synthetic client</p>" });
    });
  });
}

const requestPath = /\/connect\/[0-9a-f-]{36}$/;

test("the consent page asks who connects, and Deny tells the app no", async ({ page }) => {
  const returned = catchReturn(page.context());
  await page.goto(authorizeUrl("claude.json", CALLBACK, pkce().challenge, "synthetic-state-1"));
  await expect(page).toHaveURL(requestPath);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Claude wants to connect to your Koach",
  );
  await expect(page.getByRole("definition").first()).toHaveText(new URL(meta).host);
  await expect(page.getByRole("definition").nth(1)).toHaveText("claude.example.test");
  await expect(page.getByText("This app runs on a computer.", { exact: false })).toHaveCount(0);
  await expect(page.getByLabel("Its name in Koach")).toHaveValue("Claude");
  await expect(page.getByText(/^External agents' mode: /)).toBeVisible();
  await expect(
    page.getByText("Everything Claude reads goes to its provider.", { exact: false }),
  ).toBeVisible();
  // No tabs: the person arrived from another app.
  await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);
  // Approve and Deny are in view on arrival, without scrolling, at every size.
  await expect(page.getByRole("button", { name: "Approve" })).toBeInViewport();
  await expect(page.getByRole("button", { name: "Deny" })).toBeInViewport();
  // Captured once Approve is armed, as the person sees it a moment in.
  await expect(page.getByRole("button", { name: "Approve" })).toBeEnabled();
  await shot(page, "ready");
  // Dark follows the system; the Approve label keeps its contrast on pine.
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(page.locator("html")).toHaveCSS("background-color", "rgb(18, 23, 21)");
  await shot(page, "ready-dark");
  await page.emulateMedia({ colorScheme: "light" });

  // The name rule, as the person types: PRIV-5's line follows a usable name.
  const name = page.getByLabel("Its name in Koach");
  await name.fill("  kOaCh ");
  await expect(page.getByText("Koach is the built-in agent's name. Choose another.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve" })).toBeDisabled();
  await name.fill("My Claude");
  await expect(
    page.getByText("Everything My Claude reads goes to its provider.", { exact: false }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve" })).toBeEnabled();

  // Koach's origin, read before Deny sends the page on to the app's callback.
  const koach = new URL(page.url()).origin;
  await page.getByRole("button", { name: "Deny" }).click();
  const back = await returned;
  expect(back.origin + back.pathname).toBe(CALLBACK);
  expect(back.searchParams.get("error")).toBe("access_denied");
  expect(back.searchParams.get("state")).toBe("synthetic-state-1");
  expect(back.searchParams.get("iss")).toBe(koach);
  expect(back.searchParams.get("code")).toBeNull();
});

test("an app on a computer gets the honey note", async ({ page }) => {
  // Any port on a listed loopback redirect (RFC 8252).
  const redirect = "http://127.0.0.1:43123/callback";
  await page.goto(authorizeUrl("code.json", redirect, pkce().challenge, "synthetic-state-2"));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Claude Code wants to connect to your Koach",
  );
  await expect(
    page.getByText("This app runs on a computer. Approve only if you just started it there."),
  ).toBeVisible();
  await expect(page.getByRole("definition").nth(1)).toHaveText("127.0.0.1:43123");
  await shot(page, "loopback");

  // Every control on the page answers a 44-point tap.
  for (const target of await page.locator("main a, main button, main input").all()) {
    const box = await target.boundingBox();
    const html = await target.evaluate((el) => el.outerHTML);
    expect(box?.height ?? 0, html).toBeGreaterThanOrEqual(44);
    expect(box?.width ?? 0, html).toBeGreaterThanOrEqual(44);
  }

  // Too many approvals this hour: the server's answer, stubbed so the run
  // doesn't spend ten real approvals (its rule is T57's integration test).
  await page.route("**/api/oauth/requests/*/approve", (route) =>
    route.fulfill({
      status: 429,
      json: { error: { code: "too_many_approvals", message: "Synthetic.", details: [] } },
    }),
  );
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Too many apps connected this hour",
  );
  await shot(page, "too-many");
  await page.getByRole("link", { name: "Back to Today" }).click();
  await expect(page).toHaveURL(/\/today$/);
});

test("a link opened in another browser can't connect", async ({ page, browser }) => {
  await page.goto(authorizeUrl("claude.json", CALLBACK, pkce().challenge, "synthetic-state-3"));
  await expect(page).toHaveURL(requestPath);
  // The same person, signed in, but without this browser's koach_oauth cookie.
  const other = await browser.newContext({
    storageState: await page.context().storageState(),
  });
  await other.clearCookies({ name: "koach_oauth" });
  const elsewhere = await other.newPage();
  await elsewhere.goto(page.url());
  await expect(elsewhere.getByRole("heading", { level: 1 })).toHaveText(
    "Open this link in the browser that started it",
  );
  await expect(elsewhere.getByRole("button", { name: "Approve" })).toHaveCount(0);
  await shot(elsewhere, "wrong-browser");
  await other.close();
});

test("an expired request says to start again", async ({ page }) => {
  // Ten minutes is too long to wait: the server's answer is stubbed (T57's
  // integration test proves the 410).
  await page.route("**/api/oauth/requests/*", (route) =>
    route.fulfill({
      status: 410,
      json: { error: { code: "oauth_expired", message: "Synthetic.", details: [] } },
    }),
  );
  await page.goto(`/connect/${randomUUID()}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("This request has expired");
  await expect(page.getByText("Start again in the app.")).toBeVisible();
  await shot(page, "expired");
});

test("a request Koach refused before trusting it lands on the error page", async ({ page }) => {
  // Not a redirect the client lists: Koach never sends the browser there.
  await page.goto(
    authorizeUrl("claude.json", "https://elsewhere.example.test/cb", pkce().challenge, "x"),
  );
  await expect(page).toHaveURL(/\/connect\/error\?code=redirect_not_listed$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Koach couldn't connect that app",
  );
  await expect(page.getByText("doesn't list", { exact: false })).toBeVisible();
  await shot(page, "error");

  await page.goto(authorizeUrl("missing.json", CALLBACK, pkce().challenge, "x"));
  await expect(page).toHaveURL(/\/connect\/error\?code=client_not_found$/);
  await expect(page.getByText("couldn't find that app's details", { exact: false })).toBeVisible();
});

test.describe("signed out", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("a refused sign-in still returns to the request on the next try", async ({ page }) => {
    await page.goto(authorizeUrl("claude.json", CALLBACK, pkce().challenge, "synthetic-state-5"));
    await expect(page).toHaveURL(/\/sign-in\?return_to=/);
    await page.getByRole("button", { name: /^Sign in/ }).click();
    await page.getByRole("textbox", { name: "Username or email" }).fill("unverified");
    await page.getByRole("textbox", { name: "Password" }).fill("synthetic-password");
    await page.getByRole("button", { name: "Sign In" }).click();
    // The refusal's redirect carries only `refused`; this tab remembers the rest.
    await expect(page).toHaveURL(/\/sign-in\?refused=unverified$/);
    await expect(page.getByRole("alert")).toHaveText(/isn't confirmed yet/);
    await expect(page.getByRole("heading", { name: "Sign in to connect an app" })).toBeVisible();
  });

  test("Connect leads through sign-in back to the request; You lists it and Disconnect ends it", async ({
    page,
    context,
  }) => {
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    const origin = new URL(test.info().project.use.baseURL ?? "").origin;
    const returned = catchReturn(context);
    const { verifier, challenge } = pkce();
    await page.goto(authorizeUrl("claude.json", CALLBACK, challenge, "synthetic-state-4"));
    await expect(page).toHaveURL(/\/sign-in\?return_to=%2Fconnect%2F[0-9a-f-]{36}$/);
    const requestId = decodeURIComponent(new URL(page.url()).searchParams.get("return_to") ?? "");
    await expect(page.getByRole("heading", { name: "Sign in to connect an app" })).toBeVisible();
    await shot(page, "signed-out");

    await page.getByRole("button", { name: /^Sign in/ }).click();
    await page
      .getByRole("textbox", { name: "Username or email" })
      .fill(`connect-${test.info().project.name}`);
    await page.getByRole("textbox", { name: "Password" }).fill("synthetic-password");
    await page.getByRole("button", { name: "Sign In" }).click();
    await expect(page).toHaveURL(new RegExp(`${requestId}$`));
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "Claude wants to connect to your Koach",
    );
    // The account it reaches is the one just signed in.
    await expect(page.getByRole("definition").nth(2)).toHaveText(
      `connect-${test.info().project.name}@example.test`,
    );
    // A name of this run's own, so a run that stopped halfway never collides.
    const run = randomUUID().slice(0, 8);
    const connection = `Claude ${run}`;
    await page.getByLabel("Its name in Koach").fill(connection);

    await page.getByRole("button", { name: "Approve" }).click();
    const back = await returned;
    expect(back.searchParams.get("state")).toBe("synthetic-state-4");
    const code = back.searchParams.get("code");
    expect(code).toBeTruthy();

    // The fake client redeems its code, as Claude would from its servers.
    const token = await page.request.post("/oauth/token", {
      form: {
        grant_type: "authorization_code",
        code: code ?? "",
        redirect_uri: CALLBACK,
        client_id: `${meta}/claude.json`,
        code_verifier: verifier,
      },
    });
    expect(token.status()).toBe(200);
    const { access_token } = await token.json();
    const mcp = () =>
      page.request.post("/mcp", {
        headers: {
          Authorization: `Bearer ${access_token}`,
          Accept: "application/json, text/event-stream",
        },
        data: { jsonrpc: "2.0", id: 1, method: "ping" },
      });
    expect((await mcp()).status()).not.toBe(401);

    // Back to the answered request: it can't be answered again.
    await page.goto(requestId);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      "This request was already answered",
    );
    await shot(page, "answered");

    // A key beside the connection, so You lists both.
    const keyName = `Synthetic key ${run}`;
    const key = await page.request.post("/api/api-keys", {
      headers: { Origin: origin },
      data: { id: randomUUID(), name: keyName },
    });
    expect(key.ok()).toBe(true);

    await page.goto("/you/agents");
    await expect(page.getByRole("heading", { name: "Connect an app" })).toBeVisible();
    const row = page.getByRole("listitem").filter({ hasText: connection });
    const disconnect = row.getByRole("button", { name: `Disconnect ${connection}` });
    await expect(disconnect).toBeVisible();
    await expect(page.getByRole("button", { name: `Revoke ${keyName}'s key` })).toBeVisible();
    await expect(
      row.getByText(/^Connected \w{3} \d+ · 127\.0\.0\.1:\d+ · last used/),
    ).toBeVisible();
    await shot(page, "you-list");

    await page.getByRole("button", { name: "Copy", exact: true }).click();
    await expect(page.getByRole("button", { name: "Copied" })).toBeVisible();
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(`${origin}/mcp`);

    await disconnect.click();
    const sheet = page.getByRole("dialog", { name: `Disconnect ${connection}?` });
    await expect(sheet).toBeVisible();
    await shot(page, "disconnect-sheet");
    await sheet.getByRole("button", { name: "Disconnect" }).click();
    await expect(sheet).toHaveCount(0);
    await expect(disconnect).toHaveCount(0);
    await expect(row.getByText(/^Disconnected \w{3} \d+ · 127\.0\.0\.1:\d+$/)).toBeVisible();
    await shot(page, "you-disconnected");
    // Disconnecting ends access at once.
    expect((await mcp()).status()).toBe(401);

    // Leave the User as it was found.
    const revoke = page.getByRole("button", { name: `Revoke ${keyName}'s key` });
    await revoke.click();
    await page.getByRole("dialog").getByRole("button", { name: "Revoke" }).click();
    await expect(revoke).toHaveCount(0);
  });
});
