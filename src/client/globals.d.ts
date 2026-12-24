import type { Modal, Tooltip } from "bootstrap";
import type { Chart as ChartClass } from "chart.js";

declare global {
  const bootstrap: { Modal: typeof Modal; Tooltip: typeof Tooltip };
  const Chart: typeof ChartClass;
}
