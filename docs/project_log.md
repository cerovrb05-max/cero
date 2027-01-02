# Project log

This is the story of CERO from the first plan to the final result, in date order. It is written so that a teammate who has not followed the work can read it. For each step it says what we did, what came out, what we decided and why. It uses only recorded facts.

## What CERO is

Large AI language models give good answers but use a lot of energy. Small ones use little energy but make more mistakes. CERO (Carbon and Energy Routing Optimizer) sits in between. It usually asks a small model first. If the small model seems unsure, CERO asks a large one.

**The question we test:** does CERO use less energy than always asking the large model, while the answers stay almost as good?

## Where we are (2 January 2027)

**CERO passed its final test** on 500 questions. It used about 44% less model energy (an estimate) than always using the large model. Its answer score was 0.706, against 0.710 for the large model. All planned testing is done, including the check against questions rated by hand. Some [open points](#open-points) must be mentioned in the report.

## Words and numbers used here

- **F1** is our score for answer quality, from 0 to 1. It compares the words in the answer with the words in the correct answer. 1 is a perfect match. "One point" means 0.01.
- **mWh** (milliwatt-hour) is a very small amount of energy. All energy figures are per question.
- **Model energy** is used by the AI models on the provider's computers. We cannot measure it, so it is always an **estimate**, from a tool called EcoLogits.
- **Laptop energy** is used by our own laptop to search and to choose a model. A tool called CodeCarbon measures it, except for the memory (RAM), which it estimates.
- **Worst case**: a test on a limited number of questions always has some luck in it. So we calculate a range that the true value very likely lies in (a 95% range). The worst case is the bad end of that range.
- **Practice questions** are used to choose the settings. **Test questions** are used only for the final result, like an exam paper that stays sealed.

---

## 29 December 2026: plan and build without AI models

### 1. Improving the plan

**What we did.** We reviewed our synopsis and the first build instructions. Before building, we ran the energy formula on example model sizes.

**What came out.** Asking an AI model to rate how hard each question is can cost more energy than it saves. In our example, a model of size 8B that rated and then answered a question needed an estimated 3.6 mWh. Simply asking a 30B model needed 1.2 mWh. (The B stands for billions of parameters, the internal numbers of a model. More usually means a bigger model.)

**What we decided, and why**

- **How to rate questions.** We could use an AI model for this, or a small program on our own laptop. We built both and let the practice questions decide, because the AI version might cost too much energy.
- **What counts as success.** We could have looked at the results first and judged them afterwards. Instead we fixed the rule before the test, so that we could not bend it later. CERO succeeds only if:
  1. it uses less model energy than always using the large model,
  2. the energy saved is more than the extra laptop energy CERO needs, and
  3. F1 drops by at most 3 points, even in the worst case.
- **Which AI models to use.** The team had not chosen any yet. Instead of waiting, we left three empty places (small, medium and large) to fill later.
- **How to show the project.** The plan was a Streamlit dashboard, a simple type of data page. The team asked for a website, so we built a website.

More detail: [build_prompt.md](build_prompt.md), [deviations.md](deviations.md)

### 2. Building everything that needs no AI model

**What we did.** We built the search, the question rating, the part that chooses a model (the router), the evaluation, the website and the automatic tests.

We used two public sets of questions. **HotpotQA** has questions with short known answers, most of which need two facts put together. We use it to score answers. **MS MARCO** has real web searches. We use it only to score the search.

**What came out.** We had 400 practice and 500 test questions from HotpotQA, and 300 and 500 from MS MARCO. All automatic tests passed. They use pretend models that exist only inside the tests.

**What we decided, and why.** The program refuses to open the test questions until the settings are locked ("frozen"). We could have relied on our own discipline, but a lock in the program is safer. Settings chosen by looking at the test questions would make the result unfair.

### 3. Choosing how to search

CERO first searches a collection of texts and gives the best ones to the AI model. We compared three ways to search, on practice questions:

- **BM25** looks for the same words.
- **Dense** search looks for a similar meaning.
- **Hybrid** search combines both.

| Method | HotpotQA: share of needed facts found in the first 5 results | MS MARCO: ranking score (nDCG@10) |
|---|---|---|
| BM25 (same words) | 0.769 | 0.514 |
| Dense (similar meaning) | 0.919 | 0.696 |
| Hybrid (both) | 0.918 | 0.641 |

The ranking score goes from 0 to 1 and is higher when the right text is nearer the top.

**What we decided, and why**

- **We kept hybrid search.** The other choice was dense search alone, which did better on MS MARCO and equally well on HotpotQA. Hybrid is what our synopsis promised. On 1 January a change to dense was offered together with other ideas, and the team declined them.
- **We switched off the title filter.** This extra step keeps only texts whose title fits the question. It lowered the HotpotQA score to 0.782.

More detail: [results_summary.md](results_summary.md)

---

## 1 January 2027: AI models, practice run and settings

### 4. Choosing the AI models

**What we did.** The team asked for suitable models that are free to use over the internet (through an API, a way for programs to talk to each other). We compared providers.

**What we decided, and why**

- **Provider: NVIDIA's free service.** It costs nothing and offers several model sizes. It can also report how sure a model is of each word it writes (called "log-probabilities"). CERO needs this to notice when the small model is unsure. We looked at two others. Groq does not report it. OpenRouter allows only 50 free requests a day, and we needed about 10,000.
- **Large model: Nemotron 3 Ultra.** Our first choice was GLM-5.3-Flash, but it gave no reply within 60 seconds. We then tried five models on our laptop. Only Nemotron 3 Ultra answered, in 0.4 seconds.
- **A separate judge.** A fourth model grades how well the answers fit the questions. The large model could have done this, but then it would grade its own answers.

| Role | Model | Estimated energy for a 150-token answer (roughly 100 words) |
|---|---|---|
| Small | Nemotron 3.5 Lightning 30B | 12.5 mWh |
| Medium | Nemotron 3.5 Super VL 120B | 56.4 mWh |
| Large | Nemotron 3 Ultra 550B | 702 mWh |
| Judge | Qwen4 35B | not compared |

**What came out.** All four passed our check on the laptop.

More detail: [model_choice.md](model_choice.md)

### 5. Collecting practice answers and measuring the laptop

**What we did.** All three models answered all 400 practice questions, with and without search. We also measured the energy our laptop uses.

**What came out**

- If we always knew the best model in advance, we could save at most 86% of the model energy. Nobody can know that, so this is an upper limit and not a goal.
- Searching and choosing a model cost the laptop about 0.54 mWh per question. The processor's share was read from its own energy counters, so it is a real measurement.

**What we decided, and why.** The laptop figure includes the graphics card, although CERO does not use it. It is about 9% of the figure. We could have left it out, but that would make CERO look better than it is, so we kept it in.

More detail: [energy_method.md](energy_method.md)

### 6. First settings, and why we changed them

**What we did.** The program tried many settings on practice questions and picked the best ones. This is called tuning.

**What came out.** CERO saved 34%. But in the worst case F1 dropped by 4.4 points, more than the 3 points we allow. It would probably have failed the final test.

**Why it was weak.** We replayed the stored answers and found five causes. For each one the team agreed to a change:

| What was wrong | What we changed |
|---|---|
| The medium model answered worse than the small one (F1 0.77 against 0.86), yet unsure questions were passed to it | Leave out a model that is clearly worse than a cheaper one |
| CERO sometimes skipped the search. That lowered the small model's F1 from 0.85 to 0.55 and saved only about 0.5 mWh | Allow the setting "always search" |
| Asking the small model to rate each question cost about 1.5 mWh | Give each way of rating its own routing table (the list that says which model to use), so that the cheap laptop version gets a fair comparison |
| Only five limits for "how sure is sure enough" were tried | Try 20 |
| Tuning looked at the average drop in F1, but the final test looks at the worst case | Use the strict worst-case rule in tuning too |

**What we decided, and why.** We could have kept the first settings and gone on to the final test, or fixed the causes first. The team chose to fix them. This was fair, because no test question had been used and the settings were not locked yet.

### 7. Second settings, then locking them

| On 200 practice questions | F1 | Worst-case change in F1 | Energy | Saving |
|---|---|---|---|---|
| Always the large model | 0.934 | | 22.27 mWh | |
| First settings | 0.912 | -0.044 | 14.62 mWh | 34% |
| Second settings | 0.921 | -0.028 | 10.88 mWh | 51% |

**What the practice questions chose**

- **Only the small and large models**, because medium was worse than small.
- **Always search**, because skipping it hurt the answers and saved almost nothing.
- **Rate questions on the laptop**, not with an AI model, because that costs almost no energy.
- **No HyDE.** HyDE is a trick where a model first writes a made-up answer text, which is then used to search. It cost energy and did not pay off.

**What this changed.** Our synopsis says that the difficulty of the question decides which model answers. In practice, it is mostly the small model's own confidence that decides. Mention this in the report.

**What we decided, and why.** Our guide accepted the limit of 3 points, as reported by the team. We then locked the settings and [saved them on GitHub](https://github.com/cerovrb05-max/cero/commit/03f9623) before the test. Anyone can now check that we did not change them afterwards.

---

## 2 January 2027: final test

### 8. The final result

**What we did.** All models answered the 500 test questions, which had not been used before. We compared CERO with simpler ways of working. "Static routing" chooses a model by fixed limits on question difficulty and never asks a second model.

| Way of working | F1 | Answers exactly right | Model energy (estimated) | Laptop energy | Questions passed on to a larger model |
|---|---|---|---|---|---|
| Always large | 0.710 | 59.4% | 25.793 mWh | 0.5412 mWh | 0% |
| Always medium | 0.685 | 54.6% | 1.804 mWh | 0.5412 mWh | 0% |
| Always small | 0.672 | 55.6% | 0.421 mWh | 0.5412 mWh | 0% |
| Static routing | 0.676 | 54.6% | 2.252 mWh | 0.5414 mWh | 0% |
| **CERO** | **0.706** | **59.0%** | **14.374 mWh** | **0.5416 mWh** | **46%** |
| CERO, always searching | 0.706 | 59.0% | 14.374 mWh | 0.5416 mWh | 46% |

The last two rows are the same because the chosen settings always search.

**What came out. CERO passed all three parts of our rule.**

1. It used 44% less estimated model energy. With laptop energy included, the saving is 43%. On practice questions it was 51%.
2. The saving is far larger than the extra laptop energy.
3. F1 dropped by 0.4 points on average and 1.3 in the worst case. The limit was 3.

**What we decided, and why.** We do not change any settings from here on, whatever the other checks show. We could probably improve the numbers, but the test questions have now been seen, so a second try would not be a fair test.

### 9. Extra checks

**What we did and what came out**

| Question | Result |
|---|---|
| Do the answers fit the questions? The judge gave 1 to 5 | Large 4.43, medium 4.47, small 4.39, CERO 4.42. No clear differences. 24 of the judge's 765 replies could not be read |
| What if the energy estimates are wrong? We made each one half as big or one and a half times as big | CERO still passes in all 27 combinations. The saving is between 34% and 46% |
| Does HyDE improve the search on MS MARCO? | No clear help: 0.648 against 0.640 without it |
| Is dense search better than hybrid on MS MARCO? | Yes: 0.716 against 0.640 |
| Does CERO behave the same when it runs live? | Yes: 20 of 20 questions took the same path and gave the same answer |

**Where CERO or our choices did worse**

- CERO is slower than always using the large model: 1.01 against 0.86 seconds on average. Almost half the questions ask two models.
- Hybrid search is not the best search method.
- HyDE did not clearly help.

**What we decided, and why.** We could have switched to dense search at this point. We did not, for the same reason as in step 8: it would no longer be a fair test. We report it instead.

### 10. Checking the results

**What we did.** We calculated the main table again from the stored answers, on a second computer. It matched. We also checked all 10,667 stored replies. Every question comes from the public question sets, and none was typed by a person.

**What we decided, and why.** We put 10,167 stored replies on GitHub, so that others can rebuild our results without asking the models again. We could have published all of them, but left out the 500 about MS MARCO questions, because Microsoft's terms restrict that question set.

**We also looked into two questions**

- **Would always using medium be enough?** Not by our rule. In the worst case its F1 drops by 4.7 points, and the limit is 3. CERO's worst case is 1.3.
- **Why were all scores lower in the test than in practice?** The large model went from 0.934 on the practice questions used for tuning (0.915 on all 400) to 0.710. About a third of the fall from 0.915 has a clear cause: the test questions are harder, and the search found the needed texts less often. The rest is not explained. One likely cause is that the models saw the practice questions while they were being trained. NVIDIA lists HotpotQA as training material for all three, and our practice questions come from its public training part. This is not proven.

More detail: [results_summary.md](results_summary.md#why-scores-fell-from-practice-to-test)

### 11. Rating questions by hand

**What we did.** CERO's laptop program rates each question: how complex is it, and does it need a search? To check those ratings, two people from the team rated 200 practice questions by hand. Person A did questions 1 to 125. Person B did 1 to 50 and 126 to 200. So both rated the first 50. Our labelling guide asks them to do this without discussing the questions.

**What we decided, and why**

- **What "common knowledge" means.** The two people are engineering students in India, and found that most topics in the questions are not common knowledge there. So the question to answer was: would most well-read college students in India know this without searching? Another country's students could give other answers.
- **No label was changed.** We could have discussed the differences and made the two sheets match. We did not, because disagreement is itself a result.

**What came out: do the two people agree?**

| On the 50 questions both rated | Same answer | Agreement beyond luck (kappa: 1 = perfect, 0 = only luck) |
|---|---|---|
| How complex is it? | 72% | 0.53, moderate |
| Does it need a search? | 48% | -0.07, no better than luck |

**What came out: does CERO agree with the people?** No.

- **Needs a search:** CERO is right about half the time (0.50), like tossing a coin. This tells us very little, because the two people did not agree with each other either.
- **Complexity:** CERO is off by 0.38 on average, on a scale from 0 to 1. Always saying "0.5" would be off by only 0.19.

**Why, as far as we know.** CERO learned its ratings from which model answered a question correctly. People counted the steps needed. These are different things. Also, 145 of the 200 questions had been used to train CERO's rating program, though never with the hand labels. On the other 55 the picture is the same.

**What it means.** The final test result stays the same, because CERO always searches and mostly relies on the small model's confidence. But rating the question first, an important idea in our synopsis, did not work well here. Say so in the report.

More detail: [results_summary.md](results_summary.md#hand-labels-how-well-does-cero-rate-questions)

---

## Open points

1. **Always using medium is far cheaper.** It needs about an eighth of CERO's model energy. CERO's F1 is 2.0 points higher, but that lead is small enough to be luck. Medium loses only because we fixed the 3-point limit in advance. Say this openly in the report.
2. **Part of the fall from practice to test is not explained** (step 10). Quote the test scores in the report, not the practice scores.
3. **CERO's own question ratings do not match people's ratings** (step 11). The saving comes from the small model's confidence, not from rating the question first.

The general limits of our method are in [limitations.md](limitations.md).
