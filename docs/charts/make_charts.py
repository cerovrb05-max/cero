"""Draws the charts used in the documents from the saved files in results/.

Run from the project folder:  python docs/charts/make_charts.py
It only reads results/ and writes PNG files next to this script. It needs matplotlib, which MLflow installs.
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent.parent / "results"
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
BLUE, ORANGE, PALE = "#257de0", "#f47230", "#a9c9f0"
NAMES = {"large_only": "Always large", "medium_only": "Always medium", "small_only": "Always small",
         "static_routing": "Static routing", "cero": "CERO"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": INK, "axes.edgecolor": GRID, "axes.titlesize": 11,
                     "axes.titleweight": "bold", "axes.titlelocation": "left", "figure.facecolor": "white"})


def load(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def clean(ax, axis="x"):
    ax.spines[["top", "right", "bottom" if axis == "x" else "left"]].set_visible(False)
    ax.grid(axis=axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def save(fig, name):
    fig.savefig(HERE / name, dpi=160, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def main_result(ev):
    names = list(NAMES)
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.1), sharey=True)
    for ax, key, scale, title, fmt in ((axes[0], "f1", 1, "Answer quality (F1, higher is better)", "{:.3f}"),
                                       (axes[1], "api_wh", 1000, "Model energy per question (mWh, estimated, lower is better)", "{:.1f}")):
        vals = [ev["strategies"][n][key] for n in names]
        y = range(len(names))
        ax.barh(y, [v["mean"] * scale for v in vals], height=0.5, color=[BLUE if n == "cero" else PALE for n in names])
        for i, v in zip(y, vals):
            ax.plot([v["lo"] * scale, v["hi"] * scale], [i, i], color=INK, linewidth=1.2)
            ax.text(v["hi"] * scale, i, "  " + fmt.format(v["mean"] * scale), va="center", fontsize=9)
        ax.set_yticks(list(y), [NAMES[n] for n in names])
        ax.set_title(title, pad=10)
        clean(ax)
    axes[0].set_xlim(0, 0.9)
    axes[1].set_xlim(0, 33)
    axes[0].invert_yaxis()
    fig.text(0.07, -0.04, "500 test questions. Black lines: 95% ranges.", color=MUTED, fontsize=9)
    fig.tight_layout(w_pad=3)
    save(fig, "main_result.png")


def quality_rule(ev):
    names = [n for n in NAMES if n != "large_only"]
    fig, ax = plt.subplots(figsize=(8.5, 2.9))
    limit = -100 * 0.03
    ax.axvline(limit, color=MUTED, linewidth=1.5, linestyle=(0, (5, 3)))
    ax.axvline(0, color=GRID, linewidth=1.5)
    for i, n in enumerate(names):
        d = ev["strategies"][n]["vs_large"]["f1"]
        color = BLUE if n == "cero" else ORANGE
        ax.plot([100 * d["lo"], 100 * d["hi"]], [i, i], color=color, linewidth=2, solid_capstyle="round")
        ax.plot(100 * d["mean"], i, "o", color=color, markersize=9, markeredgecolor="white", markeredgewidth=1.5)
        ax.text(100 * d["lo"] - 0.12, i, f"{100 * d['lo']:.1f}", va="center", ha="right", fontsize=9)
    ax.text(limit, -0.75, "limit: -3 points", ha="center", color=MUTED, fontsize=9)
    ax.text(0, -0.75, "same as large", ha="center", color=MUTED, fontsize=9)
    ax.set_yticks(range(len(names)), [NAMES[n] for n in names])
    ax.set_ylim(len(names) - 0.5, -0.55)
    ax.set_xlim(-7.2, 1.2)
    ax.set_xlabel("Change in F1 against always large, in points. Dot: average. Line: 95% range. Number: worst case.")
    ax.set_title("Only CERO stays inside the 3-point limit", pad=24)
    clean(ax)
    save(fig, "quality_rule.png")


def sensitivity(s):
    fig, ax = plt.subplots(figsize=(8.5, 2.5))
    levels = [0.5, 1.0, 1.5]
    for i, large in enumerate(levels):
        rows = [r for r in s["energy_scales"] if r["large"] == large]
        seen = {}
        for r in rows:
            seen.setdefault(round(100 * r["saving_share"], 1), 0)
        ax.plot(list(seen), [i] * len(seen), "o", color=BLUE, markersize=9, markeredgecolor="white", markeredgewidth=1.5)
        ax.text(max(seen) + 0.9, i, f"{min(seen):.0f}% to {max(seen):.0f}%", va="center", fontsize=9)
    ax.set_yticks(range(3), [f"Large model at {x:g}x\nof the estimate" for x in levels])
    ax.set_ylim(2.5, -0.5)
    ax.set_xlim(0, 60)
    ax.set_xlabel("Model energy saved against always large (%). Small and medium also varied from 0.5x to 1.5x.")
    ax.set_title(f"CERO passes in {s['holds_in']} of {s['of']} energy settings", pad=10)
    clean(ax)
    save(fig, "energy_sensitivity.png")


def search(dev, test):
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    specs = (("hotpot", "Fact recall@5", "HotpotQA: needed facts found in top 5", ["BM25", "Dense", "Hybrid", "Hybrid + title filter"]),
             ("msmarco", "nDCG@10", "MS MARCO: ranking score (nDCG@10)", ["BM25", "Dense", "Hybrid"]))
    for ax, (ds, metric, title, methods) in zip(axes, specs):
        for k, (src, color, label) in enumerate(((dev, PALE, "Practice questions"), (test, BLUE, "Test questions"))):
            vals = [src["datasets"][ds]["methods"][m]["metrics"][metric]["mean"] for m in methods]
            x = [i + (k - 0.5) * 0.36 for i in range(len(methods))]
            ax.bar(x, vals, width=0.33, color=color, label=label)
            for a, v in zip(x, vals):
                ax.text(a, v + 0.015, f"{v:.2f}", ha="center", fontsize=8.5)
        ax.set_xticks(range(len(methods)), [m.replace(" + ", " +\n") for m in methods])
        ax.tick_params(axis="x", colors=INK)
        ax.tick_params(axis="y", colors=MUTED)
        ax.set_ylim(0, 1.05)
        ax.set_title(title, pad=10)
        clean(ax, "y")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(0.5, -0.07))
    fig.tight_layout(w_pad=3)
    save(fig, "search_methods.png")


def practice_to_test():
    """These five values are from the table in docs/results_summary.md. We computed them from the stored answers."""
    steps = [("All practice questions", 0.915), ('Only "hard" questions', 0.902), ("Same mix of question types", 0.882),
             ("Same search success", 0.846), ("Test questions", 0.710)]
    fig, ax = plt.subplots(figsize=(8.5, 2.8))
    ax.barh(range(5), [v for _, v in steps], height=0.5, color=[PALE] * 4 + [BLUE])
    for i, (_, v) in enumerate(steps):
        ax.text(v + 0.01, i, f"{v:.3f}", va="center", fontsize=9)
    ax.set_yticks(range(5), [n for n, _ in steps])
    ax.invert_yaxis()
    ax.set_xlim(0, 1.05)
    ax.set_xlabel("F1 of the large model with search. Each row makes the practice questions more like the test.")
    ax.set_title("About a third of the fall from practice to test is explained", pad=10)
    clean(ax)
    save(fig, "practice_to_test.png")


if __name__ == "__main__":
    evaluation = load("evaluation.json")
    main_result(evaluation)
    quality_rule(evaluation)
    sensitivity(load("sensitivity.json"))
    search(load("retrieval_dev.json"), load("retrieval_test.json"))
    practice_to_test()
