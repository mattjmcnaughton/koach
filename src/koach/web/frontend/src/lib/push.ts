// Web Push in the browser (T79, ported from Aleph's push.ts). Notifications
// need a service worker, the browser's permission and a subscription the
// server keeps as a push device. iOS only offers them to a Home Screen app,
// and only asks for permission in response to a tap.
import { apiFetch } from "./api";

type InstallState = "ok" | "needs_home_screen" | "unsupported";
/** What You › Reminders shows for Notifications on this device. */
export type PushState = "hidden" | "unsupported" | "needs_home_screen" | "blocked" | "off" | "on";

const DEVICE_KEY = "koach:push-device";
// iOS can drop a subscription silently, so it's registered again on every
// launch and return to the front (Aleph's D9), at most this often.
const REFRESH_MS = 10 * 60 * 1000;

function isIos(): boolean {
  return (
    /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1)
  );
}

function isStandalone(): boolean {
  return (
    window.matchMedia?.("(display-mode: standalone)").matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

export function installState(): InstallState {
  // A Safari tab on iPhone has no push at all; the Home Screen app does.
  if (isIos() && !isStandalone()) return "needs_home_screen";
  const supported =
    "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  return supported ? "ok" : "unsupported";
}

export function permission(): NotificationPermission {
  return "Notification" in window ? Notification.permission : "denied";
}

/** Register the service worker once per launch; harmless where unsupported. */
export function registerWorker(): void {
  if (!("serviceWorker" in navigator)) return;
  navigator.serviceWorker.register("/sw.js").catch(() => {
    /* Notifications then read as unavailable; nothing else depends on it. */
  });
}

async function worker(): Promise<ServiceWorkerRegistration> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      navigator.serviceWorker.ready,
      new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new Error("service worker unavailable")), 10000);
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

function keyBytes(key: string): Uint8Array<ArrayBuffer> {
  const base64 = key.replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(base64 + "=".repeat((4 - (base64.length % 4)) % 4)), (c) =>
    c.charCodeAt(0),
  );
}

/** The browser's subscription, if it has one. */
async function subscription(): Promise<PushSubscription | null> {
  if (installState() !== "ok") return null;
  return (await worker()).pushManager.getSubscription();
}

function sameBytes(a: ArrayBuffer, b: Uint8Array): boolean {
  const left = new Uint8Array(a);
  return left.length === b.length && left.every((byte, i) => byte === b[i]);
}

async function register(key: string): Promise<void> {
  const registration = await worker();
  const want = keyBytes(key);
  let existing = await registration.pushManager.getSubscription();
  // A subscription made under an earlier VAPID key can never be sent to with
  // this one: replace it, and the old endpoint answers 410 and is forgotten.
  const made = existing?.options?.applicationServerKey;
  if (existing && made && !sameBytes(made, want)) {
    await existing.unsubscribe();
    existing = null;
  }
  const sub =
    existing ??
    (await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: want,
    }));
  const json = sub.toJSON();
  if (!json.endpoint || !json.keys?.p256dh || !json.keys?.auth) {
    throw new Error("the browser gave an incomplete subscription");
  }
  const device = await apiFetch("/api/push-devices", {
    method: "post",
    body: { endpoint: json.endpoint, keys: { p256dh: json.keys.p256dh, auth: json.keys.auth } },
  });
  try {
    localStorage.setItem(DEVICE_KEY, device.id);
  } catch {
    /* Optional: the server owns the device. */
  }
  lastRefresh = Date.now();
}

let lastRefresh = Number.NEGATIVE_INFINITY;
let pending: Promise<void> | null = null;

/** Register again if permission is granted; on launch and on return to the front. */
export function refresh(key: string): Promise<void> {
  if (installState() !== "ok" || permission() !== "granted") return Promise.resolve();
  if (pending) return pending;
  if (Date.now() - lastRefresh < REFRESH_MS) return Promise.resolve();
  pending = register(key).finally(() => {
    pending = null;
  });
  return pending;
}

/**
 * Ask for permission and subscribe. Call it straight from the tap handler:
 * iOS only shows its prompt in response to one. False when not allowed.
 */
export async function enable(key: string): Promise<boolean> {
  const asked = permission() === "default" ? await Notification.requestPermission() : permission();
  if (asked !== "granted") return false;
  await register(key);
  return true;
}

/** Stop notifications on this device: unsubscribe and forget the device. */
export async function disable(): Promise<void> {
  let id: string | null = null;
  try {
    id = localStorage.getItem(DEVICE_KEY);
    localStorage.removeItem(DEVICE_KEY);
  } catch {
    /* optional */
  }
  await Promise.allSettled([
    id
      ? apiFetch("/api/push-devices/{device_id}", { method: "delete", params: { device_id: id } })
      : null,
    subscription().then((sub) => sub?.unsubscribe()),
  ]);
  lastRefresh = Number.NEGATIVE_INFINITY;
}

/** Hidden without a server key; otherwise what this device can do. */
export async function pushState(key: string | null): Promise<PushState> {
  if (!key) return "hidden";
  const install = installState();
  if (install !== "ok") return install;
  if (permission() === "denied") return "blocked";
  if (permission() !== "granted") return "off";
  return (await subscription()) ? "on" : "off";
}
