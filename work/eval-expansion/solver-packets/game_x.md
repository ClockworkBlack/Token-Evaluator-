# Solver packet: game_x

You get ONLY this packet, the exported prompts and the existing solver verify_game.py. Never open tests/tier4-ladder/fam_*.py or EXPANSION-SPEC.md.

## X level table (definitions of what each level guarantees)

| X | ladder | family | added structure |
|---|---|---|---|
| X1 | L9 | 31 | APERIODIC: no (preperiod p0, period p) with p0 + 2p <= N + 1 fits g(0..N). Deliberately conservative: it rejects every purely periodic set of M7 and a few more by chance tail matches. |
| X2 | L10 | 32 | DECOYS >= 2. A decoy under misreading mi is a move legal under BOTH the real rules and mi that does not win, yet leaves value 0 under mi's values. m1: values with takes only (no splits); m2: splits into equal parts also allowed; m3: "take any number from 1 to the largest in the set". |
| X3 | L11 | 33 | DECOYS >= 3, the take set does not contain 1 (heaps with no move stay: the existing sentence), the winning move is a split |
| X4 | L12 | 34 | DECOYS >= 4, every heap has value >= 2 and no two heaps have equal value (no pair cancels) |

## Grader

Grader: Q = 1;
`wrong_kind` in tie order `decoy-m1`, `decoy-m2`, `decoy-m3`, `legal-losing`, `illegal`, `unreadable` (never shown).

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
| GAME X | exactly one winning move; the aperiodicity test of 6.2 X1; decoys as defined in 6.2 X2 (m1-m3, legal under both rule sets); at X4 every heap value >= 2 and pairwise different |
