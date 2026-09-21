export interface SeasonFormValue {
  name: string;
  starts_on: string;
  ends_on: string;
}

export function seasonRequest(value: SeasonFormValue) {
  return {
    name: value.name,
    starts_on: value.starts_on,
    ends_on: value.ends_on || null,
  };
}

export interface GoalFormValue {
  description: string;
  strategy: string;
}

export function SeasonFields({
  value,
  nameId,
  onChange,
}: {
  value: SeasonFormValue;
  nameId: string;
  onChange: (value: SeasonFormValue) => void;
}) {
  return (
    <>
      <label htmlFor={nameId}>Season name</label>
      <input
        id={nameId}
        maxLength={120}
        value={value.name}
        onChange={(event) => onChange({ ...value, name: event.target.value })}
        required
      />
      <div className="date-fields">
        <label>
          Start date
          <input
            type="date"
            value={value.starts_on}
            onChange={(event) => onChange({ ...value, starts_on: event.target.value })}
            required
          />
        </label>
        <label>
          End date (optional)
          <input
            type="date"
            value={value.ends_on}
            onChange={(event) => onChange({ ...value, ends_on: event.target.value })}
          />
        </label>
      </div>
    </>
  );
}

export function GoalFields({
  value,
  idPrefix,
  onChange,
}: {
  value: GoalFormValue;
  idPrefix: string;
  onChange: (value: GoalFormValue) => void;
}) {
  const descriptionId = `${idPrefix}-description`;
  const strategyId = `${idPrefix}-strategy`;
  return (
    <>
      <label htmlFor={descriptionId}>Goal</label>
      <input
        id={descriptionId}
        maxLength={500}
        value={value.description}
        onChange={(event) => onChange({ ...value, description: event.target.value })}
        required
      />
      <label htmlFor={strategyId}>Strategy (optional)</label>
      <textarea
        id={strategyId}
        maxLength={2000}
        value={value.strategy}
        onChange={(event) => onChange({ ...value, strategy: event.target.value })}
      />
    </>
  );
}
