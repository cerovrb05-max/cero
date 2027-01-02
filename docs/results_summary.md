# Results so far

Only real runs are listed here. The **final test has been run**: its first figures, before the judge's grading, are in [project_log.md](project_log.md#8-final-result-before-the-judges-grading). The full result files will be added here. Everything below comes from **practice (dev) questions**.

## Models on practice questions (1 January 2027)

400 HotpotQA questions, answers collected on the team's laptop. F1 is the average over all 400.

| Model | F1 with search | F1 without search | Estimated API energy per answer with search |
|---|---|---|---|
| Small (Nemotron 3.5 Lightning) | 0.855 | 0.562 | 0.38 mWh |
| Medium (Nemotron 3.5 Super VL) | 0.769 | 0.543 | 1.63 mWh |
| Large (Nemotron 3 Ultra) | 0.915 | 0.656 | 21.52 mWh |

- **Medium is worse than small** (-0.086, interval -0.118 to -0.054) and costs more.
- **Searching matters a lot** for every model.

## Tuning on practice questions

200 questions. Energy is measured laptop energy plus estimated API energy, added only to compare settings. This run used the team's stored answers and laptop energy, replayed on a cloud machine. The laptop's own `tune` run is the one to report.

| Setting | F1 | Worst case against large | Energy per question | Saving |
|---|---|---|---|---|
| Large only | 0.934 | | 22.27 mWh | |
| First tuning | 0.912 | -0.044 (over the 0.030 limit) | 14.62 mWh | 34% |
| Current tuning | 0.921 | -0.028 | 10.88 mWh | 51% |

Why we changed it: doubtful questions passed through the weaker medium model, skipping the search hurt answers, the small model's own rating of each question cost about 1.5 mWh, and only five confidence cut-offs were tried. The change was made before freezing and without test data.

## Search on dev questions (29 December 2026)

Source: `results/retrieval_dev.json`, from `python -m cero eval-retrieval`. Ranges are 95% bootstrap confidence intervals over questions.

**HotpotQA**, 400 questions, 8,741 passages. "Fact recall@5" is the share of supporting facts whose paragraph is in the top 5.

| Method | Fact recall@5 | Both paragraphs in top 5 | Against hybrid |
|---|---|---|---|
| BM25 | 0.769 (0.741 to 0.796) | 0.562 | Worse, a real difference |
| Dense | 0.919 (0.899 to 0.938) | 0.848 | No clear difference |
| Hybrid | 0.918 (0.899 to 0.935) | 0.828 | |
| Hybrid + title filter | 0.782 (0.754 to 0.811) | 0.593 | Worse, a real difference |

**MS MARCO**, 300 questions, 50,000 passages (a subset, so easier than and not comparable with public leaderboards).

| Method | nDCG@10 | MRR@10 | Recall@10 | nDCG@10 against hybrid |
|---|---|---|---|---|
| BM25 | 0.514 (0.475 to 0.553) | 0.426 | 0.800 | Worse, a real difference |
| Dense | 0.696 (0.664 to 0.730) | 0.615 | 0.959 | **Better, a real difference** |
| Hybrid | 0.641 (0.607 to 0.676) | 0.550 | 0.941 | |

What this means:

- **Hybrid search is not the best method here.** Dense search alone ties with it on HotpotQA and beats it on MS MARCO, with one search less. Our BM25 is a plain version without word stemming, which holds hybrid back.
- **The title filter hurts, so it is off.** HotpotQA questions often name only one of the two articles they need, and the filter removes the other.
- BGE's training data may include these datasets, which would favour dense search. We have not checked this.

## Local energy

Measured on a **4-core cloud machine** (Intel Xeon 2.10 GHz, Linux), not on our laptop. CPU energy is **estimated from CPU load**, because that machine has no readable energy counters. RAM is estimated too. Each value is a batch average per query and includes idle power.

| Stage | Energy per query | Time per query |
|---|---|---|
| Embed the question | 0.118 mWh | 16.3 ms |
| BM25 search | 0.060 mWh | 18.3 ms |
| Dense search | 0.0015 mWh | 0.45 ms |
| **One hybrid search (sum)** | **0.179 mWh** | **35.1 ms** |
| Embed a HyDE passage (only when HyDE runs) | 0.235 mWh | 32.6 ms |

RAM is a large part of this, and most of the BM25 figure: CodeCarbon assumes a fixed RAM power of about 10 W on that machine.

Rerun `python -m cero measure-local` on the laptop. These values must not be reported as the laptop's.
