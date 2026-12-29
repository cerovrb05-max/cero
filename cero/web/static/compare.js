base();
const { ev, retrieval, names: labelsFor } = chartData;
if (ev) {
  const keys = Object.keys(ev.strategies), labels = keys.map((k) => labelsFor[k] || k), rows = Object.values(ev.strategies), me = keys.indexOf("cero");
  barChart("c-f1", labels, rows.map((r) => r.f1), 1, 3, me, { max: 1 });
  barChart("c-api", labels, rows.map((r) => r.api_wh), 1000, 4, me);
  barChart("c-local", labels, rows.map((r) => r.local_wh), 1000, 4, me);
  new Chart(document.getElementById("c-tiers"), {
    type: "bar",
    data: { labels, datasets: ["small", "medium", "large"].map((t) => ({ label: t[0].toUpperCase() + t.slice(1), data: rows.map((r) => r.tier_share[t] * 100), backgroundColor: css("--t-" + t), borderColor: css("--surface"), borderWidth: { right: 2 }, maxBarThickness: 20 })) },
    options: { indexAxis: "y", maintainAspectRatio: false, scales: { x: axis("% of queries", { stacked: true, max: 100 }), y: { ...names, stacked: true } },
      plugins: { legend: { position: "bottom", labels: { boxWidth: 12, boxHeight: 12 } }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${c.raw.toFixed(0)}%` } } } },
  });
}
if (retrieval) for (const [ds, d] of Object.entries(retrieval.datasets)) {
  const labels = Object.keys(d.methods);
  barChart("r-" + ds, labels, labels.map((n) => d.methods[n].metrics[d.main_metric]), 1, 3, labels.indexOf("Hybrid"), { max: 1 });
}
