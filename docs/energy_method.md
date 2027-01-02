# Energy and carbon method

CERO uses energy in two places: on the provider's computers, where the AI models run, and on our laptop, which searches and chooses a model. We can only measure the second. So we keep **two separate figures** and never mix them in one column. Adding an estimate to a measurement would make the sum look more exact than it is. Where we do show a sum, for example in tuning or in "43% with laptop energy included", we say so.

## Model energy: always estimated

We use EcoLogits 0.12.0, through its function `compute_llm_impacts`, with the parameter counts from the model's own page. We read the installed source code to check how it works:

- The result depends on **output tokens and model size only**. (A token is a piece of a word.) Input tokens do not count, so long passages that we send to the model look free. We log input tokens so that this can be discussed.
- It makes assumptions that we cannot check for our provider: 80 GB graphics cards, 16-bit weights, 64 requests at once, 8 cards and 1.2 kW per server.
- We assume that a data centre uses 20% extra for cooling and other needs (PUE 1.2).
- EcoLogits can shorten its estimate using the measured response time. We leave the time out, so that a busy shared server cannot change our energy figure.
- Where a model's size is given as a range, EcoLogits gives a minimum and maximum, and CERO logs both.

Because this is an estimate, we repeated our final test with every model's energy halved and raised by half. CERO passed in all 27 combinations ([results](results_summary.md#how-sure-is-the-energy-result)).

## Laptop energy: CodeCarbon

We use CodeCarbon 3.3.3. It reads power only every few seconds, but one search takes milliseconds, so a single search cannot be measured. Our command `measure-local` therefore repeats each step for 30 seconds or more, reads the power every 5 seconds, and divides by the number of questions. We label the result "batch average per query".

- **Processor (CPU):** we write "measured" only if CodeCarbon reads the energy counters in the chip (`intel_rapl`, `windows_emi` or `intel_power_gadget`). On our laptop it did (`windows_emi`). Otherwise we write "estimated from CPU load". The method is stored with every value.
- **Memory (RAM):** always CodeCarbon's own estimate.
- **The whole computer** is included, also its idle power, so other programs should be closed.
- **Graphics card:** if CodeCarbon can read one (NVIDIA cards), its power is in the total, although CERO runs on the processor only. On our laptop the idle card is about 9% of the figure. We could have left it out, but that would make CERO look better, so we kept it. `measure-local` prints its share, the label says "graphics card included", and `gpu_wh` is stored separately.
- We never measure while waiting for the provider.
- Values belong to one computer. CERO does not show another computer's values as its own.

If a model ran on our own computer, its energy would count as laptop energy: `measure-local` can measure energy per output token.

## Carbon

Carbon = energy × grid intensity. Grid intensity is how much CO2e is released to make one kWh of electricity. We count electricity use only.

| Where | g CO2e per kWh | Source |
|---|---|---|
| Our laptop (India) | 670.13 | CodeCarbon 3.3.3 data file, year 2025. EcoLogits 0.12.0 has the same value |
| The provider (world average) | 458.29 | EcoLogits 0.12.0 data file. This is our assumption, because we do not know where the servers are |

EcoLogits also estimates the carbon from making the hardware. We store it in its own column. The router uses energy only, so carbon is not counted twice.
