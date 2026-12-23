/** Names a month such as `2026-12` as `Dec`, or as `December 2026` in full. */
export function formatMonth(value: string, full = false) {
  const [year, month] = value.split("-").map(Number);
  const options: Intl.DateTimeFormatOptions = full ? { month: "long", year: "numeric" } : { month: "short" };
  return new Date(year, month - 1).toLocaleString(undefined, options);
}

/** Returns the message a failed API response carries, or a general one. */
export async function errorMessage(response: Response, fallback: string): Promise<string> {
  try {
    const data: unknown = await response.json();
    if (typeof data === "object" && data !== null && "error" in data && typeof data.error === "string")
      return data.error;
  } catch {
    // The body is not JSON, for example when a proxy answered.
  }
  return fallback;
}

/** Reads a color or other value from the current theme. */
export function themeValue(name: string) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

/** Styles charts for the current theme. Chart.js draws on a canvas, so CSS does not reach it. */
export function styleCharts() {
  const { defaults } = Chart;
  defaults.color = themeValue("--muted");
  defaults.font.family = themeValue("--font-body");
  defaults.font.size = 13;
  defaults.maintainAspectRatio = false;
  defaults.interaction.mode = "index";
  defaults.interaction.intersect = false;
  defaults.scale.grid.color = themeValue("--line");
  defaults.scales.category.grid = { ...defaults.scales.category.grid, display: false };
  defaults.elements.line.borderWidth = 2;
  defaults.elements.point.radius = 0;
  defaults.elements.point.hoverRadius = 5;
  defaults.elements.bar.borderRadius = 4;
  defaults.plugins.legend.display = false;
  defaults.plugins.tooltip.boxPadding = 6;
  defaults.plugins.tooltip.padding = 10;
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) defaults.animation = false;
}

/** Draws again when the system switches between light and dark, since a canvas keeps its old colors. */
export function drawForTheme(draw: () => void) {
  draw();
  new MutationObserver(draw).observe(document.documentElement, { attributeFilter: ["data-bs-theme"] });
}
