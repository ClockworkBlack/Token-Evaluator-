# Using it on every Claude surface

Pick the section that matches where you use Claude. Each one has: install, first run, how to confirm it works, and what is different there.

A few words used below:

- **Skill**: a folder of instructions and scripts that Claude can use when you ask.
- **Shell**: a place where Claude can run commands. Some surfaces do not have one.
- **Handoff**: a checked note Claude writes when it stops, so a new session can carry on.
- **Resume prompt**: one sentence you paste into a new session to continue from the handoff.

Where this guide is not sure what a button is called, it says "look for" and gives the likely name. Apps change their menus; the action is what matters.

| Surface | Runs the scripts | Spend is | Plan usage is |
|---|---|---|---|
| [Claude Code in a terminal](#1-claude-code-in-a-terminal-mac-windows-linux) | yes | measured from logs | read by the skill |
| [Claude desktop app, Code tab](#2-claude-desktop-app-code-tab) | yes | measured from logs | read by the skill |
| [Claude on the web (claude.ai/code)](#3-claude-on-the-web-claudeaicode) | yes, in the cloud session | measured for that session | read by the skill, or you read `/usage` |
| [Claude mobile app](#4-claude-mobile-app-ios-and-android) | in cloud sessions only | estimated | you read it and tell Claude |
| [IDE extensions](#5-ide-extensions-vs-code-jetbrains) | yes | measured from logs | read by the skill |
| [Chat apps without code](#6-uploading-the-skill-in-claude-settings) | no shell: estimates only | estimated | you read it and tell Claude |

All commands need Python 3.8 or newer. Check with `python3 --version` (on Windows try `python --version` or `py --version`). Python is free from python.org.

## 1. Claude Code in a terminal (Mac, Windows, Linux)

### Install

1. Install Claude Code if you have not. Follow the current install page for your system (search "install Claude Code"). Then check it with:
   ```
   claude --version
   ```
2. Open a terminal. Mac: open Terminal. Windows: open PowerShell. Linux: open your terminal.
3. Get the repo and install the skill:
   ```
   git clone https://github.com/ClockworkBlack/Token-Evaluator-.git
   cd Token-Evaluator-
   python3 install.py
   ```
   Windows: if `python3` is not found, type `python install.py` or `py install.py`.
4. Optional, recommended. Record plan usage on every screen refresh, and let the skill's own scripts run without prompts:
   ```
   python3 install.py --statusline --permissions
   ```
   If you already use a custom status line, the installer leaves it alone and tells you where to read how to combine them.
5. Only want it in one project? Use `python3 install.py --project /path/to/your/project`.

### First run

1. In the terminal, go to your own project folder and start Claude Code:
   ```
   cd /path/to/your/project
   claude
   ```
2. Type:
   ```
   Use the token-budget-runner skill. Make it go: summarize this project in 5 bullets.
   ```
3. The first time, Claude asks four short questions. Pick the first option on each unless you want something else.

### Confirm it works

Run this in any terminal (Mac and Linux; use `python` or `py` on Windows if needed):
```
python3 ~/.claude/skills/token-budget-runner/scripts/selftest.py
```
You should see a last line like `165 checks, 165 passed, 0 failed`. The count can differ; `0 failed` is what matters. Windows: the skill is in `%USERPROFILE%\.claude\skills\token-budget-runner\scripts\selftest.py`.

To see where your data goes:
```
python3 ~/.claude/skills/token-budget-runner/scripts/prefs.py where
```
You should see two folder lines: All Time and This project.

### What is different here

Nothing. This is the full experience: measured spend, plan readings, scheduled resume, child sessions.

## 2. Claude desktop app (Code tab)

### Install

1. Install the Claude desktop app from the official Claude download page, and sign in.
2. Do the terminal install above once (section 1, steps 2 and 3). The desktop app's Code tab uses the same `~/.claude` folder, so the skill is there as soon as `install.py` finishes. If it does not show up, restart the app.

### First run

1. Open the app and look for the Code tab (it may be called "Code").
2. Choose your project folder when it asks which folder to work in.
3. Start a new session and type:
   ```
   Use the token-budget-runner skill. Make it go: summarize this project in 5 bullets.
   ```

### Confirm it works

Type: `Run the token-budget-runner selftest and tell me the last line.` Claude runs `selftest.py` and should report a line ending in `0 failed`.

### What is different here

- Spend and plan usage are measured the same way as in the terminal.
- Child sessions open as separate sessions in the app. Each is named with its project, step, model and effort so you can tell them apart.
- If a scheduled resume is not available, Claude gives you the resume prompt and the reset time. Paste the prompt into a new session at that time.

## 3. Claude on the web (claude.ai/code)

A web session runs in a cloud container that starts from your GitHub repo. The skill must be inside that repo.

### Install (once per repo)

1. On your computer, in your own project repo, copy the skill folder in:
   - Mac or Linux:
     ```
     mkdir -p .claude/skills
     cp -r /path/to/Token-Evaluator-/skill/token-budget-runner .claude/skills/
     ```
   - Windows PowerShell:
     ```
     mkdir .claude\skills
     Copy-Item -Recurse C:\path\to\Token-Evaluator-\skill\token-budget-runner .claude\skills\
     ```
2. Commit and push it:
   ```
   git add .claude/skills/token-budget-runner
   git commit -m "Add token-budget-runner skill"
   git push
   ```
   (The skill folder is code only. Your usage data is never written into it.)

### First run

1. Go to claude.ai/code and sign in.
2. Pick your repo (connect GitHub if it asks) and start a new session.
3. Type:
   ```
   Use the token-budget-runner skill. Make it go: summarize this repo in 5 bullets.
   ```

### Confirm it works

Type: `Run python3 .claude/skills/token-budget-runner/scripts/selftest.py and show me the last line.` You should see a line ending in `0 failed`.

### What is different here

- The container is temporary. Anything outside your repo, including All Time settings, disappears when the session ends. Keep settings in this project (`--scope project`, saved in `.tbr/`) or write them in your project instructions, for example: `Token budget: Make It Go; show usage %; charts never`.
- Handoff files only last if they are committed to the repo. Ask Claude: "Commit the handoff to a branch." The `.tbr/` folder is never committed on purpose.
- There may be no status line. Claude can still take a plan reading, or you can type `/usage` yourself and tell Claude the percent.
- Charts open as files in the session. If you cannot open them, ask for the plain-text table: Claude can print one.

## 4. Claude mobile app (iOS and Android)

The phone app cannot run commands on the phone. What works depends on whether your session runs in the cloud on a repo.

### What works

| Task | Works? |
|---|---|
| Start a cloud code session on a repo that has the skill and give it a task with a budget | Yes |
| Budget, model and effort recommendations, plan, handoff, resume prompt | Yes |
| Measured spend | In a cloud session, yes. In a plain chat, estimated. |
| Charts | As plain-text tables. |
| Scheduled resume | If the session offers a scheduled or send-later message. Otherwise you paste the resume prompt. |

### Steps

1. Do section 3 once, on a computer, so your repo contains `.claude/skills/token-budget-runner`.
2. On your phone, install the Claude app from the App Store (iOS) or Google Play (Android) and sign in with the same account.
3. In the app, look for the Code option (a "Code" tab or menu entry). If you do not see it, your plan or app version may not have it yet; use claude.ai/code in your phone's browser instead.
4. Tap to start a new session. Choose your repo.
5. Type the same request:
   ```
   Use the token-budget-runner skill. Make it go: <your task>
   ```
6. Plan usage: open the app's usage screen (look for Settings, then Usage), read the percent, and tell Claude: "My 5-hour usage is 42%."

### Confirm it works

Ask: `Run the token-budget-runner selftest.` In a cloud session you should see `0 failed`. Without a shell, Claude says it cannot run it. Then ask: `Which token-budget-runner steps will you do by hand?` and it lists what it will estimate.

### How the handoff carries between phone and laptop

1. When Claude stops at the budget, it writes `handoff/HANDOFF.md` and ends with a **resume prompt**: one sentence that says which folder to resume in and what to do first.
2. Ask Claude: "Commit the handoff and push it to a branch." Now the laptop can see it.
3. On the laptop, in the same repo, run `git pull` and then start Claude Code. Paste the resume prompt. Claude runs `tbr.py status` and continues from where the phone left off.
4. The other way works too: finish on the laptop, push, then on the phone start a new session on that branch and paste the resume prompt.

### What is different here

- No logs, so every spend figure is marked ESTIMATED until you give a usage reading.
- Saved defaults may not last. Put them in your project instructions or the app's memory: `Token budget: Make It Go; show usage %; charts never`. Claude will use that line and not ask again.
- Keep the answers short: say "less verbose" to get 5-line summaries on a small screen.

## 5. IDE extensions (VS Code, JetBrains)

### Install

1. Install the Claude Code extension from your IDE's extension marketplace (search "Claude Code"). Sign in when it asks.
2. Do the terminal install (section 1, steps 2 and 3). The extension uses the same `~/.claude` folder.

### First run

1. Open your project in the IDE.
2. Open the Claude panel (look for a Claude icon in the sidebar or toolbar) and start a session.
3. Type: `Use the token-budget-runner skill. Make it go: <your task>`.

### Confirm it works

Type: `Run the token-budget-runner selftest and show me the last line.` You should see `0 failed`.

### What is different here

Same as the terminal: measured spend and plan readings. The status line is a terminal feature. If your IDE does not show it, plan readings still work through the skill's own probe (one small request).

## 6. Uploading the skill in Claude settings

Use this when you chat in the Claude desktop app, claude.ai or the phone app and want the skill without installing anything on a computer.

1. Get the file `dist/token-budget-runner.skill`. Either download it from the repo page on GitHub (open the file, then look for a download button), or find it after `git clone` in `Token-Evaluator-/dist/`.
2. Open Claude's settings (on the web: click your name or avatar, then Settings).
3. Look for Capabilities (it may be under another name), then Skills.
4. Turn on code execution if there is a switch for it. Without it the skill works by hand with estimates.
5. Look for an Upload skill button (it may say "Add" or "Upload"). Choose `token-budget-runner.skill`.
6. Start a new chat and type: `Use the token-budget-runner skill. Make it go: <your task>`.
7. For files that last (handoff, ledger), use a Project or a connected repo or folder. Without one, Claude keeps the handoff in the chat and you copy it out.

### Confirm it works

Type: `Which skills do you have? Is token-budget-runner one of them?` It should say yes. If code execution is on, also type `Run the token-budget-runner selftest.` and look for `0 failed`.

### What is different here

- No shell means no log reading. Open Settings, look for Usage, read your percent, and tell Claude. Every figure is marked ESTIMATED.
- Saved defaults may not last. Put them in Project instructions or memory, for example: `Token budget: Make It Go; show usage %; charts never`.
- Charts come as plain-text tables with a one-line takeaway.
- No scheduling: Claude gives you the resume prompt and the reset time.

## If something goes wrong

- "Skill not found": the folder must be named `token-budget-runner` and sit in `~/.claude/skills/` (all projects) or `<project>/.claude/skills/` (one project). Run `python3 install.py` again, then restart Claude Code.
- "python3 not found" on Windows: try `python` or `py`. Install Python from python.org if neither works.
- Numbers show as tokens, not percent: no plan reading yet. Tell Claude your `/usage` percent once. It calibrates from that.
- Plan readings missing: run `python3 ~/.claude/skills/token-budget-runner/scripts/token_counter.py limits --probe`, or install the status line (`python3 install.py --statusline`).
