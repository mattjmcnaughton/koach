import type { components } from "@/lib/api.gen";
import { useState } from "react";
import { HomeCitySheet, placeLine } from "./HomeCitySheet";
import { RowContent } from "./LinkRow";

type Place = components["schemas"]["PlaceOut"];

/** You › Profile › Home city (R4 TDD 9): the place, or "Not set", opening its sheet. */
export function HomeCityRow({ place }: { place: Place | null }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="-mx-2 flex min-h-11 w-[calc(100%+1rem)] items-center justify-between gap-3 rounded-2xl px-2 py-2.5 text-left transition-colors [@media(hover:hover)]:hover:bg-cream"
      >
        <RowContent title="Home city" summary={place ? placeLine(place) : "Not set"} />
      </button>
      {open && <HomeCitySheet place={place} onClose={() => setOpen(false)} />}
    </>
  );
}
