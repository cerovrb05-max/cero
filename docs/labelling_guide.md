# Labelling guide

CERO rates every question: how complex is it, and does it need a search? To check those ratings, two of us rated 200 practice questions by hand. These are the rules for that work. The result is in the [project log](project_log.md#11-rating-questions-by-hand).

We both rated the first 50 questions, so that we could measure how much two people agree. If people do not agree, CERO cannot be expected to match them.

File: `data/to_label.csv`, 200 questions. Open it in Excel, fill in the empty columns, and save it as **CSV UTF-8**.

**Who labels what.** Choose person A and person B. Rows marked "A and B" (the first 50) are labelled by both, **without discussing them**. For the other rows either person fills in their own columns.

**complexity**: how many steps does it take to answer?

| Value | Meaning | Example |
|---|---|---|
| 0 | One simple fact | What is the capital of Japan? |
| 0.5 | Two linked facts, or a simple comparison | Who directed the film that won Best Picture in 1998? |
| 1 | Three or more linked facts, or a careful comparison | Which of two bands had more members when their first albums came out? |

**retrieval**: would a well-read person need to look it up?

| Value | Meaning |
|---|---|
| 0 | No, it is common knowledge |
| 1 | Yes, it needs looking up |

We judged "common knowledge" as: would most well-read college students in India know this without searching?

**Rules**

- Judge the question itself, not whether you happen to know the answer. Do not search for it.
- If unsure, pick the closer value and write why in `notes`.
- Do not change `row`, `qid` or `question`.
- Do not change your labels after comparing with your partner. Disagreement is a result we report.

Check progress with `python -m cero labels`. When everything is filled in, it also prints the agreement between A and B.
