# English, Hindi and Hinglish question parsing

This is a local development test of **20 groups / 60 phrasings**. Each group has one canonical intent and three ways to express it. The translations are paired and share the same development split. The vocabulary and examples were developed together. These scores do not estimate performance on unseen questions.

| Language | All fields correct | Clarification decision correct | Required clarifications detected | Mismatches |
|---|---:|---:|---:|---:|
| English | 20/20 | 20/20 | 10/10 | 0 |
| Hindi | 20/20 | 20/20 | 10/10 | 0 |
| Hinglish | 20/20 | 20/20 | 10/10 | 0 |

The test supplies three available plans and INR as context. A year is optional unless the caller requires one. An explicitly named fee that is absent from the page can still be a well-formed lookup. The parser never decides whether the row exists or whether an amount should be released.

Each question in [cases.json](cases.json) has independent expected fields and a clarification label. The parser records the original matched text with zero-based, end-exclusive character offsets. Context defaults have no fabricated text span. Corrections by a user were outside this test.

All three sample questions matched the saved UG Residence charge request for Plan C, per semester, in INR. The shared frozen decision was ACCEPT 57,916 at `t1/r4/c3`. The [summary](summary.json) refers to one saved image result. There were no new inference calls, Hindi document OCR trials or independent translation reviews.

Run `python -B -m post_freeze.multilingual.eval_multilingual` from the repository root to regenerate the two JSON files.
