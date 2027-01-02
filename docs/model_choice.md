# Which models, and why

Chosen on 1 January 2027. All four run on NVIDIA's free hosted API with one key.

| Slot | Model | Total / active parameters | Estimated energy, 10 / 150 output tokens |
|---|---|---|---|
| small | `nvidia/nemotron-3.5-lightning-30b-a3b` | 30B / 3B | 0.83 / 12.5 mWh |
| medium | `nvidia/nemotron-3.5-super-vl-120b-a12b` | 120B / 12B | 3.76 / 56.4 mWh |
| large | `nvidia/nemotron-3-ultra-550b-a55b` | 550B / 55B | 46.8 / 702 mWh |
| judge | `qwen/qwen4-35b-a3b` | 35B / 3B | not part of the comparison |

Each step up costs about 4.5 and 12.4 times more estimated energy for the same number of tokens (EcoLogits 0.12.0, calculated by CERO's own code).

## How the large model was settled
GLM-5.3-Flash was the first pick, because many free accounts are refused Nemotron 3 Ultra. On our key it was the other way round. `find-large`, run on the team's laptop on 1 January 2027:

| Model | Result |
|---|---|
| `nvidia/nemotron-3-ultra-550b-a55b` | 3 of 3 answers, 0.4 s each, log-probabilities, no thinking |
| `z-ai/glm-5.3-flash`, `thinkingmachines/inkling-2-small`, `stepfun-ai/step-5-preview`, `minimaxai/minimax-m3.1-flash` | no reply within 60 s |

## Why this API
- It is free without a card, and offers several sizes behind one address.
- Groq does not return log-probabilities ([its docs](https://console.groq.com/docs/api-reference)). OpenRouter's free tier allows 50 requests a day, and we need about 10,000.

## Checked on our key
| Point | Small | Medium | Large | Judge |
|---|---|---|---|---|
| Answers, with log-probabilities | yes, 0.76 s | yes, 0.38 s | yes, 0.4 s | passed later the same day |
| Thinking switched off | yes | yes | yes | passed later the same day |

These are a few short questions, not a load test.

## Risks
- Others report that Ultra [is refused on their accounts](https://forums.developer.nvidia.com/t/nemotron-3-ultra-550b-api-returns-404-function-not-found-despite-model-being-listed/394077) or [answers and later hangs](https://github.com/OpenFooty-Data-Engine/OpenFooty-Autonomous-Agents/pull/637). If it stops, CERO stops and can resume. It never swaps a model by itself. Changing a model later means starting the results again.
- The three sizes come from one family (Nemotron 3 and 3.5), so results may not carry over to other families.

## Terms
It is a trial service for evaluation, not production. NVIDIA may use what is sent to it, so send only the public datasets and harmless questions. Prices in `config/models.yaml` are what DeepInfra charges for the same models. They are reference prices that nobody pays here.
