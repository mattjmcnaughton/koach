import { ConversationSheet } from "@/features/conversation/ConversationSheet";
import { PhotoButton } from "@/features/conversation/PhotoButton";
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
// Its camera attaches a meal photo and opens the sheet, ready to add words.
// Closing the sheet drops the photo, which Koach never keeps (AGT-6).
// Above the bar, a screen may mount its quick-add chips into QUICK_ADD_SLOT:
// Today does (UI-10).

/** Where a screen mounts its quick-add chips, above the bar (UI-10): Today's. */
export const QUICK_ADD_SLOT = "quick-add";

export function TellKoach() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const tell = useTellKoach();
  const [open, setOpen] = useState(false);
  const label = tell.draft.trim() || `Tell ${AGENT_NAME}…`;
  return (
    <div className="tell-koach-dock">
      <div id={QUICK_ADD_SLOT} className="mx-auto max-w-lg md:max-w-none" />
      <div className="mx-auto flex max-w-lg items-center gap-2 md:max-w-none">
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
        <PhotoButton
          onPhoto={(file) => {
            setOpen(true);
            void tell.attach(file);
          }}
        />
      </div>
      {open && profile.data && (
        <ConversationSheet
          tell={tell}
          units={profile.data.units}
          timeZone={profile.data.time_zone}
          onClose={() => {
            tell.removePhoto();
            setOpen(false);
          }}
        />
      )}
    </div>
  );
}
