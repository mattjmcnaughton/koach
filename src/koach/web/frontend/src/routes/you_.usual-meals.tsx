import { UsualMealOffersCard } from "@/features/food/UsualMealOffersCard";
import { UsualMealsSection } from "@/features/food/UsualMealsSection";
import { SubScreenHeader } from "@/features/you/SubScreenHeader";
import { createFileRoute } from "@tanstack/react-router";

// You › Usual meals, its own screen from You's row (audit 18).
export const Route = createFileRoute("/you_/usual-meals")({
  component: Screen,
});

function Screen() {
  return (
    <div className="space-y-4">
      <SubScreenHeader title="Usual meals" />
      <UsualMealsSection />
      <UsualMealOffersCard />
    </div>
  );
}
