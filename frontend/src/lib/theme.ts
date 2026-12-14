/** Light / dark / system theme, persisted in localStorage (class strategy). */
export type ThemePreference = "light" | "dark" | "system";

const THEME_KEY = "hiwar_theme";
const media = (): MediaQueryList => window.matchMedia("(prefers-color-scheme: dark)");

export function getThemePreference(): ThemePreference {
  const value = localStorage.getItem(THEME_KEY);
  return value === "light" || value === "dark" ? value : "system";
}

export function applyTheme(preference: ThemePreference = getThemePreference()): void {
  const dark = preference === "dark" || (preference === "system" && media().matches);
  document.documentElement.classList.toggle("dark", dark);
}

export function setThemePreference(preference: ThemePreference): void {
  if (preference === "system") localStorage.removeItem(THEME_KEY);
  else localStorage.setItem(THEME_KEY, preference);
  applyTheme(preference);
}

/** Apply now and follow OS changes while the preference is "system". */
export function initTheme(): void {
  applyTheme();
  media().addEventListener("change", () => {
    if (getThemePreference() === "system") applyTheme("system");
  });
}
