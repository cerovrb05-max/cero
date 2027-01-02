# CERO: Carbon and Energy Routing Optimizer

CERO answers each question with the smallest language model that is good enough. It searches for background text before answering, moves to a larger model when confidence is low, and logs quality, latency, cost, energy and carbon for every query.

**The question it tests:** does this use less energy than always using the large model, after paying for its own overhead, without an unacceptable drop in answer quality? "No" or "only sometimes" are valid answers.

What was done, decided and why: [docs/project_log.md](docs/project_log.md). Current state and real numbers: [PROGRESS.md](PROGRESS.md) and [docs/results_summary.md](docs/results_summary.md).

## Quick start on Windows

1. Install [Python 3.11](https://www.python.org/downloads/windows/).
2. Download this repository (**Code > Download ZIP**) and unzip it, or clone it.
3. Double-click `start_cero.bat`. The first run installs packages, downloads the data and builds the HotpotQA index. Then the website opens at http://localhost:8000.

MS MARCO search and local energy need two more commands, `build-index` and `measure-local`, shown below.

## Show the results on another computer

The results are part of the download, so no key and no new model calls are needed. Follow the quick start above, then open **Comparison** and **Sensitivity**. They show the final test from the team's laptop.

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

The models are chosen and filled in: [docs/model_choice.md](docs/model_choice.md). They need one free key.

1. Sign in at https://build.nvidia.com and create an API key. It starts with `nvapi-`.
2. In the project folder, run `copy .env.example .env`, then `notepad .env`.
3. Paste the key straight after `CERO_API_KEY=` and save. Never put it in chat or in git.
4. Run `.venv\Scripts\python -m cero check-models`.

To use other models, see [docs/adding_models.md](docs/adding_models.md).

## Run the evaluation (after adding models)

Run these in order with `.venv\Scripts\python -m cero <command>`:

| Step | Command | What it does |
|---|---|---|
| 1 | `check-models` | Tests each slot. Agree on the three models before going on |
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
