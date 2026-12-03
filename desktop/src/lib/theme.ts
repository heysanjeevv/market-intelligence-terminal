// Light / dark theme, shared by the ticker and popup windows through localStorage.
export type Theme = "dark" | "light";
const KEY = "mit.theme";

export function getTheme(): Theme {
  const t = localStorage.getItem(KEY);
  if (t === "dark" || t === "light") return t;
  return window.matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

export function applyTheme(t: Theme = getTheme()) {
  document.documentElement.dataset.theme = t;
  window.dispatchEvent(new CustomEvent("mit-theme", { detail: t }));
}

export function setTheme(t: Theme) {
  localStorage.setItem(KEY, t);
  applyTheme(t);
}

/** Apply now, and follow changes made in other windows (storage event) and system changes. */
export function initTheme() {
  applyTheme();
  window.addEventListener("storage", (e) => { if (e.key === KEY) applyTheme(); });
  window.matchMedia?.("(prefers-color-scheme: light)").addEventListener?.("change", () => { if (!localStorage.getItem(KEY)) applyTheme(); });
}

export function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}
