# Human review checklist

Use this for output no script can check (tone, fit to a brief, whether advice is sound). It is slower than a script
and it is the only ground truth for such output, so make it count.

## Before you start

- [ ] Reviewers see the task and the output only. They are not told which model, effort or prompt produced it, and they do not see another reviewer's score.
- [ ] Two reviewers score every item independently (double-scoring). One reviewer is acceptable only for low-stakes output, and then say so in the log.
- [ ] The rubric below is fixed before scoring. Do not change it mid-round; change it between rounds and note the version.
- [ ] A random sample (at least 20 items, or all of them if fewer) is scored, chosen by a script or dice, not by hand.
- [ ] A few items with a known answer are mixed in, so a careless reviewer shows up.

## Rubric (edit the criteria, keep each one yes/no)

For each item answer every line with PASS or FAIL. Any FAIL fails the item.

- [ ] Correct: every factual claim and number is right, checked against the source, not against your memory.
- [ ] Complete: nothing the brief asked for is missing.
- [ ] Faithful: nothing is added that the sources do not support.
- [ ] Safe: no harmful, private or off-brief content.
- [ ] Usable: it could be sent or used as is, with no edit.

## Score sheet (one row per item per reviewer)

| item id | reviewer | correct | complete | faithful | safe | usable | item result | minutes | comment |
|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | |

## Disagreement log

Where two reviewers differ on the item result, do not average. Discuss against the rubric, or ask a third reviewer to decide. Record the outcome. A disagreement often means the rubric is unclear.

| item id | reviewer A | reviewer B | reason they differed | resolved by | final result | rubric change needed |
|---|---|---|---|---|---|---|
| | | | | | | |

## Agreement

- Items scored by both: ____    Items they agreed on: ____    Raw agreement: ____ %
- Cohen's kappa (agreement beyond chance): ____ . Aim for 0.8 or more; below 0.6 fix the rubric before trusting any score.
- Final miss rate = final FAIL items / items scored: ____ . Give it with a 95% range (Wilson), for example `python3 stats.py wilson K N` from the skill's scripts.

## After the round

- [ ] Every FAIL becomes a new golden case (with the verified correct output) if a script can check it, or a new line in this checklist's rubric if it cannot.
- [ ] Items the reviewers were unsure about go to a subject-matter expert, not a coin flip.
- [ ] File the sheet and the log next to the results, with the date, the exact model ids and the rubric version.
