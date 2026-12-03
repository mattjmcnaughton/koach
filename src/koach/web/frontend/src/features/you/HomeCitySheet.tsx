import { ApiError, apiFetch } from "@/lib/api";
import type { components } from "@/lib/api.gen";
import { Sheet, dangerButton, inputClass, saveLabel, secondaryButton } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";

type Place = components["schemas"]["PlaceOut"];
type HomePlace = components["schemas"]["HomePlaceIn"];

/** How a place reads everywhere: "Brooklyn, New York, United States". */
export function placeLine(place: Place): string {
  return place.area ? `${place.name}, ${place.area}` : place.name;
}

// Typing pauses this long before Koach searches; Enter searches at once.
const PAUSE_MS = 300;

/**
 * The home city sheet (R4 TDD 9, D42): a search, up to 5 places, and Remove
 * when one is set. Choosing a place sends its ID and the text that found it, so
 * the server repeats the search and takes the coordinates from Open-Meteo; the
 * browser never sends a position and never asks for the device's location (Q2
 * default, awaiting Matt). When the provider fails, what was typed stays (NFR-3).
 */
export function HomeCitySheet({ place, onClose }: { place: Place | null; onClose: () => void }) {
  const fieldId = useId();
  const noteId = useId();
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const [confirming, setConfirming] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setQuery(text.trim()), PAUSE_MS);
    return () => clearTimeout(timer);
  }, [text]);

  const searching = query.length >= 2;
  const places = useQuery({
    queryKey: ["places", query],
    queryFn: () => apiFetch("/api/places", { query: { q: query } }),
    enabled: searching,
    retry: false,
    staleTime: 60_000,
  });

  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: (home_place: HomePlace | null) =>
      apiFetch("/api/profile", { method: "patch", body: { home_place } }),
    onSuccess: (profile) => {
      queryClient.setQueryData(["profile"], profile);
      onClose();
    },
  });

  return (
    <Sheet
      title="Home city"
      busy={save.isPending}
      error={null}
      submitLabel={saveLabel("Search", save.isPending, null)}
      // Enter searches without waiting for the pause, or again after a failure.
      onSubmit={() => (text.trim() === query ? places.refetch() : setQuery(text.trim()))}
      onClose={onClose}
      closeOnly
      remove={
        place && !confirming ? { label: "Remove", onClick: () => setConfirming(true) } : undefined
      }
    >
      {confirming && place ? (
        <div className="space-y-3 rounded-2xl bg-cream px-3 py-3">
          <p className="text-sm">
            Remove {placeLine(place)}? Koach won't have a city for forecasts until you choose one.
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={save.isPending}
              onClick={() => save.mutate(null)}
              className={`${dangerButton} border border-danger/30`}
            >
              {save.isPending ? "Removing…" : "Remove home city"}
            </button>
            <button
              type="button"
              disabled={save.isPending}
              onClick={() => setConfirming(false)}
              className={secondaryButton}
            >
              Keep it
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className="space-y-1.5">
            <label htmlFor={fieldId} className="block text-sm font-semibold">
              Search for your city
            </label>
            <input
              id={fieldId}
              type="search"
              value={text}
              maxLength={60}
              autoComplete="off"
              enterKeyHint="search"
              aria-describedby={noteId}
              placeholder={place ? place.name : "City, town or district"}
              onChange={(event) => setText(event.target.value)}
              className={inputClass}
            />
            <p id={noteId} className="text-xs text-muted">
              Koach sends only this city to Open-Meteo, for forecasts.
            </p>
          </div>
          {searching && (
            <Results
              query={query}
              places={places}
              choosing={save.isPending ? save.variables : null}
              onChoose={(found) => save.mutate({ id: found.id, name: query })}
            />
          )}
        </>
      )}
      {save.isError && (
        <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          {saveFailure(save.error)}
        </p>
      )}
    </Sheet>
  );
}

function Results({
  query,
  places,
  choosing,
  onChoose,
}: {
  query: string;
  places: {
    data?: { places: Place[] };
    isFetching: boolean;
    isError: boolean;
    refetch: () => unknown;
  };
  choosing: HomePlace | null | undefined;
  onChoose: (place: Place) => void;
}) {
  // A refetch in the background keeps the listed places on screen.
  if (places.isFetching && !places.data) {
    return <output className="block px-1 text-sm text-muted">Searching for “{query}”…</output>;
  }
  if (places.isError || !places.data) {
    return (
      <div
        role="alert"
        className="space-y-1 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger"
      >
        <p>Koach couldn't reach the place search. What you typed is still here.</p>
        <button
          type="button"
          onClick={() => places.refetch()}
          className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
        >
          Search again
        </button>
      </div>
    );
  }
  if (places.data.places.length === 0) {
    return <p className="rounded-2xl bg-cream px-3 py-3 text-sm">No places match “{query}”.</p>;
  }
  return (
    <div className="space-y-1">
      <ul aria-label="Places" className="divide-y divide-line rounded-2xl bg-cream">
        {places.data.places.map((found) => (
          <li key={found.id}>
            <button
              type="button"
              disabled={choosing != null}
              onClick={() => onChoose(found)}
              className="flex min-h-11 w-full flex-col justify-center rounded-2xl px-3 py-2 text-left transition-colors disabled:opacity-60 [@media(hover:hover)]:hover:bg-pine-soft"
            >
              <span className="text-sm font-semibold">
                {found.name}
                {choosing?.id === found.id && " · Saving…"}
              </span>
              {found.area && <span className="text-xs text-muted">{found.area}</span>}
            </button>
          </li>
        ))}
      </ul>
      {/* Open-Meteo's terms (CC BY 4.0) ask for this beside its data (ADR 0013). */}
      <a
        href="https://open-meteo.com/"
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex min-h-11 items-center px-1 text-xs text-muted underline underline-offset-2"
      >
        Place data by Open-Meteo.com
      </a>
    </div>
  );
}

function saveFailure(error: Error): string {
  if (error instanceof ApiError) {
    if (error.code === "place_not_found")
      return "That place isn't in the search any more. Search again.";
    if (error.code === "weather_unavailable") {
      return "Koach couldn't reach Open-Meteo to check that place, so nothing changed. Try again.";
    }
  }
  return "That didn't reach Koach, so nothing changed. Try again.";
}
