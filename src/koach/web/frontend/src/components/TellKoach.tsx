import { ConversationSheet } from "@/features/conversation/ConversationSheet";
import { AGENT_NAME } from "@/features/conversation/conversation";
import "@/features/conversation/conversation.css";
import { useTellKoach } from "@/features/conversation/useTellKoach";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

// The Tell Koach bar on every screen (UI-9): above the tabs on a phone, at the
// foot of the screen's column from md up. Tapping it opens the conversation as
// a sheet over the current screen. The draft and a reply on its way live here,
// above the sheet, so closing the sheet loses neither (NFR-3).
//
// The camera button for a meal photo waits for T20, which adds photos to a Turn.
export function TellKoach() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const tell = useTellKoach();
  const [open, setOpen] = useState(false);
  const label = tell.draft.trim() || `Tell ${AGENT_NAME}…`;
  return (
    <div className="tell-koach-dock">
      <div className="mx-auto max-w-lg md:max-w-none">
        <button
          type="button"
          aria-haspopup="dialog"
          onClick={() => setOpen(true)}
          className="flex min-h-11 w-full min-w-0 items-center gap-2 rounded-2xl border border-edge bg-card px-3 text-left text-base shadow-soft [@media(hover:hover)]:hover:border-pine"
        >
          <span className="size-2 shrink-0 rounded-full bg-plum" aria-hidden="true" />
          <span className={`truncate ${tell.draft.trim() ? "text-ink" : "text-faint"}`}>
            {label}
          </span>
          {tell.pending && (
            <output className="ml-auto shrink-0 text-xs text-muted">
              {AGENT_NAME} is answering…
            </output>
          )}
          {!tell.pending && tell.failure && (
            <span className="ml-auto shrink-0 text-xs font-semibold text-danger">Not sent</span>
          )}
        </button>
      </div>
      {open && profile.data && (
        <ConversationSheet
          tell={tell}
          units={profile.data.units}
          timeZone={profile.data.time_zone}
          onClose={() => setOpen(false)}
        />
      )}
    </div>
  );
}
