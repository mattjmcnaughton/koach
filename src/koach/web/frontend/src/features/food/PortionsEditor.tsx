import { Icon, inputClass } from "@/ui";
import { useState } from "react";
import { FOOD_LABELS, NUTRIENTS, type Nutrient } from "./food";
import { type PortionDraft, emptyPortion, stillEstimated } from "./portions";

type Props = {
  portions: PortionDraft[];
  onChange: (portions: PortionDraft[]) => void;
};

// Each portion's food, amount in words, eight nutrients and food labels (FOOD-2),
// editable by hand. A value saved as an estimate shows ≈ until the person changes
// it. A saved portion folds its nutrients and labels under one summary line,
// "430 kcal · 28 g protein" (mock 2); a new one opens with them.
export function PortionsEditor({ portions, onChange }: Props) {
  const [folded, setFolded] = useState(
    () => new Set(portions.filter((d) => d.saved).map((d) => d.id)),
  );
  const update = (id: string, change: (draft: PortionDraft) => PortionDraft) =>
    onChange(portions.map((draft) => (draft.id === id ? change(draft) : draft)));
  return (
    <div className="space-y-2">
      {portions.map((draft, index) => {
        const name = draft.food.trim() || `portion ${index + 1}`;
        return (
          <fieldset key={draft.id} className="space-y-2 rounded-2xl bg-cream p-3">
            <legend className="sr-only">{`Portion ${index + 1}`}</legend>
            <div className="flex gap-2">
              <div className="min-w-0 flex-1">
                <input
                  aria-label={`Food of portion ${index + 1}`}
                  placeholder="Food"
                  value={draft.food}
                  onChange={(event) =>
                    update(draft.id, (d) => ({ ...d, food: event.target.value }))
                  }
                  className={`${inputClass} font-semibold`}
                />
              </div>
              <button
                type="button"
                aria-label={`Remove ${name}`}
                onClick={() => onChange(portions.filter((d) => d.id !== draft.id))}
                className="inline-flex size-11 shrink-0 items-center justify-center rounded-full text-muted transition-colors [@media(hover:hover)]:hover:bg-line"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true" className="size-4" fill="none">
                  <path
                    d="M6 6l12 12M18 6 6 18"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                  />
                </svg>
              </button>
            </div>
            <input
              aria-label={`Amount of ${name}`}
              placeholder={stillEstimated(draft, "amount") ? "≈ Amount" : "Amount"}
              value={draft.amount}
              onChange={(event) => update(draft.id, (d) => ({ ...d, amount: event.target.value }))}
              className={inputClass}
            />
            <button
              type="button"
              aria-expanded={!folded.has(draft.id)}
              onClick={() => {
                const next = new Set(folded);
                if (!next.delete(draft.id)) next.add(draft.id);
                setFolded(next);
              }}
              className="flex min-h-9 w-full items-center gap-2 text-left text-xs text-muted"
            >
              <span className="min-w-0 flex-1 truncate">
                <span className="sr-only">{`Nutrition and labels for ${name}: `}</span>
                {[summary(draft, "calories", "kcal"), summary(draft, "protein", "g protein")]
                  .filter(Boolean)
                  .join(" · ") || "Nutrition and labels"}
              </span>
              <Icon
                name="right"
                className={`size-4 transition-transform ${folded.has(draft.id) ? "" : "rotate-90"}`}
              />
            </button>
            {!folded.has(draft.id) && (
              <>
                <div className="grid grid-cols-4 gap-2">
                  {NUTRIENTS.map(({ id, label, unit, short }) => (
                    <label key={id} className="block min-w-0">
                      <span className="mb-0.5 block truncate text-2xs font-semibold text-muted">
                        {stillEstimated(draft, id) && <span className="text-plum">≈ </span>}
                        {short ?? label}
                        {unit === "kcal" ? "" : ` (${unit})`}
                      </span>
                      <input
                        inputMode="decimal"
                        autoComplete="off"
                        placeholder="—"
                        aria-label={`${label} in ${name}`}
                        value={draft.nutrition[id]}
                        onChange={(event) =>
                          update(draft.id, (d) => ({
                            ...d,
                            nutrition: { ...d.nutrition, [id]: event.target.value },
                          }))
                        }
                        className={`${inputClass} px-2 tabular-nums`}
                      />
                    </label>
                  ))}
                </div>
                <fieldset className="flex flex-wrap gap-1.5">
                  <legend className="sr-only">{`Food labels for ${name}`}</legend>
                  {FOOD_LABELS.map(({ id, label }) => {
                    const on = draft.labels.includes(id);
                    return (
                      <button
                        key={id}
                        type="button"
                        aria-pressed={on}
                        onClick={() =>
                          update(draft.id, (d) => ({
                            ...d,
                            labels: on ? d.labels.filter((l) => l !== id) : [...d.labels, id],
                          }))
                        }
                        className={`min-h-11 rounded-full px-3 text-xs font-semibold transition-colors ${
                          on
                            ? "bg-pine text-on-pine"
                            : "bg-card text-muted [@media(hover:hover)]:hover:text-ink"
                        }`}
                      >
                        {label}
                      </button>
                    );
                  })}
                </fieldset>
              </>
            )}
          </fieldset>
        );
      })}
      <button
        type="button"
        onClick={() => onChange([...portions, emptyPortion()])}
        className="-ml-2 inline-flex min-h-11 items-center gap-1.5 rounded-2xl px-2 text-sm font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true" className="size-4" fill="none">
          <path d="M12 5v14M5 12h14" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        </svg>
        Add portion
      </button>
    </div>
  );
}

/** One figure of a folded portion: "≈ 430 kcal", as the log reads it; null when unknown. */
function summary(draft: PortionDraft, id: Nutrient, unit: string): string | null {
  const value = draft.nutrition[id].trim();
  if (!value || !Number.isFinite(Number(value))) return value ? `${value} ${unit}` : null;
  const shown = Number(value).toLocaleString("en-US", { maximumFractionDigits: 1 });
  return `${stillEstimated(draft, id) ? "≈ " : ""}${shown} ${unit}`;
}
