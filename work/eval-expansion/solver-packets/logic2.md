# Solver packet: logic2

You get ONLY this packet and the exported prompts. Never open tests/tier4-ladder/fam_*.py or EXPANSION-SPEC.md.

## Answer and grader paragraphs (spec section 4)

**Answer.** As LOGIC: `ANSWER: [["..", ...], ...]`, n houses from house 1, each with its m values in the prompt's
category order; LOGIC's tolerant parser. Unreadable or wrong shape: score 0.

**Grader.** Q = m: category c is right iff every house holds its correct value of c; `score = right / m`. Diagnostic:
`cells_right / (n x m)`. Exact.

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

## Search class definitions (spec 4; definitions only)

**Search classes (generator's propagator).** g0: generalized arc consistency of every clue over the house sets plus
naked/hidden singles per category, to a fixed point, solves the puzzle. g1: not g0, but repeated failed-literal probing
(assume "value v in house h", run g0; a contradiction removes that pair) to a fixed point solves it. g2: not g1.

## Claims to confirm beyond the answer (spec 10.2)

| family | claims |
|---|---|
| LOGIC2 | exactly one arrangement satisfies all clues; search class (definitions g0, g1, g2 of section 4, and `g1r3` if used) |
