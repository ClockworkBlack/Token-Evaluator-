# Update 1

Compiled 2026-12-11 (UTC), on top of the base folder [`../`](../README.md) (written 2026-12-11 20:22 UTC on branch `ccr-67329ae2-cwx5pb`, commit `4d63ae5`, copied here unchanged). Like the base folder, it holds only what is not already written down in this repository's `main`, and points at the rest. **Every figure carries the date and UTC time of the readings or runs it rests on.**

## New here

| File | What it adds |
|---|---|
| [calibration-by-plan.md](calibration-by-plan.md) | **Pro, Max and Ultra measured on one account** (2026-12-07 and 08, from the Compiler project's sessions), the plan timeline with every change and reset, Ultra re-measured over 600 readings (2026-12-10 22:01 to 2026-12-11 05:36 UTC), and **Ultra's weekly Fable limit** identified and sized. |
| [plans.json](plans.json) | The same, machine-readable, each figure with its UTC span and kind. |
| [measurements-since-base.md](measurements-since-base.md) | Headlines and locations of five branches' measurements made after `main` (2026-12-09 to 2026-12-11), plus what the Compiler sessions learned about measuring. |
| [open-items.md](open-items.md) | Corrections to the base folder, conflicts between sources, and what is still unmeasured. |

## Sources checked (all branches of both repositories, 2026-12-11 about 20:40 UTC)

| Repository, branch | Last commit (UTC) | Used for |
|---|---|---|
| Token-Evaluator-, `main` | `97e29ec`, 2026-12-07 | what is already present (`RESULTS.md` 1-13, `docs/plans.md`, `defaults/measured.json`) |
| Token-Evaluator-, `ccr-67329ae2-cwx5pb` | `4d63ae5`, 2026-12-11 20:22 | the base folder |
| Token-Evaluator-, `claude/eager-brahmagupta-eafxl0` | `5d6361d`, 2026-12-11 20:25 | the same base folder, copied by another session (open item 13) |
| Token-Evaluator-, `claude/eager-galileo-9g5zpo` | `b8fc529`, 2026-12-11 19:59 | 600-run baseline and its plan readings |
| Token-Evaluator-, `claude/tender-brahmagupta-vrjbk7` | `33eeea7`, 2026-12-11 20:21 | hardest suites, cost per task, plan-usage charts, Fable refusal |
| Token-Evaluator-, `claude/magical-ritchie-mm5f44` | `5aa09ff`, 2026-12-10 | pricing and token counts against real sessions |
| Token-Evaluator-, `claude/charming-galileo-bpej0j` | `fff5163`, 2026-12-10 | harder-suite verification |
| Token-Evaluator-, `ccr-7b0f6c83-f8vwt5` | `cba5352`, 2026-12-09 | orchestrator default |
| Token-Evaluator-, `ccr-77afe032-o2v32z`, `ccr-f5a1360b-tgzqci` | `e4156b0`, 2026-12-06 | nothing new (older than `main`) |
| Compiler, `ccr-5de7fa6e-ud0c6z` (same files on `ccr-5756739d-dxf694`, `ccr-c51c927a-rdkhdg-merge`, `ccr-f177fc09-nrpnrs`) | `bf89c0b`, 2026-12-08 04:08 (TOKEN-ALLOCATION.md) | Pro, Max and Ultra calibration; step 5, step 6 and fold run records |

None of these branches is merged into `main` yet. Once they are, these pages should point at the merged records instead of summarising them.
