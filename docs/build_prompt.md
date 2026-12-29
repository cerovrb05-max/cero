# Build CERO

You are the lead engineer on CERO (Carbon and Energy Routing Optimizer), our B.E. major project. Build the whole working system in this repository, ending in a website we can demo to examiners.

Our synopsis is at `docs/report.pdf`. Read it fully first, including the diagrams. Where this prompt is more specific, follow this prompt and record the difference in `docs/deviations.md`.

## What CERO does

For each query: classify it, retrieve context only if needed, route it to the smallest good-enough model (small, medium or large), escalate if confidence is low, and log quality, latency, cost, energy and carbon.

**The question the project must answer:** does CERO use less energy than always using the large model, after paying for its own overhead (classifier, retrieval, HyDE, escalation), without an unacceptable drop in answer quality? A clear "no" or "only sometimes" is a valid result.

## Honesty rules (most important)

1. Never invent data, numbers, citations, labels or results. No mock values in the website or report outputs. Mocks are allowed only inside tests. Until real models are added, anything that needs them shows "no model configured", never a sample answer or number.
2. Keep two energy figures in separate columns, never merged or swapped:
   * **Local** (embedding, search, any local classifier): CodeCarbon. Log the CPU backend it used. Call CPU energy "measured" only if it came from hardware counters; otherwise call it "estimated from CPU load". RAM power is normally an estimate, so label it that way.
   * **API** (all calls to hosted models): always "estimated", using EcoLogits.

   If we later run a model on our own machine, its energy is local and goes through CodeCarbon.
3. If a test fails, or CERO is worse than a baseline, say so plainly.
4. Never tune on the test split. Fix all thresholds, weights and the quality margin, and commit them, before the first test run.
5. Check current documentation or installed source before using CodeCarbon, EcoLogits or any model provider's API. The facts marked "checked" below were true in December 2026, so confirm them for the versions you install and pin those versions.

## Stack (keep it simple)

Python 3.11, FastAPI, SQLite, FAISS, rank_bm25, scikit-learn, BGE-small embeddings on CPU, CodeCarbon, EcoLogits, MLflow (local), pytest. Settings in YAML, secrets in `.env` (git-ignored, with an `.env.example`), fixed random seeds.

The website is served by the same FastAPI app: HTML templates, CSS and a little JavaScript, with a chart library stored in the repo. No separate frontend build step.

No login, no job queue, no GPU. Run natively, not in Docker, so CodeCarbon can see the hardware.

## Models: three empty slots for now

We have not chosen a provider or models. Do not choose for us, and do not tie the code to any provider. Build three slots, `small`, `medium` and `large`, plus an optional `judge`, that we fill in later by editing `config/models.yaml` and `.env`, with no code changes.

Each slot holds: provider type, base URL, model ID, name of the API key variable, where it runs (API or local), total and active parameters with their source, reference price with source and date, and generation settings. Leave them empty, with a comment explaining each field.

Build:

* One common model interface, with a first adapter for OpenAI-compatible APIs, since many hosted and local servers offer one. A different kind of provider should need only one new adapter file.
* A `check-models` command that tests each filled slot: it responds, returns log-probabilities for the answer tokens, reports token counts, and gets a real energy estimate. It prints model ID, parameters and estimated energy for a 10-token and a 150-token answer, and says clearly what is missing.
* `docs/adding_models.md`: step-by-step instructions for filling the slots, with the advice below.

Advice for choosing the models:

* The three must differ clearly in **estimated energy**, not only in size. (Checked: EcoLogits 0.12 gave an 8B and a 30B dense model similar energy, because it assumes each fits on one GPU.)
* They need log-probabilities, because confidence depends on them.
* Prefer open-weight models with published parameter counts. If EcoLogits does not know a model, pass its parameters through a documented method. Do not rely on automatic tracking to recognise a provider's model IDs.
* Prefer models without hidden reasoning, or turn reasoning off. Reasoning tokens count as output tokens and would distort energy, latency and confidence.
* Run all three the same way, all through an API or all locally, so their energy figures are comparable.
* The judge should come from a different family, so the large tier does not grade itself. If the judge slot is empty, use the large model and list the bias as a limitation.

Rules for every provider:

* Spend no money without asking me.
* Make the request rate configurable, back off on HTTP 429, and make every run resumable.
* Cache every response with provider, model ID, full prompt, settings, tokens, log-probabilities, latency and timestamp. Never repeat a cached call.
* Never swap a model silently. If one stops responding, stop and tell me. If we change a slot, results from the old and new model must not be mixed.
* Record model latency without rate-limit waits, and say when it comes from shared servers.

**Cost:** record actual spend. Also compute a reference cost per call from the price in the slot, labelled "reference price, not paid" when we paid nothing. If any of the three has no published price, set the cost weight to 0 and say so.

## Energy and carbon method

* EcoLogits (checked in 0.12) estimates from **output tokens and model size only**. Input tokens do not change the result, so long retrieved context looks free. State this wherever retrieval energy is discussed. Log input tokens too.
* It also assumes a GPU type, precision and batch size that may not match the provider's servers. List its assumptions in `docs/energy_method.md`.
* CodeCarbon samples every 15 seconds by default, far longer than one local search. Measure each local stage by running it over many queries, long enough for several samples, and divide by the count. Label the result "batch average per query".
* Never measure local energy while waiting for the API, because that would count an idle laptop.
* Carbon is energy times grid intensity. Use two values in config, each with a source: our local grid (India) for local energy, and a stated assumption for API energy, since we may not know where the provider's servers are (default: world average).
* Carbon here means electricity use only. If EcoLogits also reports hardware manufacturing impact, keep it in a separate column.
* The router uses energy, not energy plus carbon, so the same thing is not counted twice.

## Pipeline

1. **Classifier.** Outputs `complexity` (0 to 1) and `retrieval_dependence` (0 to 1). Build two and compare them on dev data:
   * A: a small local model (logistic regression on the BGE query embedding).
   * B: the model in the small slot, returning JSON.

   Use the one with the better accuracy-for-energy trade-off. B may cost more energy than it saves, since its JSON can be longer than the answer. Count the classifier's energy either way.
2. **Retrieval, only if needed.** BM25 top 50 plus dense top 50, combined with reciprocal rank fusion, then metadata filter, then top-K. Filter only on fields the data really has (dataset and article title). If the filter does not help on dev, leave it off and say so.
3. **HyDE.** Only if the query is complex or ambiguous, or first-pass relevance is below a threshold. Use the small model. Log why it ran and count its extra call.
4. **Router.** For each tier, score `wq*(1 - quality) + we*energy + wl*latency + wc*cost`, normalised with ranges fixed on dev. Discard tiers below the minimum quality, then pick the lowest score. If none qualifies, use large.
   * Start with quality, energy, latency and cost as dev averages per tier and complexity bucket.
   * Averages alone make the router a fixed lookup table, almost the same as static routing. So also build a per-query version: a small logistic regression per tier that predicts whether that tier will answer correctly, from the query embedding, complexity and retrieval scores. Keep it only if it beats the table on dev.
5. **Confidence.** Mean log-probability of the answer tokens. Below the threshold, escalate one tier, at most up to large. Tune one threshold per tier on dev, and show how well confidence separates right from wrong answers. Count the energy of every attempt, not only the last.
6. **Logging.** One row per query and one per model call, so retries, HyDE, classification and escalation all add up in the totals.

## Data

* **HotpotQA (distractor setting).** Build the corpus from its context paragraphs. Metrics: Exact Match, F1, answer relevance, and retrieval recall on supporting facts.
* **MS MARCO passage ranking.** A fixed, seeded subset that fits on a laptop and always includes the relevant passages. Metrics: Recall@K, MRR@10, nDCG@10. State that subset scores are easier than, and not comparable with, public leaderboards. Check the dataset's terms and note them in the README.
* **Splits.** Take dev queries from the official training sets and test queries from the official labelled validation/dev sets. Divide dev into "fit" (train the small models) and "tune" (choose thresholds and weights). Save the query IDs in the repo.
* **Size.** Configurable. Start with 400 dev and 500 test HotpotQA queries. Before each large run, print the number of API calls and the expected time at the current rate limit.

**Labels**

* Train on labels that come from real runs, not opinions. Run each dev query on all three tiers, with and without retrieved context. Complexity comes from the smallest tier that answered correctly; retrieval need comes from whether the small model was correct without context.
* Create `data/to_label.csv` with 200 dev queries, sampled across HotpotQA's own question types and difficulty levels, for our team to label by hand as an independent check. This needs no model, so make it early. Include a one-page labelling guide, and have two people label at least 50 of the same queries so we can report agreement.
* Keep building while we label. Do not report accuracy against human labels, or final results, until it is done.

## Evaluation

**Strategies:** large only, medium only, small only, static routing (fixed complexity cut-offs, no optimisation, no escalation), and CERO.

* The three fixed-model strategies always retrieve with plain hybrid search, with no classifier and no HyDE.
* Static routing and CERO pay for their own classifier, HyDE and escalation.
* Also run CERO with always-on plain retrieval, so we can see how much of any saving comes from routing and how much from skipping retrieval.
* MS MARCO tests retrieval, not routing. Compare BM25, dense, hybrid, hybrid with conditional HyDE, and hybrid with HyDE always on.

**Replay.** Run each test query once per tier for each context a strategy needs, cache the outputs, and replay the strategies on the cache. Also run a small live end-to-end check and report any mismatch.

**Report for each strategy:** quality, answer relevance, mean and p95 latency, reference cost, local energy, API energy, carbon per query and in total, carbon saved against large only, escalation rate, and share of queries per tier. Log judge energy separately as evaluation overhead.

**Statistics.** Give 95% confidence intervals using a paired bootstrap over queries. Do not call a difference real if its interval includes zero.

**Success test, fixed before the test run:** CERO succeeds if its API energy is lower than large only, that saving is bigger than the extra local energy it uses, and its F1 is at most 3 points lower. For the F1 condition, use the pessimistic end of the interval. Put the 3-point margin in config; I will confirm it with the plan.

**Sensitivity analysis (replay only, no new calls):**

* Router weights: several clearly listed settings, shown as a quality against energy chart.
* Energy estimates: scale each tier independently by 0.5, 1.0 and 1.5 (27 combinations). Report where the conclusion holds and where it flips.

## Website

A clean, responsive site that runs on our laptop at `localhost`:

1. **Ask:** enter a query and see the answer, with each decision in order: classification, retrieval and sources, HyDE and why, tier scores, confidence, escalation, energy and carbon.
2. **Query log:** searchable and filterable, with a detail page per query and CSV export.
3. **Comparison:** all strategies side by side, with charts and confidence intervals.
4. **Sensitivity:** the weight and energy-scaling results, showing where the conclusion flips.
5. **Method and limits:** how each number is produced, in plain language.

Label every energy value with how it was obtained and every cost as actual spend or reference price. Show clear loading, empty and error states, including "no model configured" and "rate limited, retrying". Keep the API key on the server and treat model output as untrusted text. The Ask page must use the same pipeline code as the evaluation. Open every page in a browser and check it before calling it done.

Do not deploy it publicly.

## Order of work

**Part A: everything that needs no model. Do this now.**

1. Setup, datasets, splits, CodeCarbon, logging tables, model slots, `check-models` and `data/to_label.csv`
2. Retrieval: BM25, dense and hybrid, with real MS MARCO and HotpotQA retrieval results on dev data, and local energy
3. Code for classifier, HyDE, router, confidence, escalation, caching, replay and statistics, tested with mocks inside tests only
4. The full website, showing real retrieval results, and "no model configured" where a model is needed

Then stop and give me a short report: what works, real numbers so far, and exactly what I need to put in the model slots.

**Part B: after I fill the slots.**

5. Run `check-models`, show me the results, and wait for my approval of the three models
6. Dev profiling. Then estimate the most CERO could save if it always picked the best tier. If that is less than its overhead, stop and tell me.
7. Train the classifier and router, tune HyDE and thresholds, then freeze all settings
8. Baselines, final evaluation, sensitivity analysis, live check and documents

This order differs from the synopsis so that work can start before the models are chosen. Record that in `docs/deviations.md`.

After each step: run the tests, commit, add a short entry to `PROGRESS.md` (what works, what does not, real numbers so far), and carry on. Apart from the stops above, stop and ask me only when:

* a model stops responding or stops returning log-probabilities
* something would cost money
* a library cannot do what this prompt needs

## Done means

Part A is done when a fresh clone runs, all tests pass, the website works with empty slots, and filling the slots needs no code change. The whole project is done when:

* A fresh clone runs using only the steps in `README.md`
* All tests pass, including tests for metrics, rank fusion, routing, escalation and energy totals
* One command reproduces the full evaluation from cached outputs
* Every query has quality data where available, latency, reference cost, both energy columns and carbon
* `docs/` has: architecture, energy method, limitations, deviations from the synopsis, and a results summary built only from real runs

Limitations must include: API energy is an estimate that ignores input tokens; server location may be unknown; latency may come from shared servers; cost may be a reference price; retrieval scores come from a subset; and any judge bias.

Save the honesty rules, key decisions and common commands in a short `CLAUDE.md` so they apply in later sessions.

## Start

Read the synopsis. Then give me a short plan for Part A and a list of anything in the synopsis that conflicts with this prompt, and start Part A. Do not ask me for an API key or model names yet. When it is time, keys go in `.env`, never in chat.
