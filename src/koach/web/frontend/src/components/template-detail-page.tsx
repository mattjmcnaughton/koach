import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { apiFetch } from "../lib/api";
import type { StrengthPrescription, WorkoutTemplate } from "../lib/templates";
import { templateKeys, templateQueryOptions } from "../lib/templates";
import { TemplateEditor } from "./template-editor";
import { templateSummary } from "./template-list-page";

export function TemplateDetailPage({ templateId }: { templateId: string }) {
  const queryClient = useQueryClient();
  const template = useQuery(templateQueryOptions(templateId));
  const [editing, setEditing] = useState(false);
  const archive = useMutation({
    mutationFn: () =>
      apiFetch<WorkoutTemplate>(`/api/v1/templates/${templateId}/archive`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: templateKeys.all }),
  });
  if (template.isPending) return <main className="journal-page">Loading template…</main>;
  if (template.error)
    return (
      <main className="journal-page">
        <p className="form-error" role="alert">
          {template.error.message}
        </p>
      </main>
    );
  return (
    <main className="journal-page">
      <div className="season-ledger">
        <Link className="text-link back-link" to="/templates">
          All templates
        </Link>
        {editing ? (
          <TemplateEditor
            template={template.data}
            onCancel={() => setEditing(false)}
            onSaved={async () => {
              setEditing(false);
              await queryClient.invalidateQueries({ queryKey: templateKeys.all });
            }}
          />
        ) : (
          <>
            <section className="season-intro">
              <p className="season-status">
                {template.data.archived_at ? "Archived" : template.data.activity_type}
              </p>
              <h1>{template.data.name}</h1>
              <p className="lede">{templateSummary(template.data)}</p>
              {!template.data.archived_at ? (
                <div className="inline-actions">
                  <button className="quiet-button" type="button" onClick={() => setEditing(true)}>
                    Edit template
                  </button>
                  <button
                    className="quiet-button danger-button"
                    type="button"
                    disabled={archive.isPending}
                    onClick={() => archive.mutate()}
                  >
                    Archive template
                  </button>
                </div>
              ) : null}
              {archive.error ? (
                <p className="form-error" role="alert">
                  {archive.error.message}
                </p>
              ) : null}
            </section>
            <PrescriptionView template={template.data} />
          </>
        )}
      </div>
    </main>
  );
}

function PrescriptionView({ template }: { template: WorkoutTemplate }) {
  if (template.activity_type !== "strength") return null;
  return (
    <section className="season-section">
      <h2>Exercises and sets</h2>
      <ol className="exercise-summary">
        {(template.prescription as StrengthPrescription).exercises.map((exercise) => (
          <li key={exercise.name}>
            <strong>{exercise.name}</strong>
            <span>
              {exercise.sets.length} set{exercise.sets.length === 1 ? "" : "s"}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
