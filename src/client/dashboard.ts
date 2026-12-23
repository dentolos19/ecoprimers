import { renderMarkdown } from "./markdown";
import { errorMessage, humanizeMonthYear, styleCharts } from "./utils";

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
  new Chart(canvas, {
    type: "line",
    data: {
      labels: rows.map((row) => humanizeMonthYear(row.month)),
      datasets: [{ label, data: rows.map((row) => row.count) }],
    },
    options: { scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
  });
}

async function loadAnalysis() {
  if (analysisError) analysisError.hidden = true;
  try {
    const response = await fetch("/api/analysis");
    if (!response.ok) throw new Error(`Could not load analysis: ${response.status}`);
    const data: Analysis = await response.json();
    setText("activeUsers", data.totalUsers);
    setText("platformEvents", data.totalEvents);
    setText("communityPosts", data.totalPosts);
    setText("rewardProducts", data.totalProducts);

    styleCharts();
    drawChart("monthlyUsers", data.monthlyUsers, "Users per Month");
    drawChart("monthlySignups", data.monthlySignups, "Sign-Ups per Month");
    drawChart("monthlyTransactions", data.monthlyTransactions, "Transactions per Month");
  } catch (error) {
    console.error(error);
    for (const id of ["activeUsers", "platformEvents", "communityPosts", "rewardProducts"]) setText(id, "–");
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
