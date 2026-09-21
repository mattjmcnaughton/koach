import { createFileRoute } from "@tanstack/react-router";
import { TemplateDetailPage } from "../components/template-pages";

export const Route = createFileRoute("/templates/$templateId")({ component: TemplateDetailRoute });

function TemplateDetailRoute() {
  const { templateId } = Route.useParams();
  return <TemplateDetailPage templateId={templateId} />;
}
