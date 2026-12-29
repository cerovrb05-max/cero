// Shared chart helpers. Colours come from CSS, so light and dark mode both work.
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const chartData = JSON.parse(document.getElementById("chart-data").textContent);

const intervals = { // draws the 95% confidence interval on horizontal bars
  id: "intervals",
  afterDatasetsDraw(chart) {
    const range = chart.options.plugins.intervals?.range;
    if (!range) return;
    const { ctx, scales: { x } } = chart;
    ctx.save(); ctx.strokeStyle = css("--ink"); ctx.lineWidth = 1.5;
    chart.getDatasetMeta(0).data.forEach((bar, i) => {
      const [lo, hi] = [x.getPixelForValue(range[i][0]), x.getPixelForValue(range[i][1])];
      ctx.beginPath(); ctx.moveTo(lo, bar.y); ctx.lineTo(hi, bar.y);
      for (const p of [lo, hi]) { ctx.moveTo(p, bar.y - 4); ctx.lineTo(p, bar.y + 4); }
      ctx.stroke();
    });
    ctx.restore();
  },
};

function base() {
  Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", sans-serif';
  Chart.defaults.color = css("--ink-2");
  Chart.defaults.animation = false;
}
const axis = (title, more = {}) => ({ beginAtZero: true, grid: { color: css("--grid") }, border: { display: false }, title: { display: !!title, text: title }, ...more });
const names = { grid: { display: false }, border: { color: css("--line-2") }, ticks: { color: css("--ink"), autoSkip: false } };

// One horizontal bar per name, with its interval. `strong` is the bar to emphasise.
function barChart(id, labels, values, scale, digits, strong, more = {}) {
  const node = document.getElementById(id);
  if (!node || values.some((v) => !v)) { if (node) node.replaceWith(Object.assign(document.createElement("p"), { className: "muted", textContent: "Not available: at least one value is missing." })); return; }
  new Chart(node, {
    type: "bar", plugins: [intervals],
    data: { labels, datasets: [{ data: values.map((v) => v.mean * scale), backgroundColor: labels.map((_, i) => (i === strong ? css("--series") : css("--muted-bar"))), borderRadius: 4, borderSkipped: "start", maxBarThickness: 20 }] },
    options: {
      indexAxis: "y", maintainAspectRatio: false, scales: { x: axis("", more), y: names },
      plugins: { legend: { display: false }, intervals: { range: values.map((v) => [v.lo * scale, v.hi * scale]) },
        tooltip: { callbacks: { label: (c) => { const v = values[c.dataIndex]; return `${(v.mean * scale).toFixed(digits)} (95% interval ${(v.lo * scale).toFixed(digits)} to ${(v.hi * scale).toFixed(digits)})`; } } } },
    },
  });
}
