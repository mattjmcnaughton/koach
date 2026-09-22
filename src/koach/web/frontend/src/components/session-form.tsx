import type { ActivityType } from "../lib/templates";
import { type PerformanceDraft, emptyPerformance } from "./performance-draft";

export const activityTypes: ActivityType[] = ["strength", "run", "ride", "ruck", "walk", "other"];

export function performanceAfterTypeChange(
  current: ActivityType,
  next: ActivityType,
  performance: PerformanceDraft,
): PerformanceDraft {
  return (current === "strength") === (next === "strength") ? performance : emptyPerformance();
}

export function ActivityIdentityFields({
  name,
  activityType,
  nameLabel = "Activity name",
  typeLabel = "Activity type",
  onName,
  onType,
}: {
  name: string;
  activityType: ActivityType;
  nameLabel?: string;
  typeLabel?: string;
  onName: (name: string) => void;
  onType: (activityType: ActivityType) => void;
}) {
  return (
    <>
      <label>
        {nameLabel}
        <input
          required
          maxLength={120}
          value={name}
          onChange={(event) => onName(event.target.value)}
        />
      </label>
      <label>
        {typeLabel}
        <select
          value={activityType}
          onChange={(event) => onType(event.target.value as ActivityType)}
        >
          {activityTypes.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}

export function PerformedDateField({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label>
      Performed date
      <input
        required
        type="date"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}

export function SessionNoteField({
  value,
  onChange,
  label = "Note (optional)",
}: {
  value: string;
  onChange: (value: string) => void;
  label?: string;
}) {
  return (
    <label className="record-note">
      {label}
      <textarea maxLength={2000} value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

export function SessionFormActions({
  pending,
  disabled = false,
  saveLabel,
  cancelLabel,
  onCancel,
}: {
  pending: boolean;
  disabled?: boolean;
  saveLabel: string;
  cancelLabel: string;
  onCancel: () => void;
}) {
  return (
    <div className="inline-actions record-actions">
      <button className="primary-button" type="submit" disabled={pending || disabled}>
        {pending ? "Saving…" : saveLabel}
      </button>
      <button className="quiet-button" type="button" onClick={onCancel}>
        {cancelLabel}
      </button>
    </div>
  );
}
