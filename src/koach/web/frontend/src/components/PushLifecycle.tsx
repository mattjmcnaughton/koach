import { remindersKey } from "@/features/you/reminders";
import { apiFetch } from "@/lib/api";
import { installState, permission, refresh } from "@/lib/push";
import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";

/**
 * Registers this device's push subscription again on every launch and every
 * return to the front (T79, Aleph's D9): iOS can drop one without a word.
 * Only a device that allowed notifications asks for the server's key, so no
 * other screen pays for a read it doesn't need.
 */
export function PushLifecycle() {
  const allowed = installState() === "ok" && permission() === "granted";
  const key = useQuery({
    queryKey: remindersKey,
    queryFn: () => apiFetch("/api/reminders"),
    enabled: allowed,
  }).data?.vapid_public_key;
  useEffect(() => {
    if (!key) return;
    const again = () => {
      if (document.visibilityState === "visible") refresh(key).catch(() => {});
    };
    again();
    document.addEventListener("visibilitychange", again);
    return () => document.removeEventListener("visibilitychange", again);
  }, [key]);
  return null;
}
