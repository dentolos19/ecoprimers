export function humanizeMonthYear(value: string) {
  const [year, month] = value.split("-").map(Number);
  const date = new Date(year, month - 1);
  return date.toLocaleString("default", { month: "long", year: "numeric" });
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

/** Colors charts for the current theme. Chart.js draws on a canvas, so CSS does not reach its text. */
export function styleCharts() {
  const styles = getComputedStyle(document.documentElement);
  Chart.defaults.color = styles.getPropertyValue("--bs-body-color");
  Chart.defaults.scale.grid.color = styles.getPropertyValue("--bs-border-color");
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) Chart.defaults.animation = false;
}
