import { ConfirmSheet, type Preview } from "@/components/ConfirmSheet";
import {
  FailureNote,
  Field,
  FoodDialog,
  inputClass,
  primaryButton,
} from "@/features/food/FoodDialog";
import { todayIn } from "@/features/log/measurements";
import { addDays, weekStart } from "@/features/week/dates";
import { apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { type Program, programLine, slotsByWeek, startConfirmation, workouts } from "./programs";

// Programs (PROP-1), opened from Week's Training setup: the list, then one
// program's weeks and its start. Starting is the person's own multi-item change
// (PROP-9): the confirmation lists every workout it plans and every slot it
// leaves out, and Confirm plans exactly what it listed.
export function ProgramsSheet({ onClose }: { onClose: () => void }) {
  const programs = useQuery({ queryKey: ["programs"], queryFn: () => apiFetch("/api/programs") });
  const [open, setOpen] = useState<Program | null>(null);
  if (open) {
    return <ProgramSheet program={open} onBack={() => setOpen(null)} onStarted={onClose} />;
  }
  return (
    <FoodDialog
      title="Programs"
      busy={false}
      onClose={onClose}
      onSubmit={onClose}
      submitLabel="Done"
      closeOnly
    >
      {programs.isError ? (
        <FailureNote>Koach couldn't load your programs. Close and open this again.</FailureNote>
      ) : !programs.data ? (
        <p className="text-sm text-muted">Loading your programs…</p>
      ) : programs.data.programs.length === 0 ? (
        <p className="text-sm text-muted">
          No programs yet. Ask Koach for one, such as "make me a 4-week program, twice a week".
        </p>
      ) : (
        <ul aria-label="Programs" className="-mx-2 divide-y divide-line">
          {programs.data.programs.map((p) => (
            <li key={p.id}>
              <button
                type="button"
                onClick={() => setOpen(p)}
                className="min-h-11 w-full rounded-xl px-2 py-2 text-left [@media(hover:hover)]:hover:bg-cream"
              >
                <span className="block font-display text-base font-semibold">{p.name}</span>
                <span className="block text-xs text-muted">{programLine(p)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </FoodDialog>
  );
}

function readStart(programId: string, startsOn: string): Promise<Preview> {
  return apiFetch("/api/programs/{program_id}/start-preview", {
    params: { program_id: programId },
    query: { starts_on: startsOn },
  }).then(startConfirmation);
}

function ProgramSheet({
  program,
  onBack,
  onStarted,
}: {
  program: Program;
  onBack: () => void;
  onStarted: () => void;
}) {
  const queryClient = useQueryClient();
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const today = profile.data ? todayIn(profile.data.time_zone) : null;
  const [chosen, setChosen] = useState<string | null>(null);
  // Next Monday, as week 1 is a Monday-to-Sunday week (Q10 default, awaiting Matt).
  const startsOn = chosen ?? (today ? addDays(weekStart(today), 7) : "");
  // One run ID per start date, so a retry after a lost answer starts once, and
  // another date is another run.
  const runIds = useRef(new Map<string, string>());
  const runId = (on: string) => {
    if (!runIds.current.has(on)) runIds.current.set(on, crypto.randomUUID());
    return runIds.current.get(on) as string;
  };
  const [listed, setListed] = useState<Preview | null>(null);
  const started = useRef(false);
  const preview = useMutation({
    mutationFn: () => readStart(program.id, startsOn),
    onSuccess: setListed,
  });

  if (listed) {
    return (
      <ConfirmSheet
        title={`Start ${program.name}`}
        note="Adds these as ordinary planned workouts, each marked with the program and week."
        counted={(n) => `${workouts(n)} to plan`}
        preview={listed}
        reload={() => readStart(program.id, startsOn)}
        confirm={async (basis) => {
          await apiFetch("/api/program-runs", {
            method: "post",
            body: {
              id: runId(startsOn),
              program_id: program.id,
              starts_on: startsOn,
              slots: basis,
            },
          });
          await queryClient.invalidateQueries({ queryKey: ["entries"] });
          started.current = true;
        }}
        onClose={() => (started.current ? onStarted() : setListed(null))}
      />
    );
  }
  return (
    <FoodDialog
      title={program.name}
      busy={preview.isPending}
      onClose={onBack}
      onSubmit={onBack}
      submitLabel="Back"
      closeOnly
    >
      <p className="text-sm text-muted">{programLine(program)}</p>
      <div className="space-y-2 rounded-2xl bg-cream p-3">
        <Field id="program-starts-on" label="Start on">
          <input
            id="program-starts-on"
            type="date"
            required
            className={inputClass}
            value={startsOn}
            onChange={(e) => setChosen(e.target.value)}
          />
        </Field>
        <p className="text-xs text-muted">
          You'll see every workout it adds before anything changes.
        </p>
        <button
          type="button"
          disabled={!startsOn || preview.isPending}
          onClick={() => preview.mutate()}
          className={`${primaryButton} w-full`}
        >
          Start…
        </button>
        {preview.isError && (
          <FailureNote>Koach couldn't list what this start plans. Try again.</FailureNote>
        )}
      </div>
      <ol aria-label="Weeks" className="grid gap-2 sm:grid-cols-2">
        {slotsByWeek(program).map(({ week, slots }) => (
          <li key={week} className="rounded-2xl border border-line px-3 py-2">
            <p className="text-xs font-semibold text-muted">Week {week}</p>
            {slots.length === 0 ? (
              <p className="text-sm text-faint">No workouts</p>
            ) : (
              <ul className="text-sm">
                {slots.map((line, i) => (
                  // biome-ignore lint/suspicious/noArrayIndexKey: the list is only read
                  <li key={i}>{line}</li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </FoodDialog>
  );
}
