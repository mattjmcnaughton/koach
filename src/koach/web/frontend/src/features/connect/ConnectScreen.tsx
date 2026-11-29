import { ApiError } from "@/lib/api";
import { useNavigate } from "@tanstack/react-router";
import { type FormEvent, useEffect, useState } from "react";
import { ConnectFrame, EndedCard, card, primary, secondary } from "./ConnectFrame";
import {
  type Ended,
  type OAuthRequest,
  endedBy,
  endedWords,
  isWebAddress,
  modeLine,
  nameProblem,
  useAnswer,
  useArmed,
  useOAuthRequest,
} from "./connect";

/**
 * The consent page at /connect/{id} (T58, R3 TDD 9): who is asking, where Koach
 * sends the person back, what the connection will be called, and Connect or
 * Cancel. Only the person answers it, in the browser that started the request
 * (PERSON_ONLY, ADR 0008).
 */
export function ConnectScreen({ requestId }: { requestId: string }) {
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
        <p className="text-sm text-muted">Loading the request…</p>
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
    body = <Consent request={request.data} />;
  }
  return <ConnectFrame>{body}</ConnectFrame>;
}

function Consent({ request }: { request: OAuthRequest }) {
  const answer = useAnswer(request.id);
  const armed = useArmed();
  const navigate = useNavigate();
  const [name, setName] = useState(request.client_name);
  const [ended, setEnded] = useState<Ended | null>(null);
  const [leaving, setLeaving] = useState(false);
  const problem = nameProblem(name);
  const shownName = problem ? request.client_name : name.trim();

  function send(approve: boolean) {
    answer.mutate(approve ? { approve, name } : { approve }, {
      onSuccess: ({ redirect_to }) => {
        if (!isWebAddress(redirect_to)) {
          setEnded("not_found");
          return;
        }
        setLeaving(true);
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
  if (leaving) {
    return (
      <section aria-live="polite" className={card}>
        <h1 className="font-display text-2xl font-semibold">Returning you to the app</h1>
        <p className="text-sm text-muted">
          Koach is sending you back to{" "}
          <span className="break-all font-semibold text-ink">{request.redirect_host}</span>.
        </p>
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

  return (
    <form aria-labelledby="connect-title" onSubmit={submit} className={card} noValidate>
      <div className="space-y-1">
        <h1 id="connect-title" className="break-words font-display text-2xl font-semibold">
          Connect {request.client_name}?
        </h1>
        <p className="text-sm text-muted">
          Published by{" "}
          <span className="break-all font-semibold text-ink">{request.client_host}</span>
        </p>
        <p className="text-sm text-muted">
          Returns you to{" "}
          <span className="break-all font-semibold text-ink">{request.redirect_host}</span>
        </p>
      </div>
      {request.loopback && (
        <p className="rounded-2xl bg-stone-soft px-3 py-2 text-sm text-ink">
          This app runs on a computer. Connect only if you just started it there.
        </p>
      )}
      <div className="space-y-1">
        <label htmlFor="connection-name" className="block text-sm font-semibold">
          Its name in Koach
        </label>
        <input
          id="connection-name"
          autoComplete="off"
          value={name}
          aria-invalid={problem !== null}
          aria-describedby="connection-name-hint"
          onChange={(event) => setName(event.target.value)}
          className="min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink placeholder:text-faint"
        />
        <p
          id="connection-name-hint"
          className={`text-xs ${problem ? "text-danger" : "text-muted"}`}
        >
          {problem ?? "It appears on what this app records and offers."}
        </p>
      </div>
      <div className="space-y-1 text-sm">
        <p className="text-muted">{modeLine(request.agent_mode)}</p>
        <p className="break-words text-ink">Everything {shownName} reads goes to its provider.</p>
      </div>
      {failure && (
        <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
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
          Cancel
        </button>
        <button
          type="submit"
          disabled={answer.isPending || problem !== null || !armed}
          className={primary}
        >
          {answer.isPending && answer.variables?.approve ? "Connecting…" : "Connect"}
        </button>
      </div>
    </form>
  );
}
