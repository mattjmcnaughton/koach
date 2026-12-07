import { reportsQuery } from "@/features/report/ReportButton";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { FailureNote, card, failureText } from "@/ui";
import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";

// You › Reports (issue #34, ADR 0022): the notes the person filed with Report,
// newest first. Only they see them.
export const Route = createFileRoute("/you_/reports")({
  component: Screen,
});

const when = (iso: string) =>
  new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });

function Screen() {
  const reports = useQuery(reportsQuery);
  return (
    <div className="space-y-4">
      <SubScreenHeader title="Reports" />
      <p className="text-sm text-muted">
        Notes you filed with the Report button or Ctrl . (⌘ . on a Mac). Only you see them.
      </p>
      {reports.error && <FailureNote>{failureText(reports.error)}</FailureNote>}
      {reports.data && (
        <section aria-label="Your reports" className={`${card} p-2`}>
          {reports.data.reports.length === 0 ? (
            <p className="px-2 py-2.5 text-sm text-muted">No reports yet.</p>
          ) : (
            <ul className="divide-y divide-line">
              {reports.data.reports.map((report) => (
                <li key={report.id} className="px-2 py-2.5">
                  <p className="text-sm">{report.note}</p>
                  <p className="text-xs text-muted">
                    {report.screen} · <span className="font-mono">{report.route}</span> ·{" "}
                    {when(report.created_at)}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
