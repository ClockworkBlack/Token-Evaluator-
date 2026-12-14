# Privacy: where your data lives

Short version: everything stays in your own folders. Nothing is written into this repo, and nothing is sent anywhere by the skill.

## Where each kind of data goes

| Data | Where | Shared with anyone? |
|---|---|---|
| **All Time** settings and saved chart defaults | `$TBR_HOME` if you set it, else `~/.claude/token-budget-runner/` | No |
| All Time evaluation runs (`evals/`) | Same folder | No |
| Plan label, calibration and benchmarks, saved mode and standards | `~/.claude/token-budget-runner/` (or the folder in `$CLAUDE_CONFIG_DIR`) | No |
| Plan-usage readings from the status line | `statusline.jsonl` in that same folder | No |
| **This project** settings | `<your project>/.tbr/` | No. `.tbr/` writes its own `.gitignore`, so git never commits it. |
| Project mode and standards | `<your project>/.claude/tbr-standards.json` (settings only, no usage data) | Only if you commit it |
| A task's handoff, ledger and checks | the `handoff/` folder inside the task folder you chose | Only if you commit it |
| Custom location | any folder you name with `prefs.py set logs.location <folder path>` (values: `home`, `project`, or a path) | No |

Check the two main folders any time:
```
python3 ~/.claude/skills/token-budget-runner/scripts/prefs.py where
```

## What the skill does not do

- It does not write your data into the skill folder or into this repo.
- It does not send your data anywhere. The scripts only read your local Claude Code logs and write files on your computer. They use Python's standard library and no network packages.
- Two things do use your Claude account, and only when you ask: `token_counter.py limits --probe` (one small request to read your plan usage) and `evaluate.py run` (it runs your chosen tasks on real models, which spends plan usage).
- One command can send text to Anthropic, and only with `--exact`: `token_counter.py count FILE --exact` asks Anthropic's token counting endpoint how many tokens the file is, through the `anthropic` package or the `ant` command if you have one installed and signed in. Without `--exact` it estimates on your computer and sends nothing.
- Claude itself still sees what you type in a session, as it always does.

## Friends who clone or install the repo

Your friend runs `git clone` and `python3 install.py`. That copies only the skill's scripts into their own `~/.claude`. Their data is created on their own computer, in their own folders from the table above. It never mixes with yours, and nothing they do is pushed back to your repo, because there is nowhere in the repo for it to go and `.tbr/` is gitignored.

Things to keep in mind:

- Running `install.py` again replaces the scripts only. It never touches saved data.
- `handoff/` folders are made in the task folder, not ignored by git. Before you commit a project, check `git status` and leave out any handoff you do not want to share. Handoffs contain your request text.
- Do not put the contents of `~/.claude/token-budget-runner/` into a repo.

## Delete everything

1. Remove the skill:
   - All projects: delete `~/.claude/skills/token-budget-runner/`
   - One project: delete `<project>/.claude/skills/token-budget-runner/`
2. Remove All Time data: delete `~/.claude/token-budget-runner/` (or the folder in `$TBR_HOME` if you set it, or in `$CLAUDE_CONFIG_DIR`).
3. Remove project data: delete `<project>/.tbr/`, `<project>/.claude/tbr-standards.json` and any `handoff/` folders you no longer need.
4. If you used `install.py --statusline`: open `~/.claude/settings.json` and remove the `statusLine` entry that mentions `statusline_logger.py`. If you used `--permissions`: remove the `token-budget-runner` entries from `permissions.allow` there or in the project's `.claude/settings.json`.
5. If you chose a custom folder with `logs.location`, delete that folder too.

Mac and Linux example for everything at once (read it first, then run it):
```
rm -rf ~/.claude/skills/token-budget-runner ~/.claude/token-budget-runner
```
On Windows, delete the same folders in File Explorer under `%USERPROFILE%\.claude\`.
