import { createFileRoute } from "@tanstack/react-router";
import { TemplatesPage } from "../components/template-pages";

export const Route = createFileRoute("/templates/")({ component: TemplatesPage });
