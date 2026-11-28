// What stays on every screen: quick-add chips and the "Tell Koach" bar.
import { conversePhoto } from "./agent";
import { PhotoButton } from "./agentView";
import { useApp } from "./context";
import { isOffDay, uid } from "./domain";
import { Icon } from "./ui";

const nowTime = () => new Date().toTimeString().slice(0, 5);

interface Chip {
  id: string;
  label: string;
  icon: "drink" | "meal" | "reflection" | "measurement";
  run: () => void;
}

/** One-tap adds that follow the day: steps throughout, breakfast and a weigh-in in the morning, a reflection in the evening. */
function useQuickChips(): Chip[] {
  const { state, today, dispatch, open, toast } = useApp();
  const hour = new Date().getHours();
  const todays = state.entries.filter((e) => e.date === today);
  const add = (entry: Parameters<typeof dispatch>[0] & { type: "saveEntry" }, message: string) => {
    const id = uid("e");
    dispatch({ ...entry, id });
    toast({ message, action: { label: "Edit", run: () => open({ kind: "entry", date: today, entryId: id }) } });
  };
  // Steps are a day's total: the chip updates today's entry once there is one.
  const steps = todays.find((e): e is Extract<typeof e, { kind: "measurement" }> => e.kind === "measurement" && e.name === "steps");
  const chips: Chip[] = [
    {
      id: "steps",
      label: steps ? `Steps · ${steps.value.toLocaleString()}` : "Add steps",
      icon: "measurement",
      run: () => open(steps ? { kind: "entry", date: today, entryId: steps.id } : { kind: "entry", date: today, entryKind: "measurement", measurement: "steps" }),
    },
  ];
  const breakfast = state.usualMeals.find((m) => m.aliases.some((a) => a.includes("breakfast")));
  const hadBreakfast = todays.some((e) => e.kind === "meal" && (e.time ?? "99") < "11:00");
  if (breakfast && hour >= 5 && hour < 11 && !hadBreakfast)
    chips.push({
      id: "breakfast",
      label: `Usual ${breakfast.aliases[0] ?? breakfast.name.toLowerCase()}`,
      icon: "meal",
      run: () =>
        add(
          { type: "saveEntry", entry: { kind: "meal", date: today, time: nowTime(), source: "you", description: breakfast.name, portions: structuredClone(breakfast.portions), usualMealId: breakfast.id } },
          `${breakfast.name} logged`,
        ),
    });
  // Koach asks for nothing on an off day, paused days included.
  const offDay = isOffDay(state, today);
  const weighedIn = todays.some((e) => e.kind === "measurement" && e.name === "weight");
  if (hour >= 5 && hour < 11 && !weighedIn && !offDay)
    chips.push({ id: "weigh", label: "Weigh in", icon: "measurement", run: () => open({ kind: "entry", date: today, entryKind: "measurement" }) });
  if (hour >= 18 && !offDay && !todays.some((e) => e.kind === "reflection"))
    chips.push({ id: "reflect", label: "How was today?", icon: "reflection", run: () => open({ kind: "entry", date: today, entryKind: "reflection" }) });
  return chips;
}

export function QuickChips() {
  const chips = useQuickChips();
  return (
    <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-2" role="group" aria-label="Quick add">
      {chips.map((c) => (
        <button key={c.id} type="button" onClick={c.run} className="tap-44 inline-flex min-h-9 shrink-0 items-center gap-1.5 rounded-full border border-line-strong bg-card px-3 text-xs font-semibold text-ink hover:bg-cream">
          <Icon name={c.icon} className="size-3.5 text-pine" />
          {c.label}
        </button>
      ))}
    </div>
  );
}

/** Opens the conversation, ready to type or dictate; the camera adds a meal photo. */
export function TellKoachBar() {
  const { state, today, dispatch, open } = useApp();
  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        onClick={() => open({ kind: "conversation", compose: true })}
        className="flex min-h-11 min-w-0 flex-1 items-center gap-2 rounded-2xl border border-edge bg-card px-3 text-left text-base text-faint hover:border-pine"
      >
        <Icon name="spark" className="size-4 shrink-0 text-plum" />
        <span className="truncate">Tell Koach…</span>
      </button>
      <PhotoButton
        primary
        onPhoto={() => {
          conversePhoto(state, today, dispatch);
          open({ kind: "conversation" });
        }}
      />
    </div>
  );
}
