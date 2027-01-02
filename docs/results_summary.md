# Results summary

This page lists all our results, and only real runs. We ran the final test on our laptop on 2 January 2027. Before that, we froze the settings and [saved them on GitHub](https://github.com/cerovrb05-max/cero/commit/03f9623). How we got here: [project_log.md](project_log.md).

**How to read the numbers.** F1 is answer quality from 0 to 1. Energy is per question in mWh. Model energy is always an **estimate** (from the tool EcoLogits), because we cannot measure the provider's computers. Laptop energy has the processor **measured** with hardware counters, RAM estimated and the idle graphics card included. Ranges are 95% intervals. They show how much the result could move by luck. "Worst case" is the bad end of the range for the F1 change against large only. One "point" is 0.01 F1.

## The answer

**CERO passes our success test.** On 500 test questions it used 44% less estimated model energy than always using the large model (43% with laptop energy added), and F1 fell by 0.4 points, 1.3 in the worst case. Our limit was 3 points.

![Answer quality and model energy of CERO and the four simpler ways of working](charts/main_result.png)

Three things weaken this result, and we say so openly:

1. The medium model alone used about an eighth of CERO's model energy. It breaks the 3-point rule in the worst case, but CERO's F1 lead over it is not clear.
2. CERO is slower than using the large model directly.
3. Practice scores were much higher than test scores, and NVIDIA lists HotpotQA as training data for all three models.

## Final test, 500 HotpotQA questions

| Strategy | F1 | Exact match | Worst-case F1 change | Keeps the 3-point rule | Model energy (estimated) | Laptop energy |
|---|---|---|---|---|---|---|
| Large only | 0.710 (0.673 to 0.744) | 0.594 | | | 25.793 | 0.5412 |
| Medium only | 0.685 (0.648 to 0.719) | 0.546 | -0.047 | **No** | 1.804 | 0.5412 |
| Small only | 0.672 (0.631 to 0.709) | 0.556 | -0.063 | No | 0.421 | 0.5412 |
| Static routing | 0.676 (0.638 to 0.711) | 0.546 | -0.056 | No | 2.252 | 0.5414 |
| **CERO** | **0.706** (0.669 to 0.740) | **0.590** | **-0.013** | **Yes** | **14.374** | **0.5416** |
| CERO, always retrieve | 0.706 | 0.590 | -0.013 | Yes | 14.374 | 0.5416 |

The last two rows are equal because our tuning chose to always search. "Static routing" picks a model by fixed limits on question complexity and never asks a second model.

![Change in F1 against always large, with the 3-point limit. Only CERO stays inside it.](charts/quality_rule.png)

| Strategy | Judge's relevance score, 1 to 5 | Time, average | Time, slowest 5% above | Carbon, mg CO2e | Passed to a larger model |
|---|---|---|---|---|---|
| Large only | 4.43 (4.35 to 4.51) | 0.86 s | 1.89 s | 12.18 | 0% |
| Medium only | 4.47 (4.39 to 4.55) | 0.51 s | 0.83 s | 1.19 | 0% |
| Small only | 4.39 (4.30 to 4.48) | 0.60 s | 1.19 s | 0.56 | 0% |
| Static routing | 4.44 (4.35 to 4.52) | 0.61 s | 1.16 s | 1.39 | 0% |
| **CERO** | 4.42 (4.34 to 4.51) | 1.01 s | 2.17 s | 6.95 | 46% |

- **Success test:** less model energy, yes (11.42 mWh saved per question). Saving larger than the extra laptop energy, yes (0.0004 mWh extra). F1 within the limit, yes.
- **Judge:** all strategies score about the same, so relevance does not separate them. The judge (Qwen4 35B) rates whether an answer addresses the question, not whether it is true. 24 of its 765 replies were unreadable and are left out. Its own energy, 263.5 mWh in total, is a cost of testing and is not charged to any strategy.
- **Time:** CERO took 0.15 s longer than large only on average (0.08 to 0.21), because 46% of questions ask two models. API times are noisy.
- **Cost:** we paid nothing.

## Is the medium model alone the better deal?

By our rule, no. By energy alone, yes. We asked this because medium uses so little energy.

| Comparison on the same 500 questions | F1 difference | Exact match difference |
|---|---|---|
| Medium against large | -0.024 (-0.047 to -0.002) | -0.048 (-0.078 to -0.018) |
| CERO against large | -0.004 (-0.013 to 0.004) | -0.004 (-0.014 to 0.006) |
| CERO against medium | +0.020 (-0.002 to 0.044), **not clear** | +0.044 (0.014 to 0.074), clear |
| Medium against small | +0.014 (-0.012 to 0.039), not clear | |

- Medium could be up to 4.7 points worse than large, so it **breaks the 3-point rule** that we fixed before the test. CERO is the only cheaper strategy that keeps it.
- Medium uses 93% less model energy than large; CERO uses 44% less. With a looser limit of 5 points, medium only would have been the better choice.
- CERO left medium out because it was clearly worse than small on practice questions. On the test questions it was not. We did not change anything after seeing this.

We made the comparisons against medium after the test, so they are observations and not planned tests.

## Why scores fell from practice to test

Large with search scored 0.915 on all 400 practice questions and 0.710 on the test, a fall of 0.205. To find out why, we compared our stored answers and made the practice questions more like the test questions, one step at a time:

| Large model, with search | F1 |
|---|---|
| All practice questions | 0.915 |
| Only "hard" ones, as all test questions are hard | 0.902 |
| Same mix of question types as the test (78% need two linked facts) | 0.882 |
| Same share of questions where search found both paragraphs | 0.846 |
| Test | 0.710 |

![The same five values as a bar chart](charts/practice_to_test.png)

- **About a third is explained:** the test questions are harder, and search found both needed paragraphs less often (69% of questions, against 83% in practice).
- **The rest, 0.137 (0.079 to 0.193), is not explained** by these differences. For small, 0.081 (0.021 to 0.142) is left. For medium nothing is left.
- **Likely suspect:** the public model cards of [small](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16), [medium](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-BF16) and [large](https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Ultra-550B-A55B-BF16) all list HotpotQA among their training datasets. Our practice questions come from its public training part. The test questions come from its validation part.
- **Not proven.** The cards do not say which part was used. Two findings speak against a simple "it remembered the answers": without search, large shows no gap left after the same matching (0.004), and medium shows none with search either.
- **What it means:** we trust our test numbers, not the practice ones. We cannot rule out that the models have seen test questions too.

## How sure is the energy result?

EcoLogits estimates could be wrong, so we repeated the test with each model's energy at 0.5, 1 and 1.5 times the estimate, in all 27 combinations.

![Saving in the 27 energy settings](charts/energy_sensitivity.png)

- **CERO passes in 27 of 27.** The saving ranges from 34% to 46%.
- Other router weights change little: four of the five settings tried gave F1 0.706 and about 14.3 to 14.4 mWh. Giving quality a weight of 0.9 gave F1 0.709 at 18.0 mWh.
- **Replay check:** we calculated the results from stored answers ("replay"). To check this, we ran 20 test questions live. All 20 took the same path and gave the same answer as the stored run.
- We also calculated the main table again on a second computer, and F1, exact match and energy matched.

## Search on test questions

We compared three ways to search: **BM25** (same words), **dense** (similar meaning) and **hybrid** (both). HyDE is a trick where a model first writes a made-up answer text, which is then used to search.

![Search methods compared on practice and test questions](charts/search_methods.png)

**HotpotQA**, 500 questions, 8,741 passages.

| Method | Facts found in top 5 | Both paragraphs in top 5 | Against hybrid |
|---|---|---|---|
| BM25 (keywords) | 0.719 (0.691 to 0.745) | 0.490 | Worse, a real difference |
| Dense (meaning) | 0.856 (0.834 to 0.878) | 0.726 | No clear difference |
| Hybrid (both, used by CERO) | 0.841 (0.817 to 0.862) | 0.694 | |
| Hybrid + title filter | 0.648 (0.620 to 0.675) | 0.374 | Worse, a real difference |

**MS MARCO**, 500 questions, 50,000 passages. nDCG@10 and MRR@10 are higher when the right passage is nearer the top. Recall@10 is the share of right passages in the first ten.

| Method | nDCG@10 | MRR@10 | Recall@10 | Against hybrid |
|---|---|---|---|---|
| BM25 | 0.522 (0.494 to 0.552) | 0.434 | 0.816 | Worse, a real difference |
| Dense | 0.716 (0.691 to 0.741) | 0.639 | 0.964 | **Better, a real difference** |
| Hybrid | 0.640 (0.614 to 0.666) | 0.552 | 0.928 | |
| Hybrid + HyDE when needed (11%) | 0.639 | 0.550 | 0.928 | No clear difference |
| Hybrid + HyDE always | 0.648 | 0.562 | 0.926 | No clear difference |

- **Hybrid search is not the best method here**, as on the practice questions. Dense alone does as well or better. We kept hybrid because our synopsis promised it, and we did not change it after seeing the test.
- **HyDE did not clearly help**, and always using it costs about 5.6 mWh per question (estimated).

## Hand labels: how well does CERO rate questions?

Two of us labelled 200 practice questions by hand. We are engineering students in India. We rated how complex each question is (0, 0.5 or 1) and whether it needs a search. "Common knowledge" meant: would most well-read college students in India know this without searching? Person A labelled rows 1 to 125, person B rows 1 to 50 and 126 to 200. We changed no label afterwards.

**Do the two of us agree?** Both labelled the first 50 questions. Kappa is agreement after taking out luck: 1 is perfect, 0 is no better than chance.

| | Same answer | Kappa |
|---|---|---|
| Complexity | 72% | 0.53 (0.30 to 0.73), moderate |
| Needs a search | 48% | -0.07 (-0.33 to 0.21), **no better than chance** |

**Does CERO agree with us?** CERO's final settings use the laptop classifier. Our tuning did not choose the one that asks the small model. Balanced accuracy is the average of how often "yes" and "no" are right, so 0.50 is like tossing a coin.

| All 200 questions | Laptop classifier | Small model as classifier | Always the same answer |
|---|---|---|---|
| Needs a search: balanced accuracy | 0.50 (0.42 to 0.57) | 0.53 (0.48 to 0.59) | 0.50 |
| Complexity: average error (lower is better) | 0.38 | 0.47 | **0.19** |
| Complexity: rank correlation (0 = no link) | -0.06 (-0.21 to 0.07) | 0.15 (0.03 to 0.27) | |

"Always the same answer" means always saying 0.5 for complexity, and always saying "search" (or never).

- **CERO's classifier does not match our labels.** On both questions it does no better than a fixed answer.
- **The search comparison means very little,** because the two of us did not agree with each other either.
- **Part of the gap is expected.** The classifier never saw our hand labels. It learned from which model answered correctly, which is not the same as how many steps we counted.
- **Overlap with training:** 145 of the 200 questions were also used to train the laptop classifier (without our hand labels). On the other 55 the result is no clearer: balanced accuracy 0.56 (0.43 to 0.69), average error 0.32 against 0.15 for always saying 0.5.
- **The final test result does not change.** CERO always searches, and mostly the small model's confidence decides who answers. But it confirms that the "rate the question first" part of our synopsis did not work well here.

`python -m cero labels` prints slightly different agreement for complexity (0.495), because person B also rated the complexity of five questions outside the planned 50. Where both people labelled a question, the comparison uses person A's label.

## Main limitations

- Model energy is estimated from output length and model size. It ignores input, so the cost of reading the retrieved passages is hidden.
- CERO's "always search" and "small and large only" came from tuning. Most of the routing is done by the small model's confidence, not by question difficulty, which differs from the synopsis.
- The result holds for short-answer HotpotQA questions and these three models. It may not hold elsewhere.
- CERO's own question ratings do not match hand labels, and the two of us did not agree on which questions need a search.
- The full list is in [limitations.md](limitations.md).

## Files

Everything above comes from `results/`. `data/cache_export.jsonl.gz` holds 10,167 stored model replies, so the HotpotQA results can be rebuilt without new model calls. Every stored question comes from the datasets; none was typed by a person. The charts are drawn from these files by `docs/charts/make_charts.py`, except the practice-to-test chart, which shows the table above it. We left out the 500 HyDE passages for MS MARCO questions, because Microsoft's terms restrict that dataset.

---

# Practice results (not for the conclusion)

## Models on practice questions (1 January 2027)

400 HotpotQA questions, answers collected on our laptop. F1 is the average over all 400.

| Model | F1 with search | F1 without search | Estimated API energy per answer with search |
|---|---|---|---|
| Small (Nemotron 3.5 Lightning) | 0.855 | 0.562 | 0.38 mWh |
| Medium (Nemotron 3.5 Super VL) | 0.769 | 0.543 | 1.63 mWh |
| Large (Nemotron 3 Ultra) | 0.915 | 0.656 | 21.52 mWh |

- **Medium is worse than small** (-0.086, interval -0.118 to -0.054) and costs more.
- **Searching matters a lot** for every model.

## Tuning on practice questions

200 questions. Energy is measured laptop energy plus estimated API energy, added only to compare settings. We calculated the table from our stored answers and laptop energy on a cloud computer. Our laptop's own `tune` run gave the same figures for the current tuning.

| Setting | F1 | Worst case against large | Energy per question | Saving |
|---|---|---|---|---|
| Large only | 0.934 | | 22.27 mWh | |
| First tuning | 0.912 | -0.044 (over the 0.030 limit) | 14.62 mWh | 34% |
| Current tuning | 0.921 | -0.028 | 10.88 mWh | 51% |

We changed the first settings for five reasons: doubtful questions passed through the weaker medium model, skipping the search hurt answers, the small model's own rating of each question cost about 1.5 mWh, only five confidence cut-offs were tried, and tuning looked at the average F1 drop instead of the worst case. We made the change before freezing and without test data. The full comparison of settings is in the [project log](project_log.md#7-second-settings-then-locking-them).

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

## Laptop energy per stage

The final figures use our laptop: 0.5412 mWh for one question's search, of which BM25 is 0.204 mWh and embedding plus dense search 0.337 mWh. Routing adds 0.0004 mWh. An earlier measurement on a cloud machine (0.179 mWh, estimated from CPU load) is not used.
