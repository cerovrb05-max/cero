# Progress

A short status of each part of our project, newest first. The full story, with every decision and its reasons, is in the [project log](docs/project_log.md). All numbers are in the [results summary](docs/results_summary.md).

| Part | Status |
|---|---|
| Data, search, router, website, tests | Done |
| AI models chosen and checked | Done |
| Practice run, tuning, settings frozen | Done |
| Final test on 500 questions | Done: **passed** |
| Extra checks (judge, energy estimates, search, live run) | Done |
| 200 questions rated by hand | Done |
| Documents and charts | Done |
| College report | Not started |
| Demo | To prepare |

## 2 January 2027

**Final test: passed**
- We ran 500 test questions on our laptop. CERO: F1 0.706 and 14.374 mWh. Always large: 0.710 and 25.793 mWh. That is 44% less estimated model energy. The worst-case drop is 0.013 and our limit is 0.030. CERO passes in 27 of 27 energy settings.
- Always medium (0.685, 1.804 mWh) breaks our 3-point rule in the worst case (-0.047). But it is far cheaper, and CERO's F1 lead over it is not clear.
- Where we lose: CERO is slower than always large, dense search beats our hybrid search on MS MARCO, and HyDE did not clearly help.
- About a third of the fall from practice to test is explained by harder questions and weaker search. The rest is not. All three model cards list HotpotQA as training data.
- We do not change any settings from here on, because we have seen the test results.

**Hand labels: done**
- Two of us labelled 200 questions, the first 50 twice. Agreement: complexity kappa 0.53, needs a search -0.07 (no better than chance).
- CERO's classifier does not match our labels: balanced accuracy 0.50 on search, average error 0.38 on complexity (always saying 0.5 gives 0.19). 145 of the 200 questions were in its training half.

**Documents**
- We rewrote our documents in simple language, with the reasons for every decision, and added charts drawn from `results/`.
- The Method page of the website now says that our final settings always search.

## 1 January 2027

**Models**
- We filled all four slots with models on NVIDIA's free hosted API. Reasons: [docs/model_choice.md](docs/model_choice.md). On our laptop, small, medium and large answer with log-probabilities in under a second. The judge passed later the same day.
- GLM-5.3-Flash was our first large model but did not answer in time. Of five models we tried, only Nemotron 3 Ultra answered, so we use it.
- `check-models` says what it waits for and gives up after two tries.
- CodeCarbon also counts a graphics card if it can read one. We keep it in the total and say so.
- We discussed nine more ideas (a monitor page, energy modes and others) and decided not to build them.

**Practice run and tuning**
- We collected answers to 400 practice questions and measured our laptop's energy with hardware counters.
- Our first tuning saved 34% and would probably have failed the quality rule. We changed five things: CERO may always search, a model worse than a cheaper one is left out, each classifier has its own routing table, we try 20 confidence cut-offs, and tuning uses the strict quality rule of the final test. On the same answers this saved 51%.
- What did not work: medium answers worse than small, skipping the search does not pay, HyDE does not pay, and the complexity ratings are weak.
- Our guide accepts an F1 drop of up to 3 points.
- **We froze the settings at 18:28 UTC**, before any test question was run: small and large, always search, classifier A with a prediction per question, no HyDE. F1 0.921 on practice questions, worst case -0.028. Nothing in `artifacts/` or `config/` may change after this.

## 29 December 2026: everything that needs no AI model

- **Data:** HotpotQA with 400 practice and 500 test questions (8,741 passages), MS MARCO with 300 and 500 (50,000 passages). The chosen question IDs are saved.
- **Search:** BM25, dense, hybrid and title filter.

| Practice questions | BM25 | Dense | Hybrid |
|---|---|---|---|
| HotpotQA, facts found in top 5 | 0.769 | 0.919 | 0.918 |
| MS MARCO, nDCG@10 | 0.514 | 0.696 | 0.641 |

- The title filter made results worse, so it is off.
- **Program:** laptop energy per step, two classifiers, HyDE, router, confidence check, stored replies, statistics. On this day we tested them only with pretend models, which exist only in `tests/`.
- **Website:** five pages, checked in Chrome at desktop and phone width.

## Not checked yet

- Setting up CERO from scratch on a second Windows laptop. We tested a fresh download on Linux, and the results showed without a key.
