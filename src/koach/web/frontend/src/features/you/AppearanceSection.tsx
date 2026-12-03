import { Segmented, card, sectionTitle } from "@/ui";
import { type ThemeChoice, useTheme } from "@/ui/theme";

// Light or dark follows the phone unless the person picks one here. The choice
// is this device's, like the phone's own setting, so it is not sent to Koach.
export function AppearanceSection() {
  const [theme, setTheme] = useTheme();
  return (
    <section aria-labelledby="appearance-title" className={`space-y-3 ${card}`}>
      <h2 id="appearance-title" className={sectionTitle}>
        Appearance
      </h2>
      <Segmented<ThemeChoice>
        legend="Theme"
        value={theme}
        onChange={setTheme}
        columns={3}
        options={[
          ["system", "System"],
          ["light", "Light"],
          ["dark", "Dark"],
        ]}
      />
      <p className="text-xs text-muted">System follows your phone's light and dark setting.</p>
    </section>
  );
}
