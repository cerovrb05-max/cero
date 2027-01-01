# Which models, and why

Chosen on 1 January 2027. All four run on NVIDIA's free hosted API with one key.

| Slot | Model | Total / active parameters | Estimated energy, 10 / 150 output tokens |
|---|---|---|---|
| small | `nvidia/nemotron-3.5-lightning-30b-a3b` | 30B / 3B | 0.83 / 12.5 mWh |
| medium | `nvidia/nemotron-3.5-super-vl-120b-a12b` | 120B / 12B | 3.76 / 56.4 mWh |
| large | `z-ai/glm-5.3-flash` | 320B / 18B | 16.2 / 243 mWh, plus its thinking tokens |
| judge | `qwen/qwen4-35b-a3b` | 35B / 3B | not part of the comparison |

Each step up costs about 4.5 and 4.3 times more estimated energy for the same number of tokens (EcoLogits 0.12.0, calculated by CERO's own code).

**The small, medium and judge choices stand. The large one is open again.** On 1 January 2027 the small and medium models answered on our key in under a second with log-probabilities. The large model had printed no answer when the output was copied. Others report that this free copy of GLM-5.3-Flash often takes over 100 seconds or fails ([105 s](https://github.com/kanish10/AI-pentesting/pull/45), [10 of 18 calls ended in a 504 error](https://github.com/5kasgard/exagium/issues/817)). We need thousands of large-model calls, so a slow one will not do. `python -m cero find-large` tries it and four others and changes nothing.

## Why this API
- It is free without a card, and offers several sizes behind one address.
- Groq does not return log-probabilities ([its docs](https://console.groq.com/docs/api-reference)). OpenRouter's free tier allows 50 requests a day, and we need about 10,000.

## What is known and not known
| Point | Small | Medium | Large |
|---|---|---|---|
| Answers on a restricted free account ([user report, 30 Dec 2026](https://forums.developer.nvidia.com/t/request-to-enable-public-api-endpoints-entitlement-function-not-found-for-account/394457)) | yes | yes | yes |
| Returns log-probabilities | yes, our check | yes, our check | yes ([report](https://github.com/chukycheese/inkstone/pull/23)) |
| Thinking can be switched off | yes | yes | **no**, only lowered |

`python -m cero check-models` settles these. CERO never swaps a model by itself.

## Spare for the large slot
`nvidia/nemotron-3-ultra-550b-a55b` (550B / 55B, 46.8 mWh for 10 tokens) can run without thinking, so it would be the cleaner choice. Many free accounts get "404 Function not found" for it ([example](https://forums.developer.nvidia.com/t/nemotron-3-ultra-550b-api-returns-404-function-not-found-despite-model-being-listed/394077)). Decide before collecting data: changing a model later means starting the results again.

## Terms
It is a trial service for evaluation, not production. NVIDIA may use what is sent to it, so send only the public datasets and harmless questions. Prices in `config/models.yaml` are what DeepInfra charges for the same models. They are reference prices that nobody pays here.
