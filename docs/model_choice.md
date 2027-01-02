# Which AI models we use, and why

We chose our models on 1 January 2027. All four run on NVIDIA's free hosted API (a way for our program to ask models over the internet) with one key.

| Slot | Model | Total / active parameters | Estimated energy, 10 / 150 output tokens |
|---|---|---|---|
| small | `nvidia/nemotron-3.5-lightning-30b-a3b` | 30B / 3B | 0.83 / 12.5 mWh |
| medium | `nvidia/nemotron-3.5-super-vl-120b-a12b` | 120B / 12B | 3.76 / 56.4 mWh |
| large | `nvidia/nemotron-3-ultra-550b-a55b` | 550B / 55B | 46.8 / 702 mWh |
| judge | `qwen/qwen4-35b-a3b` | 35B / 3B | not part of the comparison |

Parameters are the internal numbers of a model, in billions (B). These models use only a part of them for each word, the "active" ones.

Each step up costs about 4.5 and 12.4 times more estimated energy for the same number of tokens (EcoLogits 0.12.0, calculated by CERO's own code). We wanted clear steps like these. If two models cost about the same, choosing between them cannot save anything.

## What we needed from the models

1. **Free to use**, because we have no budget.
2. **Log-probabilities.** The model must report how sure it is of each word. CERO uses this to decide when to ask the large model.
3. **A published size**, because the energy estimate depends on it.
4. **Hidden "thinking" that can be switched off.** Thinking tokens count as output and would distort energy, time and confidence.

## Why this provider

| Provider | Why we chose it or not |
|---|---|
| **NVIDIA** | Free without a card, offers several sizes at one address, and returns log-probabilities |
| Groq | Does not return log-probabilities ([its docs](https://console.groq.com/docs/api-reference)) |
| OpenRouter | Its free tier allows 50 requests a day, and we needed about 10,000 |

## How we settled on the large model

GLM-5.3-Flash was our first pick, because others reported that free accounts are refused Nemotron 3 Ultra. On our key it was the other way round. We ran our command `find-large` on our laptop on 1 January 2027:

| Model | Result |
|---|---|
| `nvidia/nemotron-3-ultra-550b-a55b` | 3 of 3 answers, 0.4 s each, log-probabilities, no thinking |
| `z-ai/glm-5.3-flash`, `thinkingmachines/inkling-2-small`, `stepfun-ai/step-5-preview`, `minimaxai/minimax-m3.1-flash` | no reply within 60 s |

So we took the only one that worked.

## Why a separate judge

The judge grades how well an answer fits the question. The large model could have done this, but it would then grade its own answers. Our judge comes from a different family (Qwen).

## What we checked on our key

| Point | Small | Medium | Large | Judge |
|---|---|---|---|---|
| Answers, with log-probabilities | yes, 0.76 s | yes, 0.38 s | yes, 0.4 s | passed later the same day |
| Thinking switched off | yes | yes | yes | passed later the same day |

These were a few short questions, not a load test.

## Risks we accept

- Others report that Ultra [is refused on their accounts](https://forums.developer.nvidia.com/t/nemotron-3-ultra-550b-api-returns-404-function-not-found-despite-model-being-listed/394077) or [answers and later hangs](https://github.com/OpenFooty-Data-Engine/OpenFooty-Autonomous-Agents/pull/637). If it stops, CERO stops and can resume. It never swaps a model by itself. Changing a model later means starting our results again.
- The three sizes come from one family (Nemotron 3 and 3.5), so our results may not hold for other families.
- All three model cards list HotpotQA, our question set, as training data ([what this means](results_summary.md#why-scores-fell-from-practice-to-test)). We found this out after the test.

## Terms

It is a trial service for evaluation, not production. NVIDIA may use what we send, so we send only the public question sets and harmless questions. The prices in `config/models.yaml` are what DeepInfra charges for the same models. They are reference prices that nobody pays here.
