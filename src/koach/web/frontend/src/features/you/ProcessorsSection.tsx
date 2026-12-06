// Where personal data goes (PRIV-3): the named processors, and nowhere else.
export const processors: { name: string; what: string }[] = [
  { name: "Amp", what: "Hosts Koach on its Box." },
  { name: "Neon", what: "Holds the database." },
  {
    name: "OpenRouter",
    what: "Passes what the agent needs for your request to the model provider it routes to.",
  },
  { name: "Logfire", what: "Keeps model traces, without your messages or photos." },
  // Not health data, but personal: listed anyway (R4 TDD 6.3, ADR 0013).
  { name: "Open-Meteo", what: "Your home city only, for forecasts." },
  // Only what the person files with Report (ADR 0021).
  {
    name: "GitHub",
    what: "A report you file, as a public issue: its note, screen and route only.",
  },
  {
    name: "External agents you connect",
    what: "Everything an agent reads goes to that agent's provider.",
  },
];

export function ProcessorsSection() {
  return (
    <section aria-labelledby="processors-title" className="rounded-3xl bg-card p-4 shadow-soft">
      <h2 id="processors-title" className="sr-only">
        Where your data goes
      </h2>
      <p className="mt-1 text-sm text-muted">Only to these services:</p>
      <dl className="mt-2 space-y-2 text-sm">
        {processors.map((processor) => (
          <div key={processor.name}>
            <dt className="font-semibold">{processor.name}</dt>
            <dd className="text-muted">{processor.what}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
