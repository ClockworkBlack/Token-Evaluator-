# Findings waiting on unmerged branches (as of 11 Dec 2026)

`main` stops at 7 Dec (`97e29ec`). Five branches carry measurements made since. This page gives each one's headline numbers and where the detail is. It does not copy them: once a branch merges, its line here becomes a pointer to RESULTS.md. Labels as in [calibration-by-plan.md](calibration-by-plan.md).

| Branch | Date | What it holds |
|---|---|---|
| `claude/magical-ritchie-mm5f44` | 10 Dec | prices and token counts checked against real sessions |
| `claude/eager-galileo-9g5zpo` | 10–11 Dec | 600-run baseline on ten tasks; suite v3 (built, not run) |
| `claude/charming-galileo-bpej0j` | 10 Dec | harder-evals verification run |
| `claude/tender-brahmagupta-vrjbk7` | 10–11 Dec | hardest-evals: ladders, shared tasks, cost per task passed, plan % per task |
| `ccr-7b0f6c83-f8vwt5` | 9 Dec | orchestrator Opus/high preferred (provisional; no data cited) |
| `ccr-67329ae2-cwx5pb` | 11 Dec | the parent folder `updates in repo` (now also on this branch) and session tooling |

## Prices and token counts (`magical-ritchie`, RESULTS.md section 14 there; `scripts/models.json`, `token_counter.py`)

- **Input text is about 2.2 characters a token on the current tokenizer**, not 2.78 (that is the reply-text rate) and not the 3.5 the handover reader used. MEASURED on 47 samples:

  | Kind | Characters a token | 10th–90th percentile |
  |---|---|---|
  | JSON | 2.02 | 1.95–2.05 |
  | Prose | 2.68 | 2.23–2.85 |
  | Code | 2.38 | 1.62–2.84 |
  | Command output | 1.95 | 1.56–2.73 |

  - Judging the kind from the content leaves a 10.8 % mean error; one rate for everything leaves about 17 %.
  - Two other branches agree:
    - a 183 kB ladder prompt was 125,843 tokens, 1.45 characters a token (`tender-brahmagupta`, `tests/tier4-ladder/chain4.py`);
    - a check's 108,521-character prompt was about 55k tokens, not the 39k estimated at 2.78 (`charming-galileo`, `handoff/checks/check3-2026-12-10.txt`).
- **Two tokenizers.** Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2 and Opus 4.8 count identically. Haiku 4.5 and Sonnet 4.6 need 11–28 % fewer tokens for the same text.
- **The Read tool adds 1.883 tokens a line plus 128 a read** (within 2.5 % on 4 files).
- **Price rules confirmed to the cent against Claude Code's own cost:**
  - fast mode costs ×2 (Opus 5.5 and Fable 5.2);
  - web search is $0.01 each, a separate request that no log row shows;
  - **Haiku 5.5 costs ×5 on every token kind when the prompt is over 100,000 tokens.**
  - From the documentation, not run: batch ×0.5; US-only inference ×1.1; a refusal before any output is billed only in three categories.
- **Cache reads cost the model's own weight:** Haiku 0.1, Sonnet and Opus 0.05, Fable 0.025. Three places in the skill used a flat 0.1 and now use the right weight.

## The 600-run baseline (`eager-galileo`, `tests/live/evaluator/baseline-10x-2026-12/`)

- **Setup:** 10 tasks × 4 models × 5 efforts × 3 repeats, from 22:01 on 10 Dec to 05:37 on 11 Dec, on account E. 534 of 600 passed; 766.8M tokens.
- **Cost: $610.57 by the bench's counter, which misses the Haiku long-prompt price.** Claude Code's own cost is $15.18 higher on 20 Haiku runs, so about $626.
- **Max effort lowered passes** for Sonnet, Opus and Fable: 22–23 of 30, against 28–30 at medium or high. Those failures were 31 timeouts at 40 minutes, all at xhigh or max, and 9 replies past the 128,000-token output limit.
  - Main's "Max costs 5 to 10 times Low, no accuracy gain" holds on easy tasks.
  - On hard tasks max cost up to 61 times low in tokens.
- **Haiku's weak spots:**
  - definition: 0/6 at low and medium, 3/3 at xhigh and max;
  - inventory (480 events, no tools): 0/15.
- **Token mix:** about 93.5 % of tokens are cache reads and 3.7 % output.
- **A one-request run's fixed overhead:** Haiku 3,519 tokens, Sonnet 2,697, Opus 2,765, Fable 4,123.
- **Token totals match Claude Code's in 569 of 569 runs** (the 31 timeouts have none). `summary.md` says 600 of 600: wrong.
- **Plan readings** are in [calibration-by-plan.md](calibration-by-plan.md) (account E).

## Harder suites, verification (`charming-galileo`, `work/harder-evals/verify/SUMMARY.md`)

- **The hardened suites still do not separate Haiku 5.5 low from Sonnet 5.5 medium.**
  - tier3: Haiku passed 0, 8, 9 and 11 of 12 (one reply had no code block); Sonnet passed 12 and 11.
  - tier3tools: both passed 4/4 every time.
- **Tool runs cost more than main says:** Haiku $0.31–0.86 a run (main: about $0.10), Sonnet $0.78–0.88 (main: about $0.6).

## Hardest evals (`tender-brahmagupta`, RESULTS.md section 14 there; `work/hardest-evals/`)

- **The budget ladder:** $126.67 → $486.67 → $517.78 → $706.67 as the owner added scope.
  - The plan's high was $636, with about $420 expected.
  - **Spent: about $501** (MEASURED $296 + ESTIMATED $204, mostly timeouts charged at their ceiling); about 15 % over the expected figure.
  - Time: 19 h 45 min estimated, 13 h 51 min actual.
- **No plan reading was taken:** the owner declined the probe. Its `REPORT.md` line "Weekly: not reported by this account" means not read.
- **Output speed, thinking included** (MEASURED, 90th percentile, tokens a second): Haiku 300, Sonnet 215, Opus 150, Fable 135.
  - The ceiling for one 1,200-second call: Haiku $0.18, Sonnet $2.58, Opus $3.60, Fable $6.48.
- **Cost per task passed, nine hard tasks, failed attempts included:**

  | Setting | Passed | Cost a pass | Output tokens a pass |
  |---|---|---|---|
  | Haiku low | 9/9 | **$0.023** | 43,534 |
  | Haiku max | 6/9 | $0.152 | 298,999 |
  | Sonnet medium | 8/9 | $0.487 | 46,579 |
  | Sonnet max | 8/9 | $1.084 | 106,808 |
  | Opus high | 8/9 | **$0.473** | **21,650** |
  | Opus max | 9/9 | $0.897 | 44,272 |

  Fable was blocked by its weekly limit. Source: `work/hardest-evals/charts/cost_per_pass_hard.json`. Settings that passed used 3.5 to 51 times the output tokens of the cheapest setting on the same task.
- **Max effort raised a ladder horizon in 3 of 20 family runs** (first chain) and 7 of 12 (second chain). All 19 failed max calls in the first chain were timeouts.
- **Plan % per task** for Pro, Max 5x, Max 20x and Ultra is charted in `work/hardest-evals/charts/plan-usage/`.
  - It prices "Ultra week" at $9.00 a point, which is account A's low figure (see [corrections.md](corrections.md)).
  - Its Max figures are Pro × 5 and × 20.
- **The handover alert fired URGENT at 59 % context.** The session depth was 2 of 8.

## Routing (`ccr-7b0f6c83`)

- `defaults/routing.json` handoff planning: **orchestrator `opus/high`, was `opus/medium`**, marked provisional and pending tests; the evaluator role was dropped.
- This matches what the Compiler sessions used in practice (an Opus/high lead).
