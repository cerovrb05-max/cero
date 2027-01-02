# Limitations

- **API energy is an estimate.** It ignores input tokens, so the cost of long retrieved context is hidden. It assumes hardware the provider may not use.
- **Server location may be unknown.** API carbon assumes a world-average grid.
- **Latency may come from shared servers** and is noisy. Waits for rate limits are left out.
- **Cost may be a reference price** that nobody paid.
- **Search scores come from a subset** of passages. They are easier than, and not comparable with, public leaderboards. Unlabelled passages count as wrong even if they answer the query.
- **The models sit on a free trial API.** NVIDIA can withdraw a model at any time, and its terms cover evaluation, not production.
- **Judge bias.** If the judge slot is empty, the large model grades its own answers.
- **The HotpotQA test questions are all "hard".** The official validation set has no easy or medium ones. We tune on hard questions to match, but results may differ on everyday questions, where routing could save more.
- **HotpotQA answers are a few words long.** A model writing long answers would shift the energy balance.
- **Local energy is a batch average** that includes idle power, also of a graphics card that CERO's stages do not use. RAM power is always estimated.
- **The practice saving is optimistic.** The settings were picked because they did best on those 200 questions. Only the test result counts.
- **Practice questions come from HotpotQA's public training set,** and the public cards of all three models list HotpotQA as training data. Practice scores were much higher than test scores ([details](results_summary.md#why-scores-fell-from-practice-to-test)). Test questions come from the validation part. The cards do not say which part was used, so we cannot rule out that the models saw those too.
- **Small dev set.** 200 questions train the classifier and predictors and 200 tune the settings, so small differences are uncertain. We report confidence intervals.
- **The hand labels are weak evidence about search.** Two people labelled 200 questions. On whether a question needs a search they agreed no better than chance, because "common knowledge" depends on the person and the country. Both are engineering students in India, and found that most topics in the questions are not common knowledge there. Labels from other people could differ.
- **CERO's question ratings do not match people's ratings** ([details](results_summary.md#hand-labels-how-well-does-cero-rate-questions)).
