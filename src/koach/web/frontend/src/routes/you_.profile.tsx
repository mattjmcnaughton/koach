import { ProfileSection } from "@/features/you/ProfileSection";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { CalorieSection, calorieTargetKey } from "@/features/you/calories/CalorieSection";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { createFileRoute, useLocation } from "@tanstack/react-router";
import { useEffect, useRef } from "react";

// You › Profile and calories (audit 18): the profile form, whose one Save also
// keeps the calorie estimate's inputs, then the estimate itself. You's Calories
// row opens this screen at #calories.
export const Route = createFileRoute("/you_/profile")({
  component: ProfileScreen,
});

function ProfileScreen() {
  useCaloriesInView();
  return (
    <div className="space-y-4 [container-type:inline-size]">
      <SubScreenHeader title="Profile and calories" />
      {/* The profile and the calorie estimate side by side when wide (redesign 25). */}
      <div className="space-y-4 wider:grid wider:grid-cols-2 wider:items-start wider:gap-6 wider:space-y-0">
        <ProfileSection />
        <CalorieSection />
      </div>
    </div>
  );
}

/**
 * The router scrolls to #calories on its first render; when the profile form
 * loads after that, it grows above the estimate, so scroll again once both are in.
 */
function useCaloriesInView() {
  const { hash } = useLocation();
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const target = useQuery({
    queryKey: calorieTargetKey,
    queryFn: () => apiFetch("/api/calorie-target"),
  });
  const done = useRef(false);
  const ready = !!profile.data && !!target.data;
  useEffect(() => {
    if (hash !== "calories" || !ready || done.current) return;
    done.current = true;
    document.getElementById("calories")?.scrollIntoView({ block: "nearest" });
  }, [hash, ready]);
}
