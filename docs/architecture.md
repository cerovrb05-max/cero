# Architecture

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

## Design choices

- **Replay is the real pipeline.** A cache-only gateway replaces the network, so the evaluation cannot drift from the website. `live-check` tests this.
- **Calls are collected once.** Each question gets one classification, one HyDE passage, and an answer from each tier with no context, plain search and HyDE search: 11 calls.
- **Freezing is enforced.** Test data stays locked until thresholds, models and settings are hashed and committed. Any later change blocks the test commands.
- **Practice data decides which parts are used.** Training leaves out a model that clearly answers worse than a cheaper one (95% interval below zero). Tuning decides whether skipping the search, HyDE, and each classifier pay off.
- **Tuning uses the same quality rule as the final test:** the pessimistic end of the F1 interval must stay within the margin, not just the average.
- **Trained parts are JSON** in `artifacts/`, readable and safe to commit.
- **Missing is not zero.** If one part of a total is unknown, the total is unknown.

Storage: `data/cero.db` (SQLite) holds the response cache, logs and energy profiles. `results/*.json` holds what the website shows. MLflow keeps a local history of runs in `data/mlflow.db`.
