# Nifty ideas

Twelve ways to use Token Budget Runner. In each one, `S` stands for the scripts folder: `~/.claude/skills/token-budget-runner/scripts`. In a real command, write the full path. You can also just say the idea to Claude in plain words.

## 1. Set a spending cap before you start
Choose how much of your plan a task may use before it stops and hands off. Change it later if needed.
Say: `Use token-budget-runner with a budget of 5% of my plan: <task>`
Under the hood: `python3 S/tbr.py budget 5%`. A percent needs one plan reading first (tell Claude your `/usage` percent once). Until then use tokens: `python3 S/tbr.py budget "500k tokens"`.

## 2. Never lose work at the limit
When the budget or the plan limit is near, Claude writes a checked handoff and a resume prompt. Paste the prompt into a new session, or let it schedule the resume for you.
`python3 S/tbr.py seal` checks the handoff. `python3 S/tbr.py schedule --tool claude --at auto --model sonnet --effort medium` prints a ready resume time and prompt. It needs a plan reading on record; otherwise pass `--at <time>`.

## 3. Evaluate overnight, check in every few hours
Start a long model-by-effort evaluation, then ask for a progress report every 6 hours. Look at it over breakfast.
`python3 S/evaluate.py run --suite tier1 --models all --efforts all`
`python3 S/orchestrate.py checkin --interval 6h --scope project`

## 4. See the cost before you run a big evaluation
Get a rough cost and time first. Nothing is spent.
`python3 S/evaluate.py estimate --suite tier1 --models current --efforts low,high`

## 5. Try a cheaper model on your real task
Describe your own task and add a check that decides pass or fail. The skill runs it on each model and effort so you can see where the cheap one is good enough.
`python3 S/evaluate.py run --suite custom --task "<your task>" --check "<command that exits 0 on success>" --models current --efforts low,medium`

## 6. Ask "what if I had used another model?"
After a task, compare it with other models and efforts: usage %, tokens, credits and time (add `--advanced` to include a rough energy estimate; it is optional and off by default).
`python3 S/report.py whatif --usage-json '{...}' --model sonnet --effort medium`
(Claude fills in the usage for you when you ask after a task.)

## 7. Hand off between phone and laptop
Start on your phone, push the handoff to a branch, paste the resume prompt on your laptop. Details are in [platforms.md](platforms.md#4-claude-mobile-app-ios-and-android).
`git pull`, then in Claude Code: `Use the token-budget-runner skill. Resume the task in <folder>: run tbr.py status.`

## 8. Weekly usage audit
Once a week, see usage by project and whether the numbers agree with each other. Pair it with tips.
`python3 S/report.py audit --since 7d`
`python3 S/report.py tips --since 7d`

## 9. Team shared defaults
Save the team's defaults in the project so everyone gets the same behavior. Put the line "Token budget: Make It Go; show usage %" in your project instructions, and save the rest per project.
`python3 S/prefs.py set budget.default 5% --scope project`
Note: `.tbr/` is gitignored on purpose. Share defaults as written instructions, not as data files.

## 10. One orchestrator, many named children
Let one session plan the work and open a named child session for each step, each on the model and effort the step needs.
`python3 S/orchestrate.py spawn-plan --root <task folder>`
`python3 S/orchestrate.py decide-open --root <task folder> --step 1`
Child names look like `myapp · step 2 Tests · sonnet/medium`.

## 11. Preview a chart before keeping it
Draw a chart from sample data, look at it, and only then save it. Make your favorite the default.
`python3 S/charts.py sample --function model_whatif --out sample.json`
`python3 S/charts.py render --function model_whatif --data sample.json --out chart.html --text`
`python3 S/charts.py save-default --function model_whatif --chart hbar_sorted --scope alltime`

## 12. Make It Go on small chores
For small, clear jobs, skip every question. Claude uses your saved settings and shows a short summary at the end.
Say: `Use token-budget-runner. Make it go: rename these files and update the imports.`
Always on: `python3 S/tbr.py mode go` (add `--project` for this project only).
