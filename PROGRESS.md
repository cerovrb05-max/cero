# Progress

The full story with reasons is in [docs/project_log.md](docs/project_log.md).

## Final test, 2 January 2027: passed

- 500 test questions on the team's laptop. CERO: F1 0.706 and 14.374 mWh. Large only: 0.710 and 25.793 mWh (estimated model energy, 44% less). Worst case -0.013, limit -0.030. Holds in 27 of 27 energy settings.
- Medium only (0.685, 1.804 mWh) breaks the 3-point rule in the worst case (-0.047), but is far cheaper, and CERO's F1 lead over it is not clear.
- Losses: CERO is slower than large only, dense search beats hybrid on MS MARCO, HyDE did not clearly help.
- About a third of the fall from practice to test is explained by harder questions and weaker search. The rest is not. All three model cards list HotpotQA as training data.
- Results and stored answers are in git. Tables and limits: [docs/results_summary.md](docs/results_summary.md).
- No retuning from here on.
- Wording fix: the Method page now says that the final settings always search.

## Hand labels, 2 January 2027: done

- 200 of 200 questions labelled, the first 50 by both people. Agreement: complexity kappa 0.53, needs a search -0.07 (no better than chance).
- CERO's classifier does not match the labels: balanced accuracy 0.50 on search, average error 0.38 on complexity (always saying 0.5 gives 0.19). 145 of the 200 questions were in its training half.

**Left for the team**: the report and the demo.

## Models chosen, 1 January 2027

- All four slots are filled with models on NVIDIA's free hosted API. Reasons and open points: `docs/model_choice.md`.
- On the team's laptop, small, medium and large all answer with log-probabilities in under a second. The judge passed later the same day.
- GLM-5.3-Flash was the first large model but timed out. `find-large` tried five; only Nemotron 3 Ultra answered, so it now fills the slot.
- `check-models` says what it waits for and gives up after two tries.
- Local energy: CodeCarbon also counts a readable graphics card. It stays in the total, and the label, `measure-local` and the docs now say so.
- The nine ideas discussed on this day (monitor page, energy modes and others) were declined. Nothing from them was built.

## Part B started, 1 January 2027

- All four models pass `check-models` on the laptop. 400 practice questions collected, laptop energy measured (hardware counters).
- The first tuning saved 34% and would probably have failed the quality rule. With the team's yes, five things changed: always search is now an option, a model worse than a cheaper one is left out, each classifier has its own routing table, 20 confidence cut-offs, and tuning uses the strict quality rule of the final test. Replayed on the same answers: 51%.
- Losses, plainly: medium answers worse than small, skipping the search does not pay, HyDE does not pay, and complexity ratings are weak.
- The team's guide accepts an F1 drop of up to 3 points.

- **Frozen on the laptop on 1 January 2027, 18:28 UTC**, before any test question was run: small and large, always search, classifier A with the per-question predictor, no HyDE. F1 0.921 on practice questions, worst case -0.028, 51% saved. The files are in `artifacts/`. Nothing in `artifacts/` or `config/` may change now.

## Part A, 29 December 2026: finished

**Works**
- Datasets, seeded splits and saved query IDs: HotpotQA 400 dev and 500 test questions (8,741 passages), MS MARCO 300 dev and 500 test (50,000 passages).
- Search: BM25, dense, hybrid and title filter, with real dev results.
- Local energy per stage with CodeCarbon.
- Classifiers A and B, HyDE, router (table and per-query version), confidence, escalation, cache, replay, statistics, sensitivity. **Tested with fake models inside `tests/` only.** They have never run with a real model.
- Website: all five pages, checked in Chrome at desktop and phone width. Without models it shows real search results and "No model configured".
- `data/to_label.csv`: 200 questions for hand labels (finished on 2 January 2027).

**Real numbers so far** (details in `docs/results_summary.md`)
- HotpotQA fact recall@5: BM25 0.769, dense 0.919, hybrid 0.918.
- MS MARCO nDCG@10: BM25 0.514, dense 0.696, hybrid 0.641. Dense beats hybrid.
- The title filter made results worse, so it is off.
- One hybrid search: 0.179 mWh, estimated from CPU load on a cloud machine, not on our laptop.

**Not done or not checked**
- `start_cero.bat` and the setup steps have not been run on Windows yet, only on Linux.
- Local energy on the laptop: run `measure-local` there.
- Test-split search results wait until settings are frozen.

