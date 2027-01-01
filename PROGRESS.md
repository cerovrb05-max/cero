# Progress

## Models chosen, 1 January 2027: waiting for an API key

- All four slots are filled with models on NVIDIA's free hosted API. Reasons and open points: `docs/model_choice.md`.
- **No real call has been made yet.** Log-probabilities of the medium model are not confirmed. `check-models` will show them.
- The large model always thinks first. Its thinking tokens are counted in energy and left out of confidence.
- The nine ideas discussed on this day (monitor page, energy modes and others) were declined. Nothing from them was built.

**Next**: create the key, run `check-models`, then Part B.

## Part A, 29 December 2026: finished

**Works**
- Datasets, seeded splits and saved query IDs: HotpotQA 400 dev and 500 test questions (8,741 passages), MS MARCO 300 dev and 500 test (50,000 passages).
- Search: BM25, dense, hybrid and title filter, with real dev results.
- Local energy per stage with CodeCarbon.
- Classifiers A and B, HyDE, router (table and per-query version), confidence, escalation, cache, replay, statistics, sensitivity. **Tested with fake models inside `tests/` only.** They have never run with a real model.
- Website: all five pages, checked in Chrome at desktop and phone width. Without models it shows real search results and "No model configured".
- `data/to_label.csv`: 200 questions ready for hand labels. None are labelled yet.

**Real numbers so far** (details in `docs/results_summary.md`)
- HotpotQA fact recall@5: BM25 0.769, dense 0.919, hybrid 0.918.
- MS MARCO nDCG@10: BM25 0.514, dense 0.696, hybrid 0.641. Dense beats hybrid.
- The title filter made results worse, so it is off.
- One hybrid search: 0.179 mWh, estimated from CPU load on a cloud machine, not on our laptop.

**Not done or not checked**
- `start_cero.bat` and the setup steps have not been run on Windows yet, only on Linux.
- Local energy on the laptop: run `measure-local` there.
- Test-split search results wait until settings are frozen.

**Next (Part B)**: fill the slots (`docs/adding_models.md`), run `check-models`, agree on the models, then collect, train, tune, freeze and evaluate.
