# Energy and carbon method

Two kinds of energy, never merged into one figure.

## API energy: always estimated

EcoLogits 0.12.0, called through `compute_llm_impacts` with the parameter counts from the model slot. We read the installed source to confirm:

- The result depends on **output tokens and model size only**. Input tokens do not count, so long retrieved passages look free. We log input tokens so this can be discussed.
- Assumptions we cannot check for a provider: 80 GB GPUs, 16-bit weights, 64 requests per batch, 8 GPUs and 1.2 kW per server.
- We assume a data-centre overhead (PUE) of 1.2.
- EcoLogits can shorten its estimate using the measured latency. We leave latency out, so that a noisy shared server cannot change the energy figure.
- Where parameters are a range, EcoLogits gives a minimum and maximum, and CERO logs both.

## Local energy: CodeCarbon

CodeCarbon 3.3.3 samples power, by default every 15 seconds. One search takes milliseconds, so a single search cannot be measured. `measure-local` instead repeats each stage for 30 seconds or more, samples every 5 seconds, and divides by the number of queries. The label is "batch average per query".

- **CPU:** "measured" only if CodeCarbon reads hardware counters (`intel_rapl`, `windows_emi` or `intel_power_gadget`). Otherwise "estimated from CPU load". The backend is stored with every value.
- **RAM:** always CodeCarbon's own estimate.
- It covers the whole computer, idle power included, so close other programs.
- **Graphics card:** if CodeCarbon can read one (NVIDIA cards), its power is in the total, although CERO's own stages run on the CPU only. So on such a laptop local energy includes an idle card. We keep it, because leaving it out would make CERO look better. `measure-local` prints its share, the label says "graphics card included", and `gpu_wh` is stored separately.
- It never runs while waiting for an API.
- Values belong to one computer. CERO does not show another computer's values as its own.

A model that runs on our own computer counts as local energy: `measure-local` measures energy per output token.

## Carbon

Carbon = energy × grid intensity, for electricity use only.

| Where | g CO2e per kWh | Source |
|---|---|---|
| Local (India) | 670.13 | CodeCarbon 3.3.3 data file, year 2025. EcoLogits 0.12.0 has the same value |
| API (world average) | 458.29 | EcoLogits 0.12.0 data file. An assumption, because server locations may be unknown |

EcoLogits' estimate for making the hardware is stored in its own column. The router uses energy only, so carbon is not counted twice.
