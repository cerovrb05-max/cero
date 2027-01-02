# Differences from our synopsis

While building CERO we learned things that we did not know when we wrote the synopsis. This page lists every place where the project differs, and why.

| Our synopsis | What we did | Why |
|---|---|---|
| OpenAI and Anthropic APIs | Four open-weight models on NVIDIA's free hosted API ([why](model_choice.md)) | We have no budget for paid APIs. CERO also needs log-probabilities (how sure the model is of each word) and published model sizes |
| Classifier in phase 2, retrieval in phase 3, models profiled in phase 1 | First everything that needs no model (Part A), then measuring the models, training and tuning (Part B) | We could start before we had chosen the models |
| A demo application is not specified | A website served by FastAPI | We wanted a website that we can show to examiners |
| Router uses "live readings" | Router uses averages from practice questions, or a prediction per question if that does better | The energy of hosted models cannot be read live, only estimated |
| Fine-tuned classifier or LLM as classifier | We built both and compared them on accuracy and energy | The LLM version may cost more than it saves |
| MS MARCO listed next to HotpotQA for answers | MS MARCO tests search only. HotpotQA tests answers | Our MS MARCO marks tell which passage is right, not the short answer |
| FAISS or ChromaDB | FAISS | One is enough |
| Fig 5.1 shows a "Measured CO2e" flow for the whole platform | Only the energy of our laptop's processor is measured, from hardware counters | Model energy can only be estimated |
| Compared with: large only, medium only, static | Also small only, and CERO with always-on search | This shows how much comes from routing and how much from skipping search |
| Search only when needed | CERO always searches. Our practice questions chose this | Skipping saved about 0.5 mWh per question but lowered the small model's F1 from 0.85 to 0.55. EcoLogits also ignores input tokens, so the energy of reading passages is not counted |
| Three sizes, one step up at a time | CERO uses small and large only | Medium answered worse than small on practice questions (F1 0.77 against 0.86). It stays in the comparison |
| Complexity decides which model answers | Mostly the small model's confidence decides, after it has answered | The complexity ratings were too weak on practice questions. Our hand labels later confirmed this |
| Fig 7.1 lists a privacy constraint in phase 4 | Not built | The text of our synopsis never describes it. We need to remove it from the figure or explain it |

# Differences from our build instructions

- **Where MS MARCO comes from.** We use the official v2.1 question-answering files, which contain the candidate passages for each query and the marks of human judges. The official passage-ranking set was made from the same data. Our choice avoids a download of several gigabytes and still gives realistic wrong passages. The practice queries come from the first of seven training files.
- **The synopsis itself is not on GitHub**, because this repository is public and the synopsis contains student numbers.
