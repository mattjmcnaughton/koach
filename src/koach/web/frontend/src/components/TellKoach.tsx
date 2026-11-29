import { ConversationSheet } from "@/features/conversation/ConversationSheet";
import { PhotoButton } from "@/features/conversation/PhotoButton";
import { AGENT_NAME } from "@/features/conversation/conversation";
import "@/features/conversation/conversation.css";
import { useTellKoach } from "@/features/conversation/useTellKoach";
import type { Starter } from "@/lib/agentStream";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import {
  type ReactNode,
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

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

/** A Turn to open the conversation at, ringed, and when its offer was drafted. */
export interface ConversationFocus {
  turnId: string;
  /** The offer's `created_at`: reading Turns before it finds a Turn older than those loaded. */
  at: string;
}

/** An interview or skill drafting to start as the sheet opens, with its first words. */
export interface ConversationStart {
  starter: Starter;
  text: string;
}

type Opened = { focus: ConversationFocus | null; start?: ConversationStart } | null;

const Opener = createContext<{
  opened: Opened;
  open: (focus?: ConversationFocus) => void;
  /** Open the conversation and send a Turn that starts the interview or drafting (Q12). */
  start: (start: ConversationStart) => void;
  close: () => void;
} | null>(null);

/** Whether the conversation sheet is open, and at which Turn; above every screen. */
export function ConversationOpener({ children }: { children: ReactNode }) {
  const [opened, setOpened] = useState<Opened>(null);
  const value = useMemo(
    () => ({
      opened,
      open: (focus?: ConversationFocus) => setOpened({ focus: focus ?? null }),
      start: (start: ConversationStart) => setOpened({ focus: null, start }),
      close: () => setOpened(null),
    }),
    [opened],
  );
  return <Opener.Provider value={value}>{children}</Opener.Provider>;
}

/** Open or close the conversation: at a Turn, as Today's offer line does (UI-2), or to type. */
export function useConversationOpener() {
  const opener = useContext(Opener);
  if (!opener) throw new Error("useConversationOpener needs a ConversationOpener above it");
  return opener;
}

export function TellKoach() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const tell = useTellKoach();
  const { opened, open, close } = useConversationOpener();
  const start = opened?.start;
  const { begin } = tell;
  // Sent once per start, the Turn that begins it; `begin` changes with each send.
  const begun = useRef<ConversationStart | null>(null);
  useEffect(() => {
    if (!start || begun.current === start) return;
    begun.current = start;
    begin(start.starter, start.text);
  }, [start, begin]);
  const label = tell.draft.trim() || `Tell ${AGENT_NAME}…`;
  return (
    <div className="tell-koach-dock">
      <div id={QUICK_ADD_SLOT} className="mx-auto max-w-lg md:max-w-none" />
      <div className="mx-auto flex max-w-lg items-center gap-2 md:max-w-none">
        <button
          type="button"
          aria-haspopup="dialog"
          onClick={() => open()}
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
            open();
            void tell.attach(file);
          }}
        />
      </div>
      {opened && profile.data && (
        <ConversationSheet
          key={opened.focus?.turnId ?? "compose"}
          tell={tell}
          units={profile.data.units}
          timeZone={profile.data.time_zone}
          focus={opened.focus}
          onClose={() => {
            tell.removePhoto();
            tell.endStarter();
            close();
          }}
        />
      )}
    </div>
  );
}
