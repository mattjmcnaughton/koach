import { ApiError } from "@/lib/api";
import { useNavigate } from "@tanstack/react-router";
import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { ConnectFrame, EndedCard, card, primary, secondary } from "./ConnectFrame";
import {
  type Ability,
  type Ended,
  type OAuthRequest,
  abilities,
  endedBy,
  endedWords,
  isWebAddress,
  modeLabels,
  nameProblem,
  useAnswer,
  useArmed,
  useOAuthRequest,
} from "./connect";

/**
 * The consent page at /connect/{id} (T58, R3 TDD 9): who is asking, which
 * account it reaches, what it can do in the mode it gets, what the connection
 * will be called, and Approve or Deny. Only the person answers it, in the browser that started the request
 * (PERSON_ONLY, ADR 0008).
 */
export function ConnectScreen({ requestId, email }: { requestId: string; email?: string }) {
  const request = useOAuthRequest(requestId);
  const navigate = useNavigate();
  const signedOut = request.error instanceof ApiError && request.error.status === 401;
  useEffect(() => {
    // The Sign-in ended while the page was open: sign in, then come back here.
    if (signedOut) {
      navigate({
        to: "/sign-in",
        search: { return_to: `/connect/${requestId}` },
        replace: true,
      });
    }
  }, [signedOut, navigate, requestId]);

  let body: React.ReactNode;
  if (request.isPending || signedOut) {
    body = (
      <section aria-busy="true" className={card}>
        <p className="text-base text-muted">Loading the request…</p>
      </section>
    );
  } else if (request.isError) {
    // A malformed ID is 422 before the request is looked up: not found too.
    const malformed = request.error instanceof ApiError && request.error.status === 422;
    const ended = malformed ? "not_found" : endedBy(request.error);
    body = ended ? (
      <EndedCard {...endedWords(ended, undefined)} />
    ) : (
      <EndedCard
        title="Koach couldn't load this request"
        line="Nothing has been connected. Try again."
      >
        <button type="button" onClick={() => request.refetch()} className={secondary}>
          Try again
        </button>
      </EndedCard>
    );
  } else if (request.data.status !== "pending") {
    body = <EndedCard {...endedWords("answered", request.data.client_name)} />;
  } else {
    body = <Consent request={request.data} email={email} />;
  }
  return <ConnectFrame>{body}</ConnectFrame>;
}

function Consent({ request, email }: { request: OAuthRequest; email?: string }) {
  const answer = useAnswer(request.id);
  const armed = useArmed();
  const navigate = useNavigate();
  const [name, setName] = useState(request.client_name);
  const [ended, setEnded] = useState<Ended | null>(null);
  // The answer sent, once Koach accepted it: the browser is leaving.
  const [leaving, setLeaving] = useState<boolean | null>(null);
  const problem = nameProblem(name);
  const shownName = problem ? request.client_name : name.trim();

  function send(approve: boolean) {
    answer.mutate(approve ? { approve, name } : { approve }, {
      onSuccess: ({ redirect_to }) => {
        if (!isWebAddress(redirect_to)) {
          setEnded("not_found");
          return;
        }
        setLeaving(approve);
        window.location.assign(redirect_to);
      },
      onError: (error) => {
        if (error instanceof ApiError && error.status === 401) {
          navigate({ to: "/sign-in", search: { return_to: `/connect/${request.id}` } });
          return;
        }
        setEnded(endedBy(error));
      },
    });
  }

  if (ended) return <EndedCard {...endedWords(ended, request.client_name)} />;
  if (leaving !== null) {
    return (
      <section aria-live="polite" className={card}>
        <div className="space-y-2">
          <h1 className="font-display text-2xl font-medium">Returning you to the app</h1>
          <p className="text-base text-muted">
            {leaving ? `${shownName} is connected. ` : `${request.client_name} isn't connected. `}
            Koach is sending you back to{" "}
            <span className="break-all font-semibold text-ink">{request.redirect_host}</span>.
          </p>
        </div>
      </section>
    );
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!problem && armed) send(true);
  };
  // A refusal Koach didn't name (a 422 on the name, a dropped answer): the
  // request is still pending, so the person can answer again.
  const failure =
    answer.isError && endedBy(answer.error) === null
      ? answer.error instanceof ApiError && answer.error.status === 422
        ? "Koach didn't accept that name. Choose another."
        : "Koach didn't get your answer, so nothing has changed. Try again."
      : null;
  const sending = answer.isPending ? answer.variables?.approve : null;

  return (
    <form aria-labelledby="connect-title" onSubmit={submit} className={card} noValidate>
      <div className="space-y-1.5">
        <p className="text-sm font-semibold text-muted">Connection request</p>
        <h1
          id="connect-title"
          className="break-words font-display text-[1.75rem] leading-8 font-medium"
        >
          {request.client_name} wants to connect to your Koach
        </h1>
      </div>

      <dl className="divide-y divide-line border-y border-line text-base">
        <Fact term="Published by">{request.client_host}</Fact>
        <Fact term="Sends you back to">{request.redirect_host}</Fact>
        {email && <Fact term="Your account">{email}</Fact>}
      </dl>

      {request.loopback && (
        <p className="flex gap-2.5 rounded-xl bg-honey-soft px-3 py-2.5 text-base text-ink">
          <Icon path={computer} className="mt-0.5 shrink-0 text-honey" />
          <span>This app runs on a computer. Approve only if you just started it there.</span>
        </p>
      )}

      <section aria-labelledby="abilities-title" className="space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h2 id="abilities-title" className="break-words text-lg font-semibold">
            What {shownName} can do
          </h2>
          <p className="text-sm text-muted">
            External agents' mode:{" "}
            <span className="font-semibold text-ink">{modeLabels[request.agent_mode]}</span>
          </p>
        </div>
        <ul className="space-y-3">
          {abilities(request.agent_mode).map((ability) => (
            <AbilityRow key={ability.title} ability={ability} />
          ))}
        </ul>
        <p className="text-sm text-muted">
          The mode applies to every app you connect; change it any time in You › External agents.
          Everything {shownName} reads goes to its provider.
        </p>
      </section>

      <div className="space-y-1.5">
        <label htmlFor="connection-name" className="block text-base font-semibold">
          Its name in Koach
        </label>
        <input
          id="connection-name"
          autoComplete="off"
          value={name}
          aria-invalid={problem !== null}
          aria-describedby="connection-name-hint"
          onChange={(event) => setName(event.target.value)}
          className="min-h-11 w-full rounded-lg border border-edge bg-card px-3 text-base text-ink placeholder:text-faint"
        />
        <p
          id="connection-name-hint"
          className={`text-sm ${problem ? "text-danger" : "text-muted"}`}
        >
          {problem ?? "Shown on what it records. Disconnect it any time in You › External agents."}
        </p>
      </div>

      {/* Pinned to the screen's foot while the card scrolls under it, so the answer
          is always in reach on a phone; it settles back into the card at its end. */}
      <div className="sticky bottom-0 -mx-5 -mb-5 space-y-2 rounded-b-2xl border-t border-line bg-card px-5 pt-3 pb-[max(var(--safe-bottom),1.25rem)]">
        {failure && (
          <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-base text-danger">
            {failure}
          </p>
        )}
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            disabled={answer.isPending}
            onClick={() => send(false)}
            className={secondary}
          >
            {sending === false ? "Denying…" : "Deny"}
          </button>
          <button
            type="submit"
            disabled={answer.isPending || problem !== null || !armed}
            className={primary}
          >
            {sending ? "Approving…" : "Approve"}
          </button>
        </div>
      </div>
    </form>
  );
}

function Fact({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 py-2.5">
      <dt className="text-muted">{term}</dt>
      <dd className="min-w-0 break-all text-right font-semibold">{children}</dd>
    </div>
  );
}

// Each kind of ability: what a screen reader hears, its tone and its mark.
const kinds: Record<Ability["kind"], { said: string; tone: string; path: string }> = {
  yes: { said: "Can", tone: "bg-pine-soft text-pine-strong", path: "M5 10.5l3.2 3.2L15 7" },
  ask: {
    said: "Only as a suggestion",
    tone: "bg-plum-soft text-plum",
    path: "M4.5 10a5.5 5.5 0 1 1 2.2 4.4L4 15.5l.9-2.6A5.4 5.4 0 0 1 4.5 10z",
  },
  no: { said: "Can't", tone: "bg-stone-soft text-muted", path: "M6 6l8 8M14 6l-8 8" },
};
const computer = "M3.5 5.5h13v8h-13zM7.5 16.5h5M10 13.5v3";

function AbilityRow({ ability }: { ability: Ability }) {
  const { said, tone, path } = kinds[ability.kind];
  return (
    <li className="flex gap-3">
      <span className={`mt-0.5 grid size-7 shrink-0 place-items-center rounded-full ${tone}`}>
        <Icon path={path} />
      </span>
      <div className="min-w-0">
        <p className="font-semibold">
          <span className="sr-only">{said}: </span>
          {ability.title}
        </p>
        <p className="text-sm text-muted">{ability.line}</p>
      </div>
    </li>
  );
}

function Icon({ path, className = "" }: { path: string; className?: string }) {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      className={`size-5 ${className}`}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={path} />
    </svg>
  );
}
