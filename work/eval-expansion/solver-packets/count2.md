# Solver packet: count2

You get ONLY this packet and the exported prompts. Never open tests/tier4-ladder/fam_*.py or EXPANSION-SPEC.md.

## Answer and grader paragraphs (spec section 3)

**Answer.** `ANSWER: <line> | <ring> | <necklace>`; each field a whole number; spaces, `,` `_` separators and wrapping
backticks tolerated; exactly three `|`-separated fields, else unreadable. Prompt example `ANSWER: 123456 | 7890 | 321`
with a sentence that it only shows the form.

**Grader.** Q = 3; sub i right iff the integer equals the key exactly; `score = right / 3`. Tolerance exact (integers).
Each numeric sub-answer records `rel_err = |given - key| / max(1, |key|)`.

## Scoring rule (spec 8.1)

### 8.1 Score and outcome kinds (one per call)

`score` = right / Q, stored with 4 decimals; pass is decided on `right == Q` before rounding (A5: partial scores are
reported, never used for a horizon). Q: COUNT2 3, LOGIC2 m, SPEC2 number of hidden tests, UNLOCK 1, GAME 1. Every
tolerance is EXACT: no family here has a real-valued answer. The `tol` field exists for a later family.

| kind (first that applies) | when | score |
|---|---|---|
| `refused` | service refusal (not a try) or model refusal (stop reason reported as a refusal by the CLI) | none / 0 |
| `timeout` | the 1,200 s limit ended the call | 0 |
| `output-limit` | the call ended at the spending limit (CLI subtype contains "budget") or the output token limit | graded on the text received |
| `correct` | graded, right == Q | 1 |
| `partial` | graded, 0 < right < Q: the call returned within the limits, its answer was readable, at least one sub-answer right and one wrong. Only when Q >= 2; never for UNLOCK or GAME | right / Q |
| `wrong` | graded, right == 0, with `wrong_kind` (`unreadable` when no ANSWER line / code block or the parser rejects it) | 0 |

## Claims to confirm beyond the answer (spec 10.2)

| family | claims |
|---|---|
| COUNT2 | none beyond the prompt: the three counts as the prompt defines them |
