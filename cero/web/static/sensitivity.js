base();
if (chartData.weights.every((w) => w.api_wh)) new Chart(document.getElementById("c-weights"), {
  type: "scatter",
  data: { datasets: [
    { label: "Used by CERO", data: chartData.weights.filter((w) => w.chosen).map((w) => ({ x: w.api_wh.mean * 1000, y: w.f1.mean, w })), backgroundColor: css("--series"), pointRadius: 8, pointStyle: "rectRot" },
    { label: "Other settings", data: chartData.weights.filter((w) => !w.chosen).map((w) => ({ x: w.api_wh.mean * 1000, y: w.f1.mean, w })), backgroundColor: css("--muted-bar"), pointRadius: 6 },
  ].map((d) => ({ ...d, borderColor: css("--surface"), borderWidth: 2 })) },
  options: { maintainAspectRatio: false, scales: { x: axis("API energy per query, mWh (estimated)", { beginAtZero: false }), y: axis("F1", { beginAtZero: false }) },
    plugins: { legend: { position: "bottom", labels: { usePointStyle: true } }, tooltip: { callbacks: { label: (c) => { const w = c.raw.w.weights; return `F1 ${c.raw.y.toFixed(3)}, ${c.raw.x.toFixed(4)} mWh; quality ${w.quality}, energy ${w.energy}, latency ${w.latency}, cost ${w.cost}`; } } } } },
});
