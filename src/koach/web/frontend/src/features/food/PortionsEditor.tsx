import { inputClass } from "./FoodDialog";
import { FOOD_LABELS, NUTRIENTS } from "./food";
import { type PortionDraft, emptyPortion, stillEstimated } from "./portions";

type Props = {
  portions: PortionDraft[];
  onChange: (portions: PortionDraft[]) => void;
};

// Each portion's food, amount in words, eight nutrients and food labels (FOOD-2),
// editable by hand. A value saved as an estimate shows ≈ until the person changes it.
export function PortionsEditor({ portions, onChange }: Props) {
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
                        ? "bg-pine text-white"
                        : "bg-card text-muted [@media(hover:hover)]:hover:text-ink"
                    }`}
                  >
                    {label}
                  </button>
                );
              })}
            </fieldset>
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
