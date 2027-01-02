# Project log

What we did, what came out, what we decided and why, in date order. It uses only recorded facts. Details are in the linked documents.

**How to read the numbers.** F1 is answer quality from 0 to 1. Energy is per question in mWh. Model energy is always an **estimate** (EcoLogits). Laptop energy is measured with CodeCarbon, except RAM, which is estimated. "Worst case" is the pessimistic end of the 95% interval.

## Where we are (2 January 2027)

CERO **passed** its final test on 500 questions: F1 0.706 against 0.710 for always using the large model, with about 44% less estimated model energy. All planned evaluation is done. Full tables: [results_summary.md](results_summary.md). See also [what the test left open](#open-points).

## 29 December 2026: plan and build without models

### 1. Improving the plan
- **Done:** reviewed the synopsis and the first build prompt, and ran the energy formula on example model sizes before building.
- **Result:** using a model to classify each question could cost more energy than it saves. An 8B model classifying and answering was estimated at 3.6 mWh, against 1.2 mWh for simply asking a 30B model.
- **Decided:**
  - Build a small local classifier as well, and let practice data choose between the two.
  - Fix a success rule before the final test: F1 may drop by at most 3 points, in the worst case, and the energy saved must exceed the extra laptop energy.
  - Keep three empty model slots, because the team had not chosen the models yet.
  - Build a website instead of a Streamlit dashboard, as the team asked.
- **Detail:** [build_prompt.md](build_prompt.md), [deviations.md](deviations.md)

### 2. Building everything that needs no model (Part A)
- **Done:** data, search, classifiers, router, evaluation, website and tests. Questions were split into practice (dev) and test sets. Test questions stay locked until the settings are frozen.
- **Result:** 400 practice and 500 test questions from HotpotQA, and 300 and 500 from MS MARCO. All tests passed, using fake models that exist only in the tests.

### 3. Comparing search methods on practice questions

| Method | HotpotQA, facts found in top 5 | MS MARCO, nDCG@10 |
|---|---|---|
| BM25 (keywords) | 0.769 | 0.514 |
| Dense (meaning) | 0.919 | 0.696 |
| Hybrid (both) | 0.918 | 0.641 |

- **Decided:** keep hybrid search, as in the synopsis, although dense did better on MS MARCO. On 1 January a switch to dense was offered with other ideas, and the team declined them. The title filter is off because it lowered the HotpotQA score to 0.782.
- **Detail:** [results_summary.md](results_summary.md)

## 1 January 2027: models, practice run and tuning

### 4. Choosing the models
- **Done:** the team asked for suitable models on a free API. We compared providers and picked NVIDIA's hosted API.
- **Why:** it is free, it offers several sizes, and it can return log-probabilities, which show how sure a model is. CERO needs them. Groq does not return them, and OpenRouter's free limit of 50 requests a day is too low.
- **Result:** the first large model, GLM-5.3-Flash, gave no reply within 60 seconds on the team's key. Of five candidates tried, only Nemotron 3 Ultra answered, in 0.4 seconds.

| Role | Model | Estimated energy, 150-token answer |
|---|---|---|
| Small | Nemotron 3.5 Lightning 30B | 12.5 mWh |
| Medium | Nemotron 3.5 Super VL 120B | 56.4 mWh |
| Large | Nemotron 3 Ultra 550B | 702 mWh |
| Judge | Qwen4 35B | not compared |

- **Decided:** use these four. All passed the check on the laptop.
- **Detail:** [model_choice.md](model_choice.md)

### 5. Collecting practice answers and measuring the laptop
- **Done:** all 400 practice questions were answered by all three models, with and without search. Laptop energy was measured on the team's laptop.
- **Result:** always picking the best model would save at most 86%. That is a ceiling, because nobody knows the best model in advance. Searching and routing cost about 0.54 mWh per question, with the processor read from hardware counters.
- **Decided:** keep the idle graphics card in the laptop figure (about 9% of it). Leaving it out would make CERO look better.
- **Detail:** [energy_method.md](energy_method.md)

### 6. First tuning, and why we changed it
- **Result:** 34% saved on practice questions, but the worst-case F1 drop was 4.4 points, over the 3-point limit.
- **Causes, found by replaying the stored answers:**
  - Medium answered worse than small (F1 0.77 against 0.86), yet doubtful questions passed through it.
  - Skipping the search lowered small's F1 from 0.85 to 0.55 and saved only about 0.5 mWh.
  - Asking the small model to rate each question cost about 1.5 mWh.
  - Only five confidence cut-offs were tried.
  - Tuning checked the average drop, while the final test checks the worst case.
- **Decided, with the team's yes:** allow "always search", leave out a model that is clearly worse than a cheaper one, give each classifier its own routing table, try 20 cut-offs, and tune to the strict rule of the final test.
- **Why this was fair:** no test question had been used, and the settings were not frozen.

### 7. Second tuning, then freezing

| Practice questions (200) | F1 | Worst-case change | Energy | Saving |
|---|---|---|---|---|
| Always large | 0.934 | | 22.27 mWh | |
| First tuning | 0.912 | -0.044 | 14.62 mWh | 34% |
| Second tuning | 0.921 | -0.028 | 10.88 mWh | 51% |

- **What the data chose:** small and large only, always search, the local classifier, and no HyDE (a model-written passage that helps the search).
- **Consequence:** the small model's confidence, not the question's difficulty, mostly decides who gets the large model. This differs from the synopsis.
- **Decided:** the team's guide accepted the 3-point limit, as reported by the team. The settings were then frozen and [saved on GitHub](https://github.com/cerovrb05-max/cero/commit/03f9623) before the test run.

## 2 January 2027: final test

### 8. Final result, before the judge's grading
- **Done:** 500 test questions collected, then `evaluate --no-judge` run on the team's laptop.

| Strategy | F1 | Exact match | Model energy (estimated) | Laptop energy | Passed on to a larger model |
|---|---|---|---|---|---|
| Large only | 0.710 | 0.594 | 25.793 mWh | 0.5412 mWh | 0% |
| Medium only | 0.685 | 0.546 | 1.804 mWh | 0.5412 mWh | 0% |
| Small only | 0.672 | 0.556 | 0.421 mWh | 0.5412 mWh | 0% |
| Static routing | 0.676 | 0.546 | 2.252 mWh | 0.5414 mWh | 0% |
| **CERO** | **0.706** | **0.590** | **14.374 mWh** | **0.5416 mWh** | **46%** |
| CERO, always retrieve | 0.706 | 0.590 | 14.374 mWh | 0.5416 mWh | 46% |

- **Result: PASSED** all three parts of the success rule: less model energy, a saving larger than the extra laptop energy, and F1 within the limit.
- **Saving:** 44% of estimated model energy, or 43% with laptop energy added. That is below the 51% on practice questions.
- The last two rows are equal because tuning chose to always search.
- **Decided:** no retuning, whatever the remaining results show, because the test questions have now been used.

### 9. Judge, sensitivity, search and live check
- **Done:** the remaining evaluation commands ran on the team's laptop.

| Check | Result |
|---|---|
| Judge's relevance score, 1 to 5 | Large 4.43, medium 4.47, small 4.39, CERO 4.42: no clear differences. 24 of 765 replies were unreadable |
| Energy estimates changed by 0.5 to 1.5 times | CERO still passes in 27 of 27 combinations, saving 34% to 46% |
| HyDE on MS MARCO | nDCG@10 0.648 against 0.640 without it: no clear help |
| Dense search against hybrid on MS MARCO | 0.716 against 0.640: dense is better |
| Live run against stored run | 20 of 20 questions gave the same path and the same answer |

- **Losses, plainly:** CERO is slower than large only (1.01 against 0.86 seconds on average), hybrid search is not the best method, and HyDE did not clearly help.
- **Decided:** the settings stay as they were. The test questions have been used, so changing anything now would make the result unfair.

### 10. Checking the results and answering the open questions
- **Done:** the main table was recomputed from the stored answers on a second machine and matched. All 10,667 stored replies were checked: every question comes from the datasets, none was typed by a person.
- **Decided:** put 10,167 stored replies on GitHub so that others can rebuild the results. The 500 about MS MARCO questions stay out, because Microsoft's terms restrict that dataset.
- **Medium only:** its worst-case F1 change is -0.047, so it breaks the 3-point rule. CERO's is -0.013.
- **Fall from practice to test:** about a third comes from harder questions and weaker search on the test set. The rest is unexplained. All three models' public cards list HotpotQA as training data, and the practice questions come from its public training part. That is a likely cause, but not proven.
- **Detail:** [results_summary.md](results_summary.md#why-scores-fell-from-practice-to-test)

## Open points

1. **Medium only is far cheaper.** It uses about an eighth of CERO's model energy, and CERO's F1 lead over it (2.0 points) is not clear. Medium loses only because the 3-point limit was fixed in advance. Say this in the report.
2. **Part of the fall from practice to test is unproven,** as described in step 10. Use the test numbers, not the practice ones.
3. **No hand labels yet.** The 200 questions in `data/to_label.csv` are not labelled, so classifier accuracy against people is not reported.

General limits of the method: [limitations.md](limitations.md)
