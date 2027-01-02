# Architecture

This page shows how our program is built and why we built it this way.

```
question
  └─ 1 classify ──── A: logistic regression on the query embedding (local)
  │                  B: small model returning JSON
  └─ 2 search ────── BM25 top 50 + dense top 50 → rank fusion → optional title filter → top 5
  └─ 3 HyDE ──────── only if complex, very short, or the first search looks weak
  └─ 4 route ─────── wq(1-quality) + we·energy + wl·latency + wc·cost, above a minimum quality
  └─ 5 answer ────── mean token log-probability below the threshold → next larger model
  └─ 6 log ───────── one row per query, one per model call
```

In plain words: CERO rates the question, searches for passages that may help, gives each model a score from its expected quality and energy, asks the best one, and asks a larger model if the answer looks unsure.

**What our final settings use.** The program can do more than our tuned settings switch on:

| Step | Built | Used in our final settings |
|---|---|---|
| Classify | A (on the laptop) and B (small model) | A |
| Search | Can be skipped for easy questions | Always searches |
| Title filter | Yes | Off |
| HyDE | Yes | Never used on our 500 test questions |
| Route | Weights for quality, energy, time and cost | Quality 0.7, energy 0.3, time and cost 0 |
| Models | Small, medium, large | Small and large |

Why each of these was chosen is in the [project log](project_log.md#7-second-settings-then-locking-them).

| File in `cero/` | Job |
|---|---|
| `pipeline.py` | The steps above. Website, evaluation and live check all use it |
| `gateway.py` | Every model call: cache, request rate, retries, spending guard, energy and cost |
| `models/` | The model interface and the OpenAI-compatible adapter |
| `energy.py`, `profiling.py` | EcoLogits estimates, and CodeCarbon batches per local stage |
| `retrieval.py`, `embed.py` | BM25, FAISS, rank fusion, title filter, HyDE vector |
| `classifier.py`, `router.py`, `linear.py` | Both classifiers, the score, the averages table and the per-query predictors |
| `evaluate.py`, `stats.py` | Collecting, training, tuning, freezing, replay, judge, sensitivity, bootstrap |
| `retrieval_eval.py` | Search comparison that needs no model |
| `data.py` | Datasets, splits, label sheet |
| `web/` | The FastAPI website |

## Our design choices, and why

- **The evaluation uses the same code as the website.** We store every model reply and play it back ("replay"). The only difference is that replay reads from the store and never from the network. We could have written a separate evaluation script, but then the two could slowly drift apart. `live-check` tests that both give the same answers.
- **We ask each model only once per question.** Each question gets one classification, one HyDE passage, and an answer from each of the three models without passages, with plain search and with HyDE search. That makes 11 calls. After that we can compare any settings without new calls, which saves time and the provider's energy.
- **The program enforces the freeze.** Test data stays locked until thresholds, models and settings are fixed and fingerprinted (hashed). Any later change blocks the test commands. We did not want to depend on our own discipline.
- **Practice data decides which parts are used.** Training leaves out a model that clearly answers worse than a cheaper one (95% interval below zero). Tuning decides whether skipping the search, HyDE, and each classifier pay off. We could have switched everything on because our synopsis names it, but some parts cost more than they give.
- **Tuning uses the same quality rule as the final test.** The bad end of the F1 range must stay within the limit, not just the average.
- **Trained parts are JSON files** in `artifacts/`. Anyone can read them, and they are safe to share, unlike Python's usual "pickle" files, which can run code when opened.
- **Missing is not zero.** If one part of a total is unknown, the total is unknown. A zero would look like a real, very good value.

## Where data is stored

- `data/cero.db` (SQLite) holds the stored replies, logs and energy measurements.
- `results/*.json` holds what the website shows.
- `data/mlflow.db` (MLflow) keeps a local history of our runs.
