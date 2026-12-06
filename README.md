# Token Evaluator

A Claude skill that runs your tasks inside a token or plan-usage budget. It measures what every task really cost and tells you what your Claude plan's limits are worth.

- **Before a task**, it estimates the cost from your own usage logs. It picks the cheapest model and effort that is safe for each step, for itself and for every subagent.
- **During the task**, it measures spend after every step. It stops before your budget or plan limit runs out, leaving a checked handoff, and resumes on its own after the limit resets.
- **After the task**, it puts each estimate beside the measured usage and reports the precision of the estimates and the accuracy of the result.
- **Across months, models and plans**, a baseline evaluator measures what one percent of your 5-hour and weekly limits is worth in tokens. It reruns fixed benchmark tasks and tells you whether tasks got more expensive or your allowance changed.

It works on any Claude plan (Free, Pro, Max, Ultra, Team, Enterprise) and any model (Haiku, Sonnet, Opus, Fable, and models released later). It needs only Python 3.8 or later.

## Install in Claude Code (2 minutes)

```
git clone https://github.com/ClockworkBlack/Token-Evaluator-.git
cd Token-Evaluator-
python3 install.py --statusline
```

This copies the skill to `~/.claude/skills/token-budget-runner/` (every project) and runs the offline self-test, which must report "0 failed". `--statusline` records your plan usage on every status-line refresh at no cost. Other options:

| Option | Does |
|---|---|
| `--project <folder>` | installs for one project only |
| `--permissions` | lets Claude Code run the skill's own three scripts without asking each time; nothing else is allowed |

You can also install by hand: copy the folder `skill/token-budget-runner` into `~/.claude/skills/`.

Then check that the counter reads your Claude Code version correctly. This sends one small request:

```
python3 ~/.claude/skills/token-budget-runner/scripts/selftest.py --live
```

## Install in the Claude apps (web, desktop, mobile)

1. Download [`dist/token-budget-runner.skill`](dist/token-budget-runner.skill) from this repository.
2. In Claude, open **Settings > Capabilities**, find **Skills**, and upload the file. (The menus were not checked from this test setup and may be worded a little differently.)

Code execution must be on for the scripts to run. In the apps, the skill measures usage through the plan percentage in **Settings > Usage**, and through the `explain-usage` skill where your account has it. Token-level logs exist only in Claude Code, so in the apps:

- estimates are made from the length of the conversation and files, at 2.78 characters per token (measured on this account's replies; `token_counter.py textrate` measures yours where logs exist);
- dollars per plan point come from a calibration on the same account, entered with `evaluator.py calibration add`;
- nothing saved lasts past the conversation, so put your default mode in your project instructions or memory, for example "Token budget mode: Make It Go".

**Already uploaded an older copy?** Upload the current `dist/token-budget-runner.skill` again. The copy on the account this was built on was an early version: SKILL.md alone, with none of the scripts.

`tests/apps/apps_sim.py` checks the package the way the apps run it: unzipped into an empty folder, with no logs, no `claude` command and only Python on the path.

## How to use it

Just talk to Claude. The skill switches on whenever a budget, a usage limit, a token count or "make it go" comes up.

### Choosing a mode

The first time the skill runs, Claude explains the two modes once and asks which you want, and whether to keep it as your default. After that it uses your default without asking. Change it whenever you like, by saying so ("always make it go") or with:

```
python3 ~/.claude/skills/token-budget-runner/scripts/tbr.py mode go            # or: interactive
python3 ~/.claude/skills/token-budget-runner/scripts/tbr.py mode go --project  # this project only
python3 ~/.claude/skills/token-budget-runner/scripts/tbr.py mode --clear       # ask again each time
```

Naming a mode in a request ("make it go", "plan it first") always overrides the default.

### Setting a budget

When a request names no budget, Claude explains it before starting:

> The budget is a cap on how much of your plan this task may use before I stop and leave a handoff. You can give it in three units:
> - Percent of your weekly limit (your plan reading is at 24% now).
> - Dollars at list price, which is how the skill measures spend.
> - Tokens.

Answer with any amount: "3%", "$20", "500k tokens". Or say "use the estimate": the budget is then what the task is estimated to need, the plan's high total plus the reserve (before a plan exists, the median cost of your past tasks). Claude converts it into the other two units, using this account's measured value of one plan point and this session's measured price per token, and every step is gated against it. You can also set it yourself:

```
python3 ~/.claude/skills/token-budget-runner/scripts/tbr.py budget            # the explanation, with your figures
python3 ~/.claude/skills/token-budget-runner/scripts/tbr.py budget 3%         # or '$20', or 500k tokens
python3 ~/.claude/skills/token-budget-runner/scripts/tbr.py budget 3% --default   # keep it for later tasks
python3 ~/.claude/skills/token-budget-runner/scripts/tbr.py budget estimate   # the normal amount: the plan's high total plus the reserve
```

A percent is how many points of the limit the task may use, not the level to stop at; every task already stops when the plan reaches 90% (`stop_at_plan_pct`).

### Interactive mode: plan first, then go

> "I want to migrate our test suite from Jest to Vitest; about 200 test files. Budget: 10% of my weekly limit. Estimate it first."

Claude does the following:

1. It reads your project and measures your current usage.
2. It writes a plan. Each step gets a model, an effort level and a high estimate, and the plan shows the total against your budget and plan reading.
3. **It waits for your go-ahead.** Change anything you like first.
4. It runs the steps. Each one is gated on measured spend and checked by a test that can fail.
5. At the end it always shows the evaluation report: estimated against actual usage for every step, estimate precision, checks passed, and your verdict.

### Make It Go mode: hands off

> "Make it go: add input validation to every API handler and make the tests pass."

Claude runs straight through by your saved standards, without stopping for questions. It can set up permissions first, using the skill's own rules and the `fewer-permission-prompts` skill where you have it, so nothing holds the run up. At the end it asks whether you want the evaluation report, or shows it, or skips it, as your standards say.

Your standards (shown below with their defaults):

```
python3 ~/.claude/skills/token-budget-runner/scripts/tbr.py standards
  mode_default                       the mode when you name none (empty: ask; set with tbr.py mode)
  budget             1,000,000 tokens  used when the request names no budget
  reserve            10%
  max_tier           D               strongest model tier used without asking (A haiku ... D fable)
  report_after_go    ask             ask | always | never
  schedule_resume    ask             schedule a resume when a limit stops the task
  apply_permissions  ask             ask | auto | never
  stop_at_plan_pct   90              no step starts while a plan window is above this
  log_to                             folder or git repo to log every task report to
```

Change one with `tbr.py standards --set report_after_go=always`. Add `--project` to keep a setting for one project only.

### The evaluation report

```
python3 ~/.claude/skills/token-budget-runner/scripts/tbr.py report --verdict accepted
```

The report shows, for every step:

- the plan's estimate and the gate's estimate;
- the measured spend, taken from Claude Code's log;
- whether the step stayed under its high estimate;
- whether its check passed.

It ends with the task total, how far your plan percentage moved, the mean and worst estimate error, and your verdict. Each report is filed in history, so you can see whether estimates improve over time.

## The baseline evaluator: your plan, measured

`scripts/evaluator.py` measures the account rather than one task. The full guide is in [EVALUATOR.md](skill/token-budget-runner/EVALUATOR.md). The short version:

```
E=~/.claude/skills/token-budget-runner/scripts/evaluator.py

python3 $E account --plan pro --probe     # label your plan; shows its windows, limits, model capacities
python3 $E percent                        # what 1% of each window was worth, from readings you have (free)
python3 $E calibrate --points 1           # spend 1-2% of the plan on a fixed workload to measure it
python3 $E bench                          # fixed benchmark tasks; rerun monthly
python3 $E compare                        # did a task get more expensive? did a point shrink?
python3 $E compare --by plan --data ~/token-data   # Free vs Pro vs Max vs Ultra, side by side
python3 $E history                        # the longest usage history your logs hold
python3 $E export --to ~/token-data --git --push   # log numbers (no prompts, no IDs) to a repo
python3 $E platforms                      # what can be measured on each Claude platform
python3 $E sessions --session current      # mid-session: this session's spend, share of the plan, time to the stop
python3 $E external add --source laptop --usd 41.20   # usage from elsewhere, so it is not counted as yours
python3 $E calibration add --window seven_day --usd-per-point 9.50   # a figure measured elsewhere
python3 $E model                          # the figures the gate and estimates use now
```

**Calibrating while a session is already running.** You do not need an idle account or a fresh session. `sessions` splits the usage since any time (`--since 5h`) by session, gives each its share of the plan points, and for one session its spend per hour and how long until the plan reaches your stop. Usage the local logs cannot see (another computer, the apps, another cloud session) goes in with `external add`, before and after; `percent` subtracts it, and marks a point it cannot account for as a lower bound instead of counting it as yours.

**Automatic updates.** Every measurement (`percent --save`, `calibrate`, `calibration add` or `import`, a finished task report) rebuilds the calibration model in the data folder. The gate and the estimates read it on their next run: `--unit points` budgets are converted at the lowest measured dollars per point, and once 3 steps have been measured, estimates are corrected by the median measured ÷ estimated ratio. Nothing asks for permission; `--no-learned` turns the correction off for one command.

**Monthly check:** run the same `bench` command once a month. `compare` flags a task whose token cost changed (CHANGED when p < 0.05 and the change is 10% or more). `calibrate` shows whether one point of your plan buys fewer tokens than it did.

**Comparing plans:** run `account --plan <label>`, `calibrate` and `bench` on each account, export them all to one repository, and run `compare --by plan --data <repo>`.

**What platforms can be measured:**

| Platform | What is measured |
|---|---|
| Claude Code: terminal, IDE, desktop app | everything: tokens per request, model, effort, plan readings |
| Claude Code on the web | everything, until the cloud session ends. Export to a repository before it does |
| Claude apps: chat on web, desktop and mobile | plan percentage. Record what Settings > Usage shows with `evaluator.py reading 37 --window five_hour --platform mobile`; spend from `explain-usage` where listed, else from text length |
| API and Agent SDK | each response's `usage` block |

All platforms on one account share the same plan limits. Usage you make elsewhere moves the reading but is not in the local logs: calibrate while the other platforms are idle, or record their totals with `external add`.

**New models and prices:** `token_counter.py rates` learns each model's price from Claude Code's own cost figures and flags a new or changed one. `rates --save` keeps the learned prices. Windows, capacities and plan labels are all read from what Claude Code reports, so a new model or plan needs no code change.

## What was measured

Everything the skill claims was measured on real Claude Code sessions. [RESULTS.md](RESULTS.md) has the figures. A few of them:

- The token counter matched Claude Code's own totals exactly on every session checked (over 300). Its dollar figures matched to the cent.
- On the account tested, one percent of the weekly limit was worth at least $25.75 of mostly Sonnet (low effort) agentic work at list price, about 34.5 million tokens. Points spent on mixed Fable, Opus and Sonnet work measured at least $7 to $16. All are lower bounds: a second session (Opus at max effort, $744 of usage over two days) was using the same account the whole time, and its share of each point could not be recovered. **What a point buys depends on the work, and on whether anything else was using the account at the time.** Calibrate with the models you actually use, and record other usage with `external add`.
- Fable 5.2 was right in 36 of 36 tier-test runs at low, medium, high and xhigh effort, including a trap task where Haiku at low effort was right in 2 of 11. On these short tasks its effort level changed neither the score nor the price.
- Every model tested (Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2) has a 1,000,000-token context window and a 128,000-token output limit in Claude Code.
- Cheaper settings got the same tasks right as Opus once the prompt told them to read the documentation beside the data first.

Only one account (labelled Ultra) was available for testing. The figures for Free, Pro and Max come from running `calibrate` and `bench` on those accounts; the tools are built for exactly that.

## Repository layout

| Path | What it is |
|---|---|
| `install.py` | installer |
| `skill/token-budget-runner/SKILL.md` | the skill's instructions to Claude |
| `skill/token-budget-runner/EVALUATOR.md` | the baseline evaluator guide |
| `skill/token-budget-runner/scripts/tbr.py` | task folder, budget, plan gate, ledger, handoff, resume, modes, standards, report, permissions |
| `skill/token-budget-runner/scripts/token_counter.py` | tokens and list-price dollars from Claude Code's logs at any span (1 minute to all time), plan limits, price learning |
| `skill/token-budget-runner/scripts/evaluator.py` | baseline evaluator: account, calibrate, percent, bench, compare, history, export |
| `skill/token-budget-runner/scripts/statusline_logger.py` | status line that records plan usage, reset times and effort |
| `skill/token-budget-runner/scripts/selftest.py` | 163 offline checks, plus `--live` |
| `dist/token-budget-runner.skill` | the packaged skill, for uploading to Claude |
| `RESULTS.md` | every measurement, with its figures and what is still untested |
| `tests/` | every harness, input and result |

### Tests

The ones under `tests/live/` and `tests/tier-round3/` start real Claude Code sessions and spend real usage; the rest are offline.

| Path | What it tests | Real sessions |
|---|---|---|
| `tests/live/limits/` | plan readings, what one percent of the plan is worth, the price table | yes |
| `tests/live/counter/` | the counter against Claude Code's own totals: long, subagent, resumed, forked and compacted sessions, then every session on the machine | yes |
| `tests/live/e2e_live.py`, `tests/live/resume/` | light mode, a measured stop with scheduled resumes, a kill mid-step | yes |
| `tests/live/permissions_live.py` | which commands an unattended run may use | yes |
| `tests/live/overhead.py` | what the procedure costs, from the stored runs | no |
| `tests/tier-round3/` | whether stronger models are needed, Fable included; `summary.py` recomputes every figure | yes (`summary.py`: no) |
| `tests/turns/` | how well a model predicts its own request count; `analyze.py` recomputes | yes (`analyze.py`: no) |
| `tests/estimate/` | accuracy of the cost formula | no |
| `tests/mutation/` | planted bugs the self-test must catch | no |
| `tests/apps/` | the packaged skill run as the Claude apps run it: no logs, no `claude`, nothing saved | no |
| `tests/scale/` | a 100,000-request log totalled exactly | no |
| `tests/routing/`, `tests/tier-round1/`, `tests/tier-round2/`, `tests/e2e/`, `tests/baselines/`, `tests/reference/` | earlier rounds, kept as run | - |
