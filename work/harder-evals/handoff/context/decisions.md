
--- 2026-12-07T01:40:51+00:00 ---
User go-ahead: run steps 1 to 4 only (design, build, pilot, tune), then stop and show pilot results before the full run. Do NOT use Max effort on any model right now, and log it for later. Full run: current models only (Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2). Include a small tool-use family.

--- 2026-12-07T03:36:30Z ---
User: save Fable for later. Do NOT run Fable 5.2 in the pilot or tuning; keep it out until the user explicitly asks (the full run still lists it among the four current models). Existing Fable pilot-1 data (high, 2 reps per suite) stays as the only Fable evidence.

--- 2026-12-07T03:37:07Z ---
User: NO Fable at HIGH effort, for sure. Do not run claude-fable-5-2 at effort high in any pilot, tuning or full run unless the user later reverses this. Full-run matrix must be built with Fable efforts named explicitly without high (ask the user which: low, medium, xhigh) before it is authorised. Fable-high pilot-1 results (2 reps per suite, already spent) remain as past data only.

--- 2026-12-07T03:53:58Z ---
User: make the biggest possible difficulty jump, especially for tier3tools (re-pilot showed Haiku low solved all E1-E4 and A1-A3/B/D tasks; only C2/C3/B3 discriminated). Attached skill zip (token-budget-runner_8) is a newer build of the same skill; repo tbr.py NOT overwritten (has alerts work). Fable still excluded (no high; hold until asked). Tuners: T3 tools opus/high, T4 tier3 sonnet/high; verify with Haiku low x4 + Sonnet medium x2 only.
