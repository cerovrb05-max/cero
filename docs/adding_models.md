# Adding the models

We have already filled the slots: see [model_choice.md](model_choice.md). To use our models you only need the key (step 2) and the check (step 5). The rest of this page is for changing a model.

You need three models (small, medium, large) and, if possible, a fourth as judge. No code changes.

## Steps

1. **Choose a provider** that offers an OpenAI-style API (`/chat/completions`) and returns **log-probabilities**. Many hosted services and local servers do. Read its free-tier terms.
2. **Copy `.env.example` to `.env`** and paste the key there. Never put a key in chat, in `models.yaml` or in git.
3. **Fill each slot in `config/models.yaml`:**

| Field | What to enter |
|---|---|
| `base_url` | The server address, up to and including `/v1` |
| `model_id` | The exact name the provider uses |
| `api_key_env` | The variable name you used in `.env`. Empty for a local server without a key |
| `runs_on` | `api` for a hosted model, `local` for one on this computer |
| `params_total_b`, `params_active_b` | Billions of parameters. The two differ only for mixture-of-experts models |
| `params_source` | Link to the page that states them, usually the model card |
| `price` | Published price per million tokens, with source link and date. Leave empty if there is none; the cost weight then becomes 0 |
| `price.paid` | `true` only if your account is charged. CERO then refuses to call it until the team allows spending |
| `generation.extra` | Extra request fields, for example the provider's own switch to turn reasoning off |

4. **Set `requests.per_minute`** in `config/settings.yaml` below your provider's limit.
5. **Run `python -m cero check-models`.** It tests every slot and lists what is missing.
6. **Agree on the three models as a team** before collecting anything. Changing one later means starting the results again.

## How to choose

- **Pick clear steps in estimated energy, not just size.** EcoLogits assumes that a model which fits on one GPU uses one GPU, so an 8B and a 30B model look almost the same (0.0009 and 0.0012 Wh for 10 tokens), while 70B is 0.0066 Wh. `check-models` warns when two neighbours are less than 1.5 times apart.
- **Log-probabilities are required.** They say how sure the model is of each word it writes, and CERO uses them to decide when to ask a larger model.
- **Prefer open-weight models** with published parameter counts.
- **Prefer models without hidden reasoning**, or turn it off. Reasoning tokens count as output and distort energy, latency and confidence.
- **Run all three the same way**, all hosted or all local, so their energy is comparable.
- **Use a judge from a different family** than the large model. If the judge slot is empty, the large model grades itself and CERO reports that bias.

## A different kind of API

Copy `cero/models/openai_compatible.py`, change the request and reply handling, and add one line to `ADAPTERS` in `cero/models/base.py`.
