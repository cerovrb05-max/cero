# CERO: Carbon and Energy Routing Optimizer

CERO is our B.E. major project. Large AI language models give good answers but use a lot of energy. Small ones use little energy but make more mistakes. CERO usually asks a small model first and moves to a large one only when the small one seems unsure. For every question it records the answer quality, time, cost, energy and carbon.

**Our question:** does this use less energy than always using the large model, after paying for CERO's own extra work, while the answers stay almost as good?

**Our answer: yes, on our test.** On 500 questions that we had not used before, CERO used about **44% less model energy** (an estimate). Its answer score was 0.706, against 0.710 for always using the large model. The result also has weak points, and we list them [below](#where-the-result-falls-short).

![Two bar charts. Answer quality is almost the same for CERO and always large. CERO uses 14.4 mWh per question and always large 25.8 mWh.](docs/charts/main_result.png)

## How CERO works

```
question → rate it → search → choose a model → answer → sure enough? → log everything
                                    ↑                        │ no
                                    └──── larger model ──────┘
```

1. **Rate the question.** A small program on our laptop (logistic regression on a BGE-small embedding, which is a list of numbers that stands for the meaning) estimates how complex the question is.
2. **Search.** Hybrid search finds the five best passages. It combines BM25 (same words) with dense search in FAISS (similar meaning).
3. **Choose a model.** The router gives each model a score from its expected quality and energy, and takes the best one.
4. **Answer and check.** The model reports how sure it is of each word it writes (log-probabilities). If the average is too low, CERO asks the large model.
5. **Log.** Model energy is estimated with EcoLogits. Laptop energy comes from CodeCarbon. We never mix the two in one column.

The models are Nemotron 3.5 Lightning 30B (small), Nemotron 3.5 Super VL 120B (medium) and Nemotron 3 Ultra 550B (large), on NVIDIA's free API. More detail: [docs/architecture.md](docs/architecture.md).

## Main results

F1 is answer quality from 0 to 1. Energy is per question. "Worst case" is the bad end of the 95% range for the change in F1 against always large.

| Way of working | F1 | Worst-case change | Within our 3-point limit | Model energy (estimated) | Laptop energy |
|---|---|---|---|---|---|
| Always large | 0.710 | | | 25.793 mWh | 0.5412 mWh |
| Always medium | 0.685 | -0.047 | No | 1.804 mWh | 0.5412 mWh |
| Always small | 0.672 | -0.063 | No | 0.421 mWh | 0.5412 mWh |
| Static routing (fixed limits) | 0.676 | -0.056 | No | 2.252 mWh | 0.5414 mWh |
| **CERO** | **0.706** | **-0.013** | **Yes** | **14.374 mWh** | **0.5416 mWh** |

![CERO's worst case is 1.3 points below always large. Medium, small and static routing go past the limit of 3 points.](docs/charts/quality_rule.png)

All tables and charts: [docs/results_summary.md](docs/results_summary.md).

## How we meet the three objectives of our synopsis

| Objective | What we built | Result | What falls short |
|---|---|---|---|
| **1. Monitoring framework:** measure and estimate the energy and carbon of LLM queries in real time | Every question is logged with its model energy, laptop energy, carbon, time and cost. The website shows them as soon as the answer arrives | **Met, with limits.** Model energy is calculated for each question. On our laptop, the processor's energy is read from hardware counters | Model energy is an estimate, because we cannot measure NVIDIA's computers. Laptop energy is an average measured in advance, because one search is too short to measure. RAM is estimated |
| **2. Adaptive routing:** choose the model by complexity, estimated footprint and required quality | A router that weighs expected quality against estimated energy, with a minimum quality, plus a confidence check that moves to a larger model | **Partly met.** Routing works: 50% of answers came from the small model and 50% from the large one | The complexity ratings are weak and do not match ratings by people. Mostly the small model's confidence decides. The router uses energy only. For hosted models we use one carbon value per kWh, so carbon would rank them the same way |
| **3. Impact reduction:** cut unnecessary energy and carbon while keeping the target quality | A success rule fixed before the test: F1 may drop by at most 3 points, even in the worst case | **Met on our test.** 44% less model energy and 43% less carbon in total. F1 fell by 0.4 points, 1.3 in the worst case | Always medium uses far less energy, but breaks the 3-point rule |

## Where the result falls short

- **Always medium is far cheaper.** It needs about an eighth of CERO's model energy. CERO's F1 is 2.0 points higher, but this lead is not statistically clear. Medium loses only because we fixed the 3-point limit in advance.
- **CERO is slower** than always using the large model: 1.01 against 0.86 seconds on average.
- **Scores fell from practice to test** (large: 0.915 to 0.710). We can explain about a third of the fall.
- **Rating the question first did not work well.** Against 200 questions rated by two people from our team, CERO's ratings are no better than a fixed answer.
- **Model energy is an estimate.** We repeated the test with the estimates halved and raised by half. CERO passed in all 27 combinations.

All limits: [docs/limitations.md](docs/limitations.md).

## Our main decisions

| What we chose | What else we could have done | Why |
|---|---|---|
| Fix the success rule before the test | Judge the results afterwards | So that we could not bend the rule to fit the result |
| NVIDIA's free API | Groq, OpenRouter, paid APIs | Groq does not return log-probabilities, OpenRouter allows only 50 free requests a day, and we have no budget |
| Always search | Skip the search for easy questions | Skipping saved about 0.5 mWh but lowered the small model's F1 from 0.85 to 0.55 |
| Only small and large in CERO | Use medium as a step in between | Medium answered worse than small on practice questions (0.77 against 0.86) |
| Rate questions on the laptop | Ask the small model to rate them | The small model's rating cost about 1.5 mWh per question and gave no clear gain |
| No changes after the test | Improve the settings and test again | The test questions had been seen, so a second try would not be fair |

The full story, with every decision and its reasons, is in the [project log](docs/project_log.md).

## Documents

| Document | What is in it |
|---|---|
| [project_log.md](docs/project_log.md) | What we did, found and decided, in date order |
| [results_summary.md](docs/results_summary.md) | All results, with tables and charts |
| [limitations.md](docs/limitations.md) | What our results cannot show |
| [deviations.md](docs/deviations.md) | Where we differ from our synopsis, and why |
| [architecture.md](docs/architecture.md) | How the program is built |
| [model_choice.md](docs/model_choice.md) | Which AI models we use, and why |
| [energy_method.md](docs/energy_method.md) | How we measure and estimate energy and carbon |
| [labelling_guide.md](docs/labelling_guide.md) | How we rated 200 questions by hand |
| [PROGRESS.md](PROGRESS.md) | Short status of each part |

We built CERO with the help of an AI coding assistant (Claude). Our instructions to it are in [docs/build_prompt.md](docs/build_prompt.md).

---

## Quick start on Windows

1. Install [Python 3.11](https://www.python.org/downloads/windows/).
2. Download this repository (**Code > Download ZIP**) and unzip it, or clone it.
3. Double-click `start_cero.bat`. The first run installs packages, downloads the data and builds the HotpotQA index. Then the website opens at http://localhost:8000.

MS MARCO search and local energy need two more commands, `build-index` and `measure-local`, shown below.

## Show the results on another computer

The results are part of the download, so no key and no new model calls are needed. Follow the quick start above, then open **Comparison** and **Sensitivity**. They show the final test from our laptop.

To ask new questions, that computer also needs a key: see [Add your API key](#add-your-api-key). Laptop energy for new questions shows as "not available" until you run `measure-local` there.

## Set up step by step

In PowerShell, inside the project folder:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m cero prepare-data
.venv\Scripts\python -m cero build-index
.venv\Scripts\python -m cero measure-local
.venv\Scripts\python -m cero serve
```

Then open http://localhost:8000. On macOS or Linux, use `python3.11 -m venv .venv` and `.venv/bin/python` instead.

- `prepare-data` downloads HotpotQA and part of MS MARCO from Hugging Face.
- `build-index` embeds about 59,000 passages on the CPU once and saves the result. It took about 20 minutes on a 4-core cloud machine. Add `--dataset hotpot` for the smaller one only.
- `measure-local` measures local energy on **this** computer. Close other programs first. Until you run it, the site shows local energy as "not available". On Windows 11, CodeCarbon can often read the processor's own energy counters. Otherwise it estimates from CPU load, and CERO labels the result that way.

Do not run CERO in Docker, because CodeCarbon then cannot see the hardware properly.

## Add your API key

We have already chosen the models: [docs/model_choice.md](docs/model_choice.md). They need one free key.

1. Sign in at https://build.nvidia.com and create an API key. It starts with `nvapi-`.
2. In the project folder, run `copy .env.example .env`, then `notepad .env`.
3. Paste the key straight after `CERO_API_KEY=` and save. Never put it in chat or in git.
4. Run `.venv\Scripts\python -m cero check-models`.

To use other models, see [docs/adding_models.md](docs/adding_models.md).

## How we ran the evaluation

We ran these steps in order with `.venv\Scripts\python -m cero <command>`:

| Step | Command | What it does |
|---|---|---|
| 1 | `check-models` | Tests each slot. We settled the models before going on |
| 2 | `collect --split dev` | Shows the number of calls and the time, asks, then runs. Resumable |
| 3 | `train` | Fits the local classifier and the router. Prints the most that routing could save |
| 4 | `measure-local` | Again, to add the new local stages |
| 5 | `tune` | Picks weights and thresholds on dev data |
| 6 | `freeze`, then `git commit` | Locks the settings. Test data stays blocked until this is done |
| 7 | `collect --split test`, `evaluate`, `sensitivity` | The final results |
| 8 | `hyde-retrieval --split test`, `live-check`, `export-cache` | HyDE comparison, replay check, and the file that lets others reproduce the results |

`reproduce` rebuilds the evaluation from the stored answers, without a key. **Do not run it just to look at the results.** It replaces the files in `results/`. On a computer without its own `measure-local` run, laptop energy is missing, so the success test shows "undecided". To get the original files back, download the project again.

## Tests

`.venv\Scripts\python -m pytest -q`. Fake models exist only inside `tests/`.

## Data and terms

- **HotpotQA** (distractor setting), by Yang et al., licensed CC BY-SA 4.0. `data/to_label.csv` contains 200 of its questions.
- **MS MARCO**: Microsoft provides it for non-commercial research only, "as is" and without any licence to the underlying text. Its passages are not stored in this repository. See https://microsoft.github.io/msmarco/Notice
- Dataset versions and the chosen query IDs are saved in `data/splits/`.
- Chart.js (MIT licence) is stored in `cero/web/static/vendor/`.
