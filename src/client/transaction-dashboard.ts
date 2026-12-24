import { drawForTheme, styleCharts, themeValue } from "./utils";

type TransactionData = { days: string[]; earned: number[]; redeemed: number[]; balances: number[] };

const chartData = document.getElementById("transaction-chart-data");
const balanceChart = document.querySelector<HTMLCanvasElement>("#balance-chart");
const dailyChart = document.querySelector<HTMLCanvasElement>("#daily-points-chart");
if (!chartData || !balanceChart || !dailyChart) throw new Error("Missing transaction chart elements.");
const data: TransactionData = JSON.parse(chartData.textContent || "{}");

// The days are plain dates in Singapore time. `Date` reads a plain date as UTC, so naming it in UTC keeps the day.
const dayFormat = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", timeZone: "UTC" });
const labels = data.days.map((day) => dayFormat.format(new Date(day)));

drawForTheme(() => {
  styleCharts();
  for (const canvas of [balanceChart, dailyChart]) Chart.getChart(canvas)?.destroy();
  const earned = themeValue("--chart-earned");

  new Chart(balanceChart, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Balance",
          data: data.balances,
          backgroundColor: `${earned}1a`,
          borderColor: earned,
          fill: true,
          // A balance stays the same until the next transaction.
          stepped: true,
          // One day has no line to draw, so it needs a dot.
          pointRadius: data.balances.length === 1 ? 5 : 0,
        },
      ],
    },
    options: {
      layout: { padding: { right: 6 } },
      scales: {
        x: { ticks: { autoSkip: true, maxTicksLimit: 7, maxRotation: 0 } },
        y: { beginAtZero: true, border: { display: false }, ticks: { precision: 0 } },
      },
    },
  });

  new Chart(dailyChart, {
    type: "bar",
    data: {
      labels,
      datasets: [
        { label: "Earned", data: data.earned, backgroundColor: earned, maxBarThickness: 24 },
        {
          label: "Redeemed",
          data: data.redeemed.map((points) => -points),
          backgroundColor: themeValue("--chart-redeemed"),
          maxBarThickness: 24,
        },
      ],
    },
    options: {
      plugins: {
        tooltip: {
          callbacks: { label: ({ dataset, parsed }) => `${dataset.label}: ${Math.abs(parsed.y).toLocaleString()}` },
        },
      },
      scales: {
        x: { stacked: true, ticks: { autoSkip: true, maxTicksLimit: 7, maxRotation: 0 } },
        y: { stacked: true, border: { display: false }, ticks: { precision: 0 } },
      },
    },
  });
});
