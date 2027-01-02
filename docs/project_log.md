# Project log

This is the story of our project CERO, from the first plan to the final result, in date order. For each step we write what we did, what we found, what we decided, what else we could have done, and why. We explain technical terms where they first appear. All numbers come from our recorded results.

## What CERO is

Large AI language models give good answers but use a lot of energy. Small ones use little energy but make more mistakes. CERO (Carbon and Energy Routing Optimizer) sits in between. It usually asks a small model first. If the small model seems unsure, CERO asks a large one.

**The question we test:** does CERO use less energy than always asking the large model, while the answers stay almost as good?

## Where we are (2 January 2027)

**CERO passed our final test** on 500 questions. It used about 44% less model energy (an estimate) than always using the large model. Its answer score was 0.706, against 0.710 for the large model. All the testing we planned is done, including the check against questions we rated by hand. We must mention some [open points](#open-points) in our report.

![Answer quality and model energy of CERO and the four simpler ways of working](charts/main_result.png)

## Words and numbers we use

- **F1** is our score for answer quality, from 0 to 1. It compares the words in the answer with the words in the correct answer. 1 is a perfect match. "One point" means 0.01.
- **mWh** (milliwatt-hour) is a very small amount of energy. All energy figures are per question.
- **Model energy** is used by the AI models on the provider's computers. We cannot measure it, so it is always an **estimate**. We use the tool EcoLogits, which calculates it from the size of the model and the length of the answer.
- **Laptop energy** is used by our own laptop to search and to choose a model. We use the tool CodeCarbon. It reads the processor's energy from counters inside the chip (measured) and estimates the memory (RAM).
- **Worst case:** a test on a limited number of questions always has some luck in it. So we calculate a range that the true value very likely lies in. This is a 95% range, made by drawing the questions again at random 2,000 times ("bootstrap"). The worst case is the bad end of that range.
- **Practice questions** (technical name: dev set) are for choosing the settings. **Test questions** are only for the final result, like an exam paper that stays sealed.

---

## 29 December 2026: plan and build without AI models

### 1. Improving the plan

**What we did.** We reviewed our synopsis and our first build instructions. Before building anything, we ran the energy formula on example model sizes.

**What we found.** Asking an AI model to rate how hard each question is can cost more energy than it saves. In our example, a model of size 8B that rated and then answered a question needed an estimated 3.6 mWh. Simply asking a 30B model needed 1.2 mWh. (The B stands for billions of parameters, the internal numbers of a model. More usually means a bigger model.)

**What we decided**

- **We built two ways to rate a question and let the practice questions choose.**
  - *The choices:* classifier A is a small program on our laptop (logistic regression on an embedding, a list of numbers that stands for the meaning of the question). Classifier B asks the small AI model. Our synopsis allowed either.
  - *Why both:* B might understand questions better, but our calculation showed that it could eat up the saving. Only real data could tell.
- **We fixed the success rule before the test.** CERO succeeds only if:
  1. it uses less model energy than always using the large model,
  2. the energy saved is more than the extra laptop energy CERO needs, and
  3. F1 drops by at most 3 points, even in the worst case.
  - *What else we could have done:* look at the results first and judge them afterwards.
  - *Why not:* we could then have bent the rule to fit the result.
- **We left three empty places for the models (small, medium, large).**
  - *What else we could have done:* wait until we had chosen the models.
  - *Why not:* most of the program does not depend on which model is used, so we could start at once.
- **We chose a website instead of a Streamlit dashboard** (a simple type of data page), because we wanted CERO to look and work like a real website.

More detail: [build_prompt.md](build_prompt.md), [deviations.md](deviations.md)

### 2. Building everything that needs no AI model

**What we did.** We built the search, the question rating, the part that chooses a model (the router), the evaluation, the website and automatic tests. We did this with an AI coding assistant.

We used two public sets of questions:

| Question set | What it contains | What we use it for | Practice | Test |
|---|---|---|---|---|
| HotpotQA | Questions with short known answers. Most need two facts put together | Scoring answers and search | 400 | 500 |
| MS MARCO | Real web searches, with the right passages marked | Scoring the search only | 300 | 500 |

**What we found.** All automatic tests passed. They use pretend models that exist only inside the tests.

**What we decided**

- **The program itself locks the test questions** until the settings are fixed ("frozen").
  - *What else we could have done:* rely on our own discipline.
  - *Why not:* settings chosen by looking at the test questions would make the result unfair, and a lock cannot be forgotten.
- **We use MS MARCO only for search.** Our synopsis lists it next to HotpotQA. But its marks tell us which passage is right, not what the short answer is.

### 3. Choosing how to search

CERO first searches a collection of texts and gives the five best ones to the AI model. We compared three ways to search, on practice questions:

- **BM25** looks for the same words.
- **Dense** search looks for a similar meaning, by comparing embeddings (we use the BGE-small model and the FAISS library).
- **Hybrid** search combines both lists into one ranking (reciprocal rank fusion).

| Method | HotpotQA: share of needed facts found in the first 5 results | MS MARCO: ranking score (nDCG@10) |
|---|---|---|
| BM25 (same words) | 0.769 | 0.514 |
| Dense (similar meaning) | 0.919 | 0.696 |
| Hybrid (both) | 0.918 | 0.641 |

nDCG@10 goes from 0 to 1 and is higher when the right text is nearer the top of the first ten results.

**What we decided**

- **We kept hybrid search.**
  - *What else we could have done:* use dense search alone. It did better on MS MARCO and equally well on HotpotQA.
  - *Why not:* hybrid is what our synopsis promised. On 1 January we considered a change to dense together with other ideas, and decided against all of them. We report this openly, because dense would have been the better choice by the numbers.
- **We switched off the title filter.** This extra step keeps only texts whose title fits the question. It lowered the HotpotQA score to 0.782, because many questions name only one of the two articles they need.

More detail: [results_summary.md](results_summary.md)

---

## 1 January 2027: AI models, practice run and settings

### 4. Choosing the AI models

**What we did.** We needed models that are free to use over the internet (through an API, a way for programs to talk to each other). We compared providers.

| Provider | Free | Reports how sure the model is | Enough requests for us (about 10,000) |
|---|---|---|---|
| NVIDIA | Yes | Yes | Yes, at about 30 a minute |
| Groq | Not compared further | **No** | Not compared further |
| OpenRouter | Yes | Not compared further | **No**, 50 a day |

"How sure the model is" has the technical name **log-probabilities**: for each word it writes, the model reports how likely it found that word. CERO needs this to notice when the small model is unsure.

**What we decided**

- **Provider: NVIDIA's free service.** It was the only one of the three that met all our needs. Paid services such as OpenAI and Anthropic, named in our synopsis, were not possible because we have no budget.
- **Large model: Nemotron 3 Ultra.** Our first choice was GLM-5.3-Flash, because others had reported problems with Ultra on free accounts. On our account it was the other way round: GLM gave no reply within 60 seconds. We then tried five models on our laptop. Only Nemotron 3 Ultra answered, in 0.4 seconds.
- **A separate judge.** A fourth model grades how well the answers fit the questions.
  - *What else we could have done:* let the large model do it.
  - *Why not:* it would then grade its own answers. Our judge comes from a different model family.

| Role | Model | Estimated energy for a 150-token answer (roughly 100 words) |
|---|---|---|
| Small | Nemotron 3.5 Lightning 30B | 12.5 mWh |
| Medium | Nemotron 3.5 Super VL 120B | 56.4 mWh |
| Large | Nemotron 3 Ultra 550B | 702 mWh |
| Judge | Qwen4 35B | not compared |

**What we found.** All four passed our check on the laptop. Each step up in size costs clearly more energy, which CERO needs to have something to save.

More detail: [model_choice.md](model_choice.md)

### 5. Collecting practice answers and measuring our laptop

**What we did.** All three models answered all 400 practice questions, with and without search. We also measured the energy our laptop uses. One search takes only milliseconds, which is too short to measure, so we repeated each step for at least 30 seconds and divided by the number of questions.

**What we found**

- If we always knew the best model in advance, we could save at most 86% of the model energy. Nobody can know that, so this is an upper limit and not a goal.
- Searching and choosing a model cost our laptop about 0.54 mWh per question. The processor's share was read from its own energy counters, so it is a real measurement.

**What we decided: we kept the graphics card in the laptop figure.** CERO does not use the card, but it was switched on and is about 9% of the figure.
- *What else we could have done:* leave it out.
- *Why not:* that would make CERO look better than it is.

More detail: [energy_method.md](energy_method.md)

### 6. First settings, and why we changed them

**What we did.** The program tried many settings on practice questions and picked the best ones. This is called tuning.

**What we found.** CERO saved 34%. But in the worst case F1 dropped by 4.4 points, more than the 3 points we allow. It would probably have failed the final test.

**Why it was weak.** We replayed the stored answers and found five causes. We made one change for each:

| What was wrong | What we changed |
|---|---|
| The medium model answered worse than the small one (F1 0.77 against 0.86), yet unsure questions were passed to it | Leave out a model that is clearly worse than a cheaper one |
| CERO sometimes skipped the search. That lowered the small model's F1 from 0.85 to 0.55 and saved only about 0.5 mWh | Allow the setting "always search" |
| Asking the small model to rate each question (classifier B) cost about 1.5 mWh | Give each classifier its own routing table (average quality, energy and time per model), so that the cheap laptop version gets a fair comparison |
| Only five limits for "how sure is sure enough" were tried | Try 20 |
| Tuning looked at the average drop in F1, but the final test looks at the worst case | Use the strict worst-case rule in tuning too |

**What we decided: fix the causes before the final test.**
- *What else we could have done:* keep the first settings and go straight to the test.
- *Why not:* we knew they would probably fail, and we knew why.
- *Why this was fair:* we had not used any test question, and the settings were not locked yet.

### 7. Second settings, then locking them

| On 200 practice questions | F1 | Worst-case change in F1 | Energy | Saving |
|---|---|---|---|---|
| Always the large model | 0.934 | | 22.27 mWh | |
| First settings | 0.912 | -0.044 | 14.62 mWh | 34% |
| Second settings | 0.921 | -0.028 | 10.88 mWh | 51% |

Energy here is estimated model energy plus laptop energy, added only to compare settings.

**How the settings were chosen.** The program compared eight combinations, and for each it searched for the best limits. Among those that kept the 3-point rule in the worst case, it took the one with the least energy:

| Who rates the question | Quality expected from | Search | F1 | Worst-case change | Energy | Keeps the rule |
|---|---|---|---|---|---|---|
| Laptop (A) | Averages | May skip | 0.822 | -0.154 | 19.64 mWh | No |
| Laptop (A) | Averages | Always | 0.923 | -0.025 | 11.36 mWh | Yes |
| Laptop (A) | Prediction per question | May skip | 0.822 | -0.154 | 19.68 mWh | No |
| **Laptop (A)** | **Prediction per question** | **Always** | **0.921** | **-0.028** | **10.88 mWh** | **Yes, least energy** |
| Small model (B) | Averages | May skip | 0.920 | -0.033 | 18.77 mWh | No |
| Small model (B) | Averages | Always | 0.923 | -0.025 | 12.85 mWh | Yes |
| Small model (B) | Prediction per question | May skip | 0.920 | -0.033 | 18.14 mWh | No |
| Small model (B) | Prediction per question | Always | 0.923 | -0.025 | 12.85 mWh | Yes |

**What the practice questions chose, and why**

- **Only the small and large models**, because medium was worse than small.
- **Always search.** Every combination that could skip the search broke the 3-point rule.
- **Rate questions on the laptop**, because asking the small model cost more energy and gave no clear gain.
- **No HyDE.** HyDE is a trick where a model first writes a made-up answer text, which is then used to search. It cost energy and did not pay off.
- **When to ask the large model:** when the small model's average log-probability is below -0.0185. In plain words, when it was less than about 98% sure of its words on average.
- **How to weigh quality and energy:** 0.7 for quality and 0.3 for energy. Time and cost get no weight.

**What this changed.** Our synopsis says that the difficulty of the question decides which model answers. In practice, it is mostly the small model's own confidence that decides. We mention this in our report.

**What we decided: lock the settings and publish them before the test.** Our guide accepted the limit of 3 points. We then locked the settings and [saved them on GitHub](https://github.com/cerovrb05-max/cero/commit/03f9623). Anyone can now check that we did not change them afterwards.

---

## 2 January 2027: final test

### 8. The final result

**What we did.** All models answered the 500 test questions, which we had not used before. We compared CERO with simpler ways of working. "Static routing" chooses a model by fixed limits on question difficulty and never asks a second model.

| Way of working | F1 | Answers exactly right | Model energy (estimated) | Laptop energy | Questions passed on to a larger model |
|---|---|---|---|---|---|
| Always large | 0.710 | 59.4% | 25.793 mWh | 0.5412 mWh | 0% |
| Always medium | 0.685 | 54.6% | 1.804 mWh | 0.5412 mWh | 0% |
| Always small | 0.672 | 55.6% | 0.421 mWh | 0.5412 mWh | 0% |
| Static routing | 0.676 | 54.6% | 2.252 mWh | 0.5414 mWh | 0% |
| **CERO** | **0.706** | **59.0%** | **14.374 mWh** | **0.5416 mWh** | **46%** |
| CERO, always searching | 0.706 | 59.0% | 14.374 mWh | 0.5416 mWh | 46% |

The last two rows are the same because our chosen settings always search.

**What we found: CERO passed all three parts of our rule.**

1. It used 44% less estimated model energy. With laptop energy included, the saving is 43%. On practice questions it was 51%.
2. The saving is far larger than the extra laptop energy (11.42 mWh saved, 0.0004 mWh extra).
3. F1 dropped by 0.4 points on average and 1.3 in the worst case. The limit was 3.

![Change in F1 against always large, with the 3-point limit. Only CERO stays inside it.](charts/quality_rule.png)

**What we decided: no more changes to the settings**, whatever the other checks show.
- *What else we could have done:* improve the settings and test again.
- *Why not:* we have now seen the results on the test questions, so a second try would not be a fair test.

### 9. Extra checks

| What we asked | What we found |
|---|---|
| Do the answers fit the questions? The judge gave 1 to 5 | Large 4.43, medium 4.47, small 4.39, CERO 4.42. No clear differences. 24 of the judge's 765 replies could not be read |
| What if the energy estimates are wrong? We made each one half as big or one and a half times as big | CERO still passes in all 27 combinations. The saving is between 34% and 46% |
| Does HyDE improve the search on MS MARCO? | No clear help: 0.648 against 0.640 without it |
| Is dense search better than hybrid on MS MARCO? | Yes: 0.716 against 0.640 |
| Does CERO behave the same when it runs live? | Yes: 20 of 20 questions took the same path and gave the same answer |

![Saving in the 27 energy settings](charts/energy_sensitivity.png)

**Where CERO or our choices did worse**

- CERO is slower than always using the large model: 1.01 against 0.86 seconds on average. Almost half the questions ask two models.
- Hybrid search is not the best search method.
- HyDE did not clearly help.

![Search methods compared on practice and test questions](charts/search_methods.png)

**What we decided: keep hybrid search and report the result.** We could have switched to dense search at this point. We did not, for the same reason as in step 8: it would no longer be a fair test.

### 10. Checking our results

**What we did.** We calculated the main table again from the stored answers, on a second computer. It matched. We also checked all 10,667 stored replies. Every question comes from the public question sets, and none was typed by a person.

**What we decided: put 10,167 stored replies on GitHub**, so that others can rebuild our results without asking the models again.
- *What else we could have done:* publish all of them, or none.
- *Why not all:* the other 500 are about MS MARCO questions, and Microsoft's terms restrict that question set.

**We also looked into two questions**

- **Would always using medium be enough?** Not by our rule. In the worst case its F1 drops by 4.7 points, and the limit is 3. CERO's worst case is 1.3.
- **Why were all scores lower in the test than in practice?** The large model went from 0.934 on the practice questions used for tuning (0.915 on all 400) to 0.710. About a third of the fall from 0.915 has a clear cause: the test questions are harder, and the search found the needed texts less often. We cannot explain the rest. One likely cause is that the models saw the practice questions while they were being trained. NVIDIA lists HotpotQA as training material for all three, and our practice questions come from its public training part. This is not proven.

![Large model's F1 when practice questions are made step by step more like the test](charts/practice_to_test.png)

More detail: [results_summary.md](results_summary.md#why-scores-fell-from-practice-to-test)

### 11. Rating questions by hand

**What we did.** CERO's laptop classifier rates each question: how complex is it, and does it need a search? To check those ratings, two of us rated 200 practice questions by hand. Person A did questions 1 to 125. Person B did 1 to 50 and 126 to 200. So both rated the first 50. Our labelling guide asks for this to be done without discussing the questions.

**What we decided**

- **What "common knowledge" means.** We are engineering students in India, and found that most topics in the questions are not common knowledge here. So the question to answer was: would most well-read college students in India know this without searching? Students in another country could give other answers.
- **We changed no label.**
  - *What else we could have done:* discuss the differences and make the two sheets match.
  - *Why not:* disagreement is itself a result.

**What we found: do the two of us agree?**

| On the 50 questions both rated | Same answer | Agreement beyond luck (kappa: 1 = perfect, 0 = only luck) |
|---|---|---|
| How complex is it? | 72% | 0.53, moderate |
| Does it need a search? | 48% | -0.07, no better than luck |

**What we found: does CERO agree with us?** No.

- **Needs a search:** CERO is right about half the time (0.50), like tossing a coin. This tells us very little, because the two of us did not agree with each other either.
- **Complexity:** CERO is off by 0.38 on average, on a scale from 0 to 1. Always saying "0.5" would be off by only 0.19.

**Why, as far as we know.** CERO learned its ratings from which model answered a question correctly. We counted the steps needed. These are different things. Also, 145 of the 200 questions had been used to train CERO's classifier, though never with our hand labels. On the other 55 the picture is the same.

**What it means.** The final test result stays the same, because CERO always searches and mostly relies on the small model's confidence. But rating the question first, an important idea in our synopsis, did not work well here. We say so in our report.

More detail: [results_summary.md](results_summary.md#hand-labels-how-well-does-cero-rate-questions)

---

## Open points

1. **Always using medium is far cheaper.** It needs about an eighth of CERO's model energy. CERO's F1 is 2.0 points higher, but that lead is small enough to be luck. Medium loses only because we fixed the 3-point limit in advance. We say this openly.
2. **Part of the fall from practice to test is not explained** (step 10). We quote the test scores in our report, not the practice scores.
3. **CERO's own question ratings do not match our ratings** (step 11). The saving comes from the small model's confidence, not from rating the question first.

The general limits of our method are in [limitations.md](limitations.md).
