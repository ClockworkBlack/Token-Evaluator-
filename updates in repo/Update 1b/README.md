# Update 1 (11 Dec 2026)

Everything learned about token budgets and plan calibration since `main` (7 Dec) and since the first [updates in repo](../README.md), gathered from every session's branch in this repository and from the Compiler repository's sessions that ran the skill. Nothing here repeats what is already written. Where a fact has a home, this folder points to it, and the parent folder's files are not repeated.

## What changed most

1. **Pro, Max and Ultra are all calibrated.** The Compiler sessions of 7–8 Dec ran one account on Pro, then Max (most likely 5x), then Ultra, and read both windows around every wave of agents. See [calibration-by-plan.md](calibration-by-plan.md).
2. **The account this repository calls "Ultra" was most likely not Ultra.** It had no 5-hour window; the real Ultra had one. It was the plan before Pro, and it ran in the same week as the Compiler sessions, so its "$6.4–12.6 a weekly point" misses their spend. The better figure is at least $18.1 a point.
3. **A newer account (10–11 Dec) has a Fable-only weekly limit,** hit on 11 Dec. It resets 17 Dec at 05:00 UTC. Its overage-included window filled faster than the weekly one and reached 101 %.
4. **Input text is about 2.2 characters a token, not 2.78,** and Haiku 5.5 costs ×5 on prompts over 100,000 tokens. Both are on unmerged branches.

## Files

| File | What it adds |
|---|---|
| [calibration-by-plan.md](calibration-by-plan.md) | Which account was which plan and when; dollars and tokens a point for Pro, Max, Ultra and the two unlabelled accounts; points per agent by role; how the plans compare; windows and limits seen |
| [plans.json](plans.json) | The same, machine-readable. It supersedes [../plans.json](../plans.json) where they differ |
| [compiler-sessions.md](compiler-sessions.md) | From the Compiler sessions: model and effort trials, estimates against actuals, failures, and lessons for the skill |
| [unmerged-branches.md](unmerged-branches.md) | Headline numbers of the five branches not yet on `main`, with pointers |
| [corrections.md](corrections.md) | 17 statements that newer evidence overturns, and which source wins |
| [open-items.md](open-items.md) | New open items, each with what we expect |

## Sessions and branches checked

| Source | State | Used for |
|---|---|---|
| Token-Evaluator `main` (`97e29ec`, 7 Dec) | base | what is already present (RESULTS.md, `docs/plans.md`, `defaults/`) |
| `ccr-67329ae2-cwx5pb` (11 Dec) | the parent folder, copied here unchanged | avoiding double data; corrected in [corrections.md](corrections.md) |
| `claude/magical-ritchie-mm5f44`, `claude/eager-galileo-9g5zpo`, `claude/charming-galileo-bpej0j`, `claude/tender-brahmagupta-vrjbk7`, `ccr-7b0f6c83-f8vwt5` | unmerged | [unmerged-branches.md](unmerged-branches.md); plan data for account E |
| `ccr-77afe032-o2v32z`, `ccr-f5a1360b-tgzqci` | already in `main` | nothing new |
| Compiler: all 48 branches searched; canonical files on `ccr-c51c927a-rdkhdg-merge` (`handoff/2026-12-06-merge/`, `handoff/2026-12-05-queue-fold/`, `handoff/2026-12-08-fold/`) | – | calibration of Pro, Max, Ultra and account A; [compiler-sessions.md](compiler-sessions.md) |

The Compiler's `research/`, `chain/` and `kit/` folders hold nothing on plan usage. Its "chain judge" credit figures are another service's credits, not Claude plan usage, and are left out.

## Rules this folder follows

- A figure appears once. If it is already on `main` or in the parent folder, this folder points to it. Facts that sit only on unmerged branches are summarised once and become pointers when those branches merge.
- Every figure carries its label (MEASURED, ESTIMATED, DERIVED, INFERRED) and its source as `branch:path`.
- No raw data, prompts, session IDs or account details are copied.
- Nothing in the skill, RESULTS.md or `defaults/` was changed. The priors wait for the owner to name the plans ([open-items.md](open-items.md) items 1–2).
