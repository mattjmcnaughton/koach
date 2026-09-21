import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import type { OtherPrescription, StrengthPrescription, WorkoutTemplate } from "../lib/templates";
import { templatesQueryOptions } from "../lib/templates";

export function templateSummary(template: WorkoutTemplate): string {
  if (template.activity_type === "strength") {
    const count = (template.prescription as StrengthPrescription).exercises.length;
    return `${count} exercise${count === 1 ? "" : "s"}`;
  }
  const prescription = template.prescription as OtherPrescription;
  const parts = [
    prescription.duration_minutes ? `${prescription.duration_minutes} min` : "",
    prescription.distance ? `${prescription.distance.value} ${prescription.distance.unit}` : "",
  ].filter(Boolean);
  return parts.join(" · ") || "Targets set during planning";
}

export function TemplatesPage() {
  const [includeArchived, setIncludeArchived] = useState(false);
  const templates = useQuery(templatesQueryOptions(includeArchived));
  return (
    <main className="journal-page">
      <div className="season-ledger">
        <section className="template-heading">
          <div>
            <p className="date-line">Workout library</p>
            <h1>Templates</h1>
            <p className="lede">
              Keep the prescriptions you return to, ordered exactly as you train them.
            </p>
          </div>
          <Link className="primary-button" to="/templates/new">
            New template
          </Link>
        </section>
        <label className="archive-filter">
          <input
            type="checkbox"
            checked={includeArchived}
            onChange={(event) => setIncludeArchived(event.target.checked)}
          />
          Include archived templates
        </label>
        {templates.isPending ? <p>Loading templates…</p> : null}
        {templates.error ? (
          <p className="form-error" role="alert">
            {templates.error.message}
          </p>
        ) : null}
        {templates.data?.length ? (
          <ul className="template-list">
            {templates.data.map((template) => (
              <li key={template.id}>
                <div>
                  <Link to="/templates/$templateId" params={{ templateId: template.id }}>
                    {template.name}
                  </Link>
                  <span>{templateSummary(template)}</span>
                </div>
                {template.archived_at ? (
                  <span className="archive-mark">Archived</span>
                ) : (
                  <span>{template.activity_type}</span>
                )}
              </li>
            ))}
          </ul>
        ) : templates.data ? (
          <p className="empty-note">No templates yet. Save a workout you want to repeat.</p>
        ) : null}
      </div>
    </main>
  );
}
