# Solver packet: unlock_x

You get ONLY this packet, the exported prompts and the existing solver verify_unlock.py. Never open tests/tier4-ladder/fam_*.py or EXPANSION-SPEC.md.

## X level table (definitions of what each level guarantees)

| base invariant (`fam_unlock.py`) | X regime |
|---|---|
| 1 to 3 passing inputs | REPLACED: exactly 1 |
| front gates stricter towards the end (last 1/10-1/25) | kept at X1-X2; REPLACED at X3+: every front gate passes 1/5 to 1/3 of what reaches it |
| every gate passes 1/40 to 1/2; involves >= 2 inputs; every input feeds >= 2 gates | kept |
| final blocks >= ceil(k/3) | REPLACED: final blocks = 3 = k - 2 |
| front survivors <= NCAP = 30,000; forward-solver success chance <= 1/4 | kept |
| product of two inputs (family >= 4); loop and if/else (family >= 5) | product kept; loop and if/else added at X4 |
| all values within +-10^6, `%` and `//` on non-negative numbers | kept |
| X | ladder | family | added structure |
|---|---|---|---|
| X1 | L9 | 21 | the layout above (more pure checks at the end) |
| X2 | L10 | 22 | NEAR-UNLOCKS >= 3: inputs that pass every gate except the last (counted exactly) |
| X3 | L11 | 23 | flat front (table above), near-unlocks >= 6 |
| X4 | L12 | 24 | every gate condition reads both s and t; one loop and one if/else; near-unlocks >= 10 |

## Grader

Grader: Q = 1;
`wrong_kind` `near-unlock`, `early-fail` (with `gates_passed` / k), `out-of-range`, `unreadable`.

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

## Claims to confirm (spec 10.2)

| family | claims |
|---|---|
| UNLOCK X | exactly one passing input; a near-unlock is an in-range input whose run reaches the last `return False` line of the function and returns False there; their number is at least 3 / 6 / 10 at X2 / X3 / X4 |
