# Differences from the synopsis

| Synopsis | This project | Why |
|---|---|---|
| OpenAI and Anthropic APIs | Four open-weight models on NVIDIA's free hosted API ([why](model_choice.md)) | No budget for paid APIs, and CERO needs log-probabilities and published parameter counts |
| Classifier in phase 2, retrieval in phase 3, models profiled in phase 1 | Everything without a model first (Part A), then profiling, training and tuning (Part B) | Work can start before the models are chosen |
| A demo application is not specified | A website served by FastAPI | Requested by the team |
| Router uses "live readings" | Router uses dev averages, or a per-query prediction if it does better | API energy cannot be read live, only estimated |
| Fine-tuned classifier or LLM as classifier | Both are built and compared on accuracy and energy | The LLM version may cost more than it saves |
| MS MARCO listed next to HotpotQA for answers | MS MARCO tests search only; HotpotQA tests answers | Our MS MARCO labels are for passages, not short answers |
| FAISS or ChromaDB | FAISS | One is enough |
| Fig 5.1 shows a "Measured CO2e" flow for the whole platform | Only local CPU energy can be measured, and only with hardware counters | API energy is an estimate |
| Baselines: large only, medium only, static | Also small only, and CERO with always-on search | Shows how much comes from routing and how much from skipping search |
| Search only when needed | Tuned on practice questions, which chose to always search | Skipping saved about 0.5 mWh per question but lowered small's F1 from 0.85 to 0.55. EcoLogits also ignores input tokens, so the energy of reading passages is not counted |
| Three sizes, one step up at a time | On our models CERO uses small and large only | Medium answered worse than small on practice questions (F1 0.77 against 0.86). It stays in the comparison as a baseline |
| Complexity decides the route | Mostly the small model's confidence decides, after it has answered | The complexity ratings were too weak on practice questions |
| Fig 7.1 lists a privacy constraint in phase 4 | Not built | The synopsis text never describes it. **Remove it from the figure or be ready to explain it** |

# Differences from the build brief

- MS MARCO comes from the official v2.1 question-answering files, which contain each query's candidate passages and the judges' marks. The official passage-ranking set was derived from the same data. This avoids a multi-gigabyte download and gives realistic wrong passages. Dev queries come from the first of seven training files.
- `docs/report.pdf` is not in git, because the repository is public and the synopsis contains student numbers.
