# Measuring and estimating: the detail

SKILL.md sections 1 and 3 give the rules. This file gives the reasons and the measured accuracy.

## Where the figures come from

| Where | Spend | Plan usage and reset time |
|---|---|---|
| Claude Code | `token_counter.py session` (this session; `--spent` prints the spend alone); `token_counter.py --span 1h --since 24h` (any span; `--by project`, `model`, `effort`, `session`, or several at once such as `--by model,effort`) | `token_counter.py limits --probe` (a fresh reading for one small Haiku request; works unattended), or `token_counter.py limits` for the last reading the status line logged |
| Claude apps, and inside any subagent | the `explain-usage` skill, if listed: its JSON totals are measured (skip its chart) | ask the user, as a card (`tbr.py cards reading`), to read Settings > Usage (or `/usage` in Claude Code) |
| API / Agent SDK | the `usage` block of each response | Console |

- A subagent's token figure in its completion notice is its final context size, not its spend. Its spend is roughly requests x context. For a measured figure, have the subagent invoke `explain-usage` as its last step and return the JSON line.
- Raw tokens overstate cached re-reads. Against one fresh input token of the same model, a cache read counts 0.1 on Haiku 5.5, 0.05 on Sonnet 5.5 and Opus 5.5, and 0.025 on Fable 5.2; a cache write 1.25 (kept 5 minutes) or 2 (kept 1 hour); an output token 5. `token_counter.py --effective` and `tbr.py estimate` give this weighted figure per model. Thinking is output, so effort is a major cost lever; `--thinking` shows the thinking share of output.
- Every current model (Opus 4.7 and later, every 5.x model) uses one tokenizer; Haiku 4.5, Sonnet 4.6 and older use another that needs 11 to 28% fewer tokens for the same text (measured).
- Each request is priced on its own, from what its log row says: fast mode doubles input and output on the models that have it, US-only inference adds 10%, a Haiku 5.5 request whose prompt is over 100,000 tokens costs 5 times on every token, batch halves it, and each web search is $0.01. When any of these applied, the counter says how many requests and how much they added. A response that ran the model more than once, or that also ran an advisor or a fallback model, is split into its calls and each is priced for the model that ran it A refusal before any output is billed only in the categories the docs list as billed (bio, frontier_llm, reasoning_extraction); in any other category its tokens are counted but cost $0, and with no category logged it is priced as billed and the report says so. Web searches Claude Code runs as requests of their own are in no log row; the counter takes them from Claude Code's own totals.
- Weighted tokens of different models do not add up: one Opus token costs 40 Haiku tokens. To compare or total across models use `token_counter.py --cost` (list-price dollars; identical to Claude Code's own cost figure on every one of over 300 session totals it was checked against), then show it in the user's unit with `units.py show --usd X`.
- Plans differ in their windows, and readings move in whole percents, so the reading itself cannot gate a small plan-% budget; `tbr.py budget` and the gate convert it at the lowest measured value of a point.
- Claude Code does not log every request as a row. The request that compacts a conversation, and small side requests of an interactive session, appear only in its own running totals, written when a run ends. The counter adds them from there; for a session still running, `token_counter.py session` prints them as NOT included.

## Reading and cache, request by request

`token_counter.py steps` lists every request of one conversation from Claude Code's own log (MEASURED): fresh input, cache writes (5-minute and 1-hour), cache reads and output, each with its list-price cost, plus the context size.

- How reading works: the model keeps nothing between requests, so every request re-sends the whole conversation. The part already in the prompt cache is a cache read (Sonnet and Opus 5.5: 1/20 of the input price); new text (the last reply, tool results, files) is a cache write (1.25x input for 5 minutes, 2x for 1 hour); the uncached tail is plain input (a few tokens in Claude Code). Output is what the model writes, thinking included.
- The check: a request's cache read should equal the previous request's cache read + cache write. `hit` when it does; `miss` when much less was read and the rest was written again (a pause longer than the cache lifetime, or a changed prompt: model, tools or settings), with the extra cost; `compacted` when the context shrank (compaction or restart).
- `--id` picks the session, `--agent list` lists the main conversation and each subagent, `--agent ID` or `all` shows them, `--last N` the latest rows, `--json` for scripts, `--chart F.html` a chart page (cost and tokens of each request by kind), `--follow [--interval S] [--for MIN]` prints each new request as it arrives.
- Totals give the reading share of the cost and what the cache reads saved against the full input price. Priced at list rates (cache writes at the rate the log records), the kinds rebuild Claude Code's own cost exactly (median 1.000 over 1,300+ runs), so the split is exact.
- Use it to see where a session's money goes, to catch cache misses after long pauses (resume soon, or start fresh: `handover.py check`), and to measure the growth per request that the estimate formula below needs.

## Estimate formula

`cost = T x C + G x T(T+1)/2 + T x O`. T is requests (tool calls + 1; parallel calls in one turn are one request), C the context now, G its growth per request, O output per request.

- Claude Code: `tbr.py estimate --turns T --from claude` takes C, G and O from this session's log (MEASURED).
- Claude apps or a subagent: `tbr.py estimate --turns T --usage '<earlier explain-usage JSON>' --usage '<later one>'` derives C, G and O from two snapshots (MEASURED).
- A step that will read new material: `--growth <usual growth + tokens to be read / T>`; one that will write a lot: `--output <tokens to be written / T>`. For the tokens of files or text not yet sent, run `token_counter.py count FILE... --model ID`: ESTIMATED on this computer from the kind of text (judged from its content) and the model's tokenizer, with a likely range, plus the figure when Claude Code's Read tool reads it (its line numbers add about 1.9 tokens per line). Measured on 47 samples, the estimate was off by 3 to 4% on JSON, 8 to 11% on prose, 12 to 15% on code and about 20% on command output on average; on three of this repo's files it was 3 to 7% high. Adding `--exact` gives the model's own count, MEASURED from Anthropic's token counting endpoint: it is free, needs the `anthropic` package (or the `ant` command) signed in with an API key, and sends the text to Anthropic, so use it only when the user agrees. Text to be written: characters / the output rate from `token_counter.py textrate` (2.78 built in). In testing with a fixed 3 bytes per token, a switch from light commands to reading 20 KB files came out 36% low without this and 7% high with it.
- Otherwise `--context C`: this session's measured context if known; for a fresh subagent, the first-request context of an earlier one; with nothing measured, 40000 (ESTIMATED).
- T is the one judgment. Predict it with Sonnet or a stronger model; a Haiku session doubles its own figure. A step chained into one Bash call is 2 requests, not one per command.
- Plan % budgets: `tbr.py gate --unit points --window seven_day --budget 5 --spent auto --turns T --step N` converts at the lowest measured dollars per point (from `evaluator.py model`). With none measured yet, `evaluator.py calibration add --window seven_day --usd-per-point <figure>`, or `evaluator.py percent --save` derives them free from readings already taken.
- The estimate learns: once 3 or more finished steps exist, `estimate` and `gate` multiply by the median of measured / estimated (bounded 0.5 to 3) and say so. `--no-learned` turns it off; `--factor` replaces it.
- No logs (Claude apps): `tbr.py estimate --turns T --context-chars <characters> --model ID` converts at the measured characters per input token (`token_counter.py textrate`; 2.2 built in, scaled for models on the older tokenizer) and uses that model's cache-read weight. On Haiku 5.5 it prices each request whose prompt passes 100,000 tokens at 5 times, and says so.
- Time: `report.py eta --turns T --model ID --effort E` gives the time estimate to show beside every cost estimate.

## Measured accuracy

- When T is known: on four sessions of steady work, `expected` was within 4% of the real raw tokens and within 11% weighted. On one long, varied conversation, raw tokens were off by 10% on average (at most 32%) and `high` always covered them, but the weighted figure missed by 4 to 7 times in the worst of five forecasts, because large writes and one context re-write dominate weighted cost. So for dollar, % and other weighted budgets: set `--output` and `--growth` from what the step will do, keep steps small, re-measure after every step, and hold in reserve the context re-write figure that `estimate` prints.
- T itself, on 8 small tasks (38 executions): with Sonnet or Opus predicting, the real count went above 1.5 times the prediction once (at most 1.67 times). With Haiku predicting, 14 times (at most 3.5 times). Tasks of dozens of requests per step were not tested.
- Plan figures written without `tbr.py estimate` left out the context re-read and were 3 to 6 times below what the gate then measured.
- A cache re-write (after a pause longer than the cache lifetime, or after compaction) cost about 10 times a normal request in one measured case.

## Counter options

`--span 1m|30m|1h|1d|1w` (or any N plus m/h/d/w), `--since 30m|6h|7d|30d|all`, `--until`, `--by project|model|effort|session|tool` (one, or a comma list such as `model,effort`), `--project NAME`, `--effective`, `--cost`, `--thinking`, `--csv`, `--anchor <reset time>`; subcommands `limits [--probe]`, `session [--spent]`, `rates [--save]`, `textrate`, `count FILE... [--model ID] [--exact]`. The weights and prices are one table, `scripts/models.json` (prices checked on the date it carries); dated, provider-prefixed and `[1m]` model ids resolve to their table row, and a saved rate for one model never prices a newer one. A model without a price there is weighted like Haiku and gets no dollar figure. `rates` leaves out session totals that hold specially priced requests or web searches, because Claude Code's own figure for those is not known to follow the same rules. An unlogged request (see above) takes the effort the conversation had at that time. It also reads OpenAI Codex logs if present; `--tool claude` leaves them out.

## Plan limits (baseline evaluator)

`evaluator.py` measures the account rather than one task; EVALUATOR.md has the details. `account --plan <label> --probe` labels the plan; `percent` gives what one point was worth from readings already taken (`--detail` adds the tokens of each point by model and effort); `calibrate --points 1` measures it with a fixed workload (other Claude platforms idle); `sessions` gives each session's share of plan points; `external add` counts usage seen elsewhere; `calibration add` enters figures measured elsewhere; `model` shows what the gate uses; `bench` monthly then `compare` flags tasks whose cost changed.
