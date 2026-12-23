import { renderMarkdown } from "./markdown";
import { drawForTheme, errorMessage, formatMonth, styleCharts, themeValue } from "./utils";

type Month = { month: string; count: number };
type Analysis = {
  totalUsers: number;
  totalEvents: number;
  totalPosts: number;
  totalProducts: number;
  monthlyUsers: Month[];
  monthlySignups: Month[];
  monthlyTransactions: Month[];
};

const totals = ["totalUsers", "totalEvents", "totalPosts", "totalProducts"] as const;
const analysisError = document.querySelector<HTMLElement>("#analysis-error");
const recommendations = document.querySelector<HTMLFormElement>("#recommendations");
const recommendationOutput = document.querySelector<HTMLElement>("#recommendations-output");
const failure = "Recommendations are unavailable. Please try again.";

function setText(id: string, value: number | string) {
  const element = document.getElementById(id);
  if (element) element.textContent = String(value);
}

function drawChart(id: string, rows: Month[], label: string) {
  const canvas = document.querySelector<HTMLCanvasElement>(`#${id}`);
  if (!canvas) return;
  Chart.getChart(canvas)?.destroy();
  new Chart(canvas, {
    type: "bar",
    data: {
      labels: rows.map((row) => formatMonth(row.month)),
      datasets: [
        {
          label,
          data: rows.map((row) => row.count),
          backgroundColor: themeValue("--chart-earned"),
          maxBarThickness: 24,
        },
      ],
    },
    options: { scales: { y: { beginAtZero: true, border: { display: false }, ticks: { precision: 0 } } } },
  });
}

/** Fills the table that shows the charts' numbers. */
function showTable(data: Analysis) {
  const details = document.querySelector<HTMLElement>("#analysis-details");
  const body = details?.querySelector("tbody");
  if (!details || !body) return;
  const rows = data.monthlyUsers.map(({ month, count }, index) => {
    const row = document.createElement("tr");
    const name = document.createElement("th");
    name.scope = "row";
    name.className = "fw-normal";
    name.textContent = formatMonth(month, true);
    row.appendChild(name);
    for (const value of [count, data.monthlySignups[index].count, data.monthlyTransactions[index].count]) {
      const cell = row.insertCell();
      cell.className = "text-end";
      cell.textContent = String(value);
    }
    return row;
  });
  body.replaceChildren(...rows);
  details.hidden = false;
}

async function loadAnalysis() {
  if (analysisError) analysisError.hidden = true;
  try {
    const response = await fetch("/api/analysis");
    if (!response.ok) throw new Error(`Could not load analysis: ${response.status}`);
    const data: Analysis = await response.json();
    for (const total of totals) setText(total, data[total]);
    showTable(data);
    drawForTheme(() => {
      styleCharts();
      drawChart("monthlyUsers", data.monthlyUsers, "New users");
      drawChart("monthlySignups", data.monthlySignups, "Event sign-ups");
      drawChart("monthlyTransactions", data.monthlyTransactions, "Transactions");
    });
  } catch (error) {
    console.error(error);
    for (const total of totals) setText(total, "–");
    if (analysisError) analysisError.hidden = false;
  }
}

document.querySelector("#analysis-retry")?.addEventListener("click", () => void loadAnalysis());

recommendations?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = recommendations.querySelector("button");
  if (!recommendationOutput || !button) return;
  button.disabled = true;
  recommendationOutput.textContent = "Generating recommendations…";
  try {
    const response = await fetch("/api/analysis/recommendations", { method: "POST" });
    if (!response.ok) {
      recommendationOutput.textContent = await errorMessage(response, failure);
      return;
    }
    const data: unknown = await response.json();
    if (typeof data !== "object" || data === null || !("response" in data) || typeof data.response !== "string")
      throw new Error("Invalid recommendations response.");
    recommendationOutput.innerHTML = renderMarkdown(data.response);
  } catch (error) {
    console.error(error);
    recommendationOutput.textContent = failure;
  } finally {
    button.disabled = false;
  }
});

void loadAnalysis();
