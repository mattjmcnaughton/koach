import { Sheet } from "@/features/season/ui";
import { ApiError } from "@/lib/api";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

/** A PROP-9 preview (TDD R2 5.7): the lines the sheet lists, their count, and the IDs to send back. */
export type Preview = { lines: string[]; count: number; basis: string[] };

/**
 * The confirmation sheet: the person's own change that touches several things
 * (PROP-9, design.md). Its title names the change, one line says what it
 * means, then every line, the count, Cancel and Confirm. Confirm sends the
 * basis it listed; when that changed since (`409 changed_since_listed`),
 * nothing changed, so the sheet reads the preview again, lists the new lines
 * and says so, and the next Confirm sends the new basis. Cancel changes nothing.
 */
export function ConfirmSheet({
  title,
  note,
  counted,
  preview: first,
  reload,
  confirm,
  onClose,
}: {
  title: string;
  note: string;
  /** The count in words: "2 plan items". */
  counted: (count: number) => string;
  preview: Preview;
  reload: () => Promise<Preview>;
  confirm: (basis: string[]) => Promise<unknown>;
  onClose: () => void;
}) {
  const [preview, setPreview] = useState(first);
  const save = useMutation({
    mutationFn: async () => {
      try {
        await confirm(preview.basis);
      } catch (error) {
        if (error instanceof ApiError && error.code === "changed_since_listed") {
          setPreview(await reload());
        }
        throw error;
      }
    },
    onSuccess: onClose,
  });
  return (
    <Sheet
      title={title}
      busy={save.isPending}
      error={save.error}
      submitLabel="Confirm"
      onSubmit={() => save.mutate()}
      onClose={onClose}
    >
      <p className="text-sm text-muted">{note}</p>
      <ul aria-label="What will change" className="divide-y divide-line rounded-2xl bg-cream">
        {preview.lines.map((line, i) => (
          // Lines can repeat, such as two workouts of one name.
          // biome-ignore lint/suspicious/noArrayIndexKey: the list is only read
          <li key={i} className="flex min-h-11 items-center px-3 py-2 text-sm">
            {line}
          </li>
        ))}
      </ul>
      <p className="px-1 text-xs font-semibold text-muted">{counted(preview.count)}</p>
    </Sheet>
  );
}
