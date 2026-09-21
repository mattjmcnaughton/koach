import { createFileRoute } from "@tanstack/react-router";
import { TemplateNewPage } from "../components/template-pages";

export const Route = createFileRoute("/templates/new")({ component: TemplateNewPage });
