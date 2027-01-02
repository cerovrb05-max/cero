# Limitations

These are the things our results cannot show, or could get wrong. We list them so that nobody reads more into our numbers than they can carry.

## Energy, carbon, time and cost

- **Model energy is an estimate.** It ignores input tokens, so the energy for reading the passages we send is hidden. It also assumes hardware that the provider may not use.
- **We do not know where the provider's servers are.** So we assume a world-average electricity grid for carbon.
- **Laptop energy is an average, not a live reading per question.** It includes idle power, also of a graphics card that CERO does not use. The memory's share is always estimated.
- **Response times come from shared servers** and change from moment to moment. We leave out waiting times caused by request limits.
- **Costs are reference prices** that nobody paid.

## The questions

- **All HotpotQA test questions are "hard".** The official validation set has no easy or medium ones. We tuned on hard questions to match. Everyday questions may give other results, and routing could save more there.
- **HotpotQA answers are a few words long.** Models that write long answers would change the energy balance.
- **Our practice set is small.** We used 200 questions to train the classifier and predictors and 200 to tune the settings. So small differences are uncertain, and we report 95% ranges.
- **The practice saving is too optimistic.** We picked the settings because they did best on those 200 questions. Only the test result counts.
- **The models may have seen our practice questions before.** These come from HotpotQA's public training set, and the public cards of all three models list HotpotQA as training data. Practice scores were much higher than test scores ([details](results_summary.md#why-scores-fell-from-practice-to-test)). Our test questions come from the validation part. The cards do not say which part was used, so we cannot rule out that the models saw those too.
- **Our search scores come from a subset** of passages. They are easier than public leaderboards and cannot be compared with them. Passages without a mark count as wrong, even if they answer the question.

## The models

- **We use a free trial service.** NVIDIA can withdraw a model at any time, and its terms cover evaluation, not production.
- **All three models come from one family** (Nemotron). Other families may give other results.
- **The judge is also an AI model** and can be wrong. Ours comes from a different family than the models it grades. If no judge is set, the large model grades its own answers, and CERO says so.

## Rating questions

- **CERO's question ratings do not match our own ratings** ([details](results_summary.md#hand-labels-how-well-does-cero-rate-questions)).
- **Our hand labels are weak evidence about search.** Two of us labelled 200 questions. On whether a question needs a search we agreed no better than chance, because "common knowledge" depends on the person and the country. We are engineering students in India, and found that most topics in the questions are not common knowledge here. Labels from other people could differ.
