import { LogScreen } from "@/features/week/LogScreen";
import { createFileRoute } from "@tanstack/react-router";

// Every day, newest first (mock 3, audit A11), under Week so the Week tab stays current.
export const Route = createFileRoute("/week_/log")({ component: LogScreen });
