import { LinkRow, summaryOf } from "./LinkRow";
import { useModelKey } from "./modelKey";

/** You's row for the model key; the key screen itself is /you/model-key. */
export function ModelKeyRow() {
  const key = useModelKey();
  const summary = summaryOf(key, () =>
    key.data?.source === "provisioned"
      ? `Provided by Koach, ending in ${key.data.hint}`
      : key.data?.source === "own"
        ? `Your own, ending in ${key.data.hint}`
        : "Not added yet",
  );
  return <LinkRow to="/you/model-key" title="Model key" summary={summary} />;
}
