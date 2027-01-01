# Limitations

- **API energy is an estimate.** It ignores input tokens, so the cost of long retrieved context is hidden. It assumes hardware the provider may not use.
- **Server location may be unknown.** API carbon assumes a world-average grid.
- **Latency may come from shared servers** and is noisy. Waits for rate limits are left out.
- **Cost may be a reference price** that nobody paid.
- **Search scores come from a subset** of passages. They are easier than, and not comparable with, public leaderboards. Unlabelled passages count as wrong even if they answer the query.
- **The large model always thinks before answering** and this cannot be switched off. Its thinking tokens count as output energy, which makes large-only look worse and CERO's saving look bigger than with a non-thinking large model. Report its thinking tokens next to the saving.
- **The models sit on a free trial API.** NVIDIA can withdraw a model at any time, and its terms cover evaluation, not production.
- **Judge bias.** If the judge slot is empty, the large model grades its own answers.
- **The HotpotQA test questions are all "hard".** The official validation set has no easy or medium ones. We tune on hard questions to match, but results may differ on everyday questions, where routing could save more.
- **HotpotQA answers are a few words long.** A model writing long answers would shift the energy balance.
- **Local energy is a batch average** that includes idle power. RAM power is always estimated.
- **Small dev set.** 200 questions train the classifier and predictors and 200 tune the settings, so small differences are uncertain. We report confidence intervals.
