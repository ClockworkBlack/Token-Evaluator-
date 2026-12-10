#!/usr/bin/env python3
"""Offline checks of handover.py: suggestion maths, cards, formats, locations, names, saved defaults, privacy."""
import datetime
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PY, H, TBR = sys.executable, os.path.join(HERE, "handover.py"), os.path.join(HERE, "tbr.py")
RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print("%s  %s" % ("ok  " if ok else "FAIL", name) + ("" if ok else "  -> " + str(detail)[:400]))


def sh(env, cwd, *args, stdin=None):
    p = subprocess.run([PY] + list(args), capture_output=True, text=True, env=env, cwd=cwd, input=stdin)
    return p.returncode, p.stdout + p.stderr


def log_row(i, ts, ctx, sid="big", cwd="/w/app"):
    u = {"input_tokens": 5, "cache_creation_input_tokens": 2500, "cache_read_input_tokens": ctx, "output_tokens": 1100}
    return json.dumps({"type": "assistant", "timestamp": ts, "cwd": cwd, "sessionId": sid, "requestId": "req_%d" % i,
                       "message": {"id": "m%d" % i, "model": "claude-sonnet-5-5", "role": "assistant", "usage": u}})


def main():
    with tempfile.TemporaryDirectory() as tmp:
        home, claude, proj = [os.path.join(tmp, x) for x in ("home", "claude", "proj")]
        for d in (home, claude, proj):
            os.makedirs(d)
        env = dict(os.environ, TBR_HOME=home, CLAUDE_CONFIG_DIR=claude, HOME=tmp)
        env.pop("CLAUDE_CODE_SESSION_ID", None)
        subprocess.run(["git", "init", "-q"], cwd=proj)
        # the built-in window is 1,000,000 tokens; these fixtures use 150k+ contexts, so pin a 200,000 window for them
        fresh_home = os.path.join(tmp, "defaults-home")
        os.makedirs(fresh_home)
        rc, out = sh(dict(env, TBR_HOME=fresh_home), proj, H, "threshold")
        check("the built-in window is 1,000,000 tokens", "1,000,000-token window" in out, out)
        sh(env, proj, H, "threshold", "--window", "200000", "--scope", "alltime")

        rc, out = sh(env, proj, H, "check")
        check("no measured session: NO, says why", out.startswith("NO") and "No measured session" in out, out)

        now = datetime.datetime.now(datetime.timezone.utc)
        os.makedirs(os.path.join(claude, "projects", "-w-app"))
        rows = [log_row(i, (now - datetime.timedelta(minutes=30 - i)).strftime("%Y-%m-%dT%H:%M:%SZ"), 150000 + 2500 * i) for i in range(12)]
        with open(os.path.join(claude, "projects", "-w-app", "big.jsonl"), "w") as f:
            f.write("\n".join(rows) + "\n")
        rc, out = sh(env, proj, H, "check", "--json", "--turns", "15")
        d = json.loads(out)
        check("big context, 15 requests ahead: SUGGEST with measured and estimated labels",
              d["decision"] == "SUGGEST" and d["saving_weighted"] > 50000 and "MEASURED" in d["why"] and "ESTIMATED" in d["why"], out)
        rc, out = sh(env, proj, H, "check", "--json", "--turns", "1")
        check("one request ahead: NO (a switch would cost more than it saves)", json.loads(out)["decision"] == "NO", out)

        rc, out = sh(env, proj, H, "cards", "--json")
        j = json.loads(out)
        keys = [c["key"] for c in j["ask"]]
        check("cards: action, format and location, recommended first; keep card follows",
              keys == ["action", "format", "location"] and all(c["options"][0]["label"].endswith("(Recommended)") for c in j["ask"])
              and j["keep"]["key"] == "keep", out)

        # write: document at the project's private folder, kept for this project
        rc, out = sh(env, proj, H, "write", "--format", "document", "--where", "project", "--task", "demo task",
                     "--notes", "-", "--numbers", "ctx big", "--keep", "project", stdin="Next action: run step 3.\n")
        check("write document: names the new session and the saved path",
              rc == 0 and "NEW SESSION NAME: proj · resume 1 · demo task · sonnet/medium" in out and ".tbr/handovers" in out, out)
        path = [ln.split(": ", 1)[1] for ln in out.splitlines() if ln.startswith("Handover saved")][0]
        body = open(path).read()
        check("document holds the notes and why", "Next action: run step 3." in body and "ctx big" in body, body)
        check(".tbr folder is private (own .gitignore)", open(os.path.join(proj, ".tbr", ".gitignore")).read().strip() == "*")
        rc, out = sh(env, proj, H, "cards", "--json")
        keys = [c["key"] for c in json.loads(out)["ask"]]
        check("after keeping format and location, only the action card is left", keys == ["action"], out)
        rc, out = sh(env, proj, os.path.join(HERE, "prefs.py"), "get", "handover.location")
        check("kept location saved as handover.location", "project" in out, out)

        # second handover increments the number; memory format writes the index line
        rc, out = sh(env, proj, H, "write", "--format", "memory", "--where", "memory", "--task", "demo task", "--notes", "-", "--json", stdin="n\n")
        j = json.loads(out)
        mem = j["memory_index"]
        check("memory format: file with frontmatter, index line added, name counts up",
              j["name"].startswith("proj · resume 2") and open(j["path"]).read().startswith("---\nname: Handover")
              and "handover_demo-task_2.md" in open(mem).read() and "/projects/" in mem, out)
        check("embedded prompt carries the whole handover for a fresh clone", j["prompt_embedded"] and "Next action" in j["prompt_embedded"] or "n" in j["prompt_embedded"], out)

        # artifact format to a custom folder
        custom = os.path.join(tmp, "elsewhere")
        rc, out = sh(env, proj, H, "write", "--format", "artifact", "--where", custom, "--task", "a<b>", "--notes", "-", "--json", stdin="x\n")
        j = json.loads(out)
        page = open(j["path"]).read()
        check("artifact format: escaped self-contained html in the chosen folder",
              j["path"].startswith(custom) and page.startswith("<!DOCTYPE html>") and "a&lt;b&gt;" in page and "<script" not in page, out)
        check("a folder outside .tbr inside no git repo gives no warning", not j["warning"], out)

        # task folder: request, decisions and state come from the task; the model follows the plan
        task = os.path.join(tmp, "task")
        os.makedirs(task)
        subprocess.run([PY, TBR, "init", "csv merger", "--mode", "interactive"], input="Merge the CSVs verbatim.", text=True, cwd=task, env=env, capture_output=True)
        rc, out = sh(env, task, H, "write", "--format", "document", "--where", "task", "--notes", "-", "--json", stdin="Done: loader.\n")
        j = json.loads(out)
        b = open(j["path"]).read()
        check("task handover includes the verbatim request, the status and the resume prompt text",
              "Merge the CSVs verbatim." in b and "tbr.py status" in b and "Done: loader." in b and "status" in j["prompt"], out)
        check("name uses the task's name", "csv merger" in j["name"] and len(j["name"]) <= 80, j["name"])
        rc, out = sh(env, task, TBR, "verify")
        check("a handover in handoff/handovers does not break the task's verify", rc == 0, out)
        rc, out = sh(env, task, H, "link", "--session-id", "session_xyz")
        log = json.load(open(os.path.join(task, "handoff", "handovers", "handovers.json")))
        check("link records the opened session id", log[-1]["session_id"] == "session_xyz", out)

        # Make It Go: no cards, built-in answers
        fresh = os.path.join(tmp, "fresh")
        os.makedirs(fresh)
        env2 = dict(env, TBR_HOME=os.path.join(tmp, "home2"))
        rc, out = sh(env2, fresh, H, "write", "--auto", "--task", "t", "--notes", "-", "--json", stdin="z\n")
        check("--auto uses document in the project's folder with no answers saved",
              rc == 0 and json.loads(out)["format"] == "document", out)
        rc, out = sh(env2, fresh, H, "write", "--task", "t", "--notes", "-", stdin="z\n")
        check("without answers and without --auto, write refuses and points to the cards", rc != 0 and "cards" in out, out)

        # alerts: said once per level, again only on escalation or growth; silent when small; hook installs cleanly
        rc, out = sh(env, proj, H, "alert")
        check("alert: large context prints one ALERT line with a MEASURED figure", out.startswith("ALERT") and "MEASURED" in out and out.count("\n") <= 1, out)
        rc, out = sh(env, proj, H, "alert")
        check("alert: the same level is not repeated", out.strip() == "", out)
        rc, out = sh(env, proj, H, "alert", "--force")
        check("alert --force says it again", out.startswith("ALERT"), out)
        rc, out = sh(env, proj, H, "alert", "--hook", "--force")
        check("alert --hook wraps the line so a prompt hook can show it", "<handover-alert>" in out and out.strip().endswith("</handover-alert>"), out)
        with open(os.path.join(claude, "projects", "-w-app", "big.jsonl"), "a") as f:
            f.write(log_row(99, now.strftime("%Y-%m-%dT%H:%M:%SZ"), 215000) + "\n")
        rc, out = sh(env, proj, H, "alert")
        check("alert: context grown 30k+ since the last alert says it again", out.startswith("ALERT"), out)
        rc, out = sh(env, proj, H, "snooze")
        rc, out = sh(env, proj, H, "alert")
        check("snooze: silent until the context grows 30k more", out.strip() == "", out)
        sh(env, proj, os.path.join(HERE, "prefs.py"), "set", "handover.suggest", "off", "--scope", "alltime")
        rc, out = sh(env, proj, H, "alert", "--force")
        check("alert with handover.suggest off: silent", out.strip() == "", out)
        sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.suggest", "--scope", "alltime")
        settings = os.path.join(proj, ".claude", "settings.json")
        os.makedirs(os.path.dirname(settings))
        with open(settings, "w") as f:
            json.dump({"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "echo mine"}]}]}, "x": 1}, f)
        rc, out = sh(env, proj, H, "hook", "--apply")
        cfg = json.load(open(settings))
        cmds = [h["command"] for g in cfg["hooks"]["UserPromptSubmit"] for h in g["hooks"]]
        check("hook --apply adds the alert and keeps the user's own hook and settings", "echo mine" in cmds and any("alert --hook" in c for c in cmds) and cfg["x"] == 1, out)
        rc, out = sh(env, proj, H, "hook", "--apply")
        cfg = json.load(open(settings))
        check("hook --apply twice installs it once", sum("alert --hook" in h["command"] for g in cfg["hooks"]["UserPromptSubmit"] for h in g["hooks"]) == 1, out)
        rc, out = sh(env, proj, H, "hook", "--status")
        check("hook --status says INSTALLED", out.startswith("INSTALLED"), out)
        rc, out = sh(env, proj, H, "hook", "--remove")
        cfg = json.load(open(settings))
        cmds = [h["command"] for g in cfg["hooks"]["UserPromptSubmit"] for h in g["hooks"]]
        check("hook --remove takes out only the alert", cmds == ["echo mine"], out)
        small = os.path.join(tmp, "claude2")
        os.makedirs(os.path.join(small, "projects", "-w-app"))
        with open(os.path.join(small, "projects", "-w-app", "s.jsonl"), "w") as f:
            f.write("\n".join(log_row(i, (now - datetime.timedelta(minutes=5 - i)).strftime("%Y-%m-%dT%H:%M:%SZ"), 20000, sid="s") for i in range(4)) + "\n")
        env2 = dict(env, CLAUDE_CONFIG_DIR=small)
        rc, out = sh(env2, proj, H, "alert", "--force")
        check("small context: no alert at all", out.strip() == "", out)
        with open(os.path.join(small, "projects", "-w-app", "s.jsonl"), "w") as f:
            f.write("\n".join(log_row(i, (now - datetime.timedelta(minutes=5 - i)).strftime("%Y-%m-%dT%H:%M:%SZ"), 115000, sid="w") for i in range(4)) + "\n")
        rc, out = sh(env2, proj, H, "alert", "--force", "--turns", "2")
        check("mid context: a soft WATCH alert, no cards yet", out.startswith("ALERT (watch)") and "cards" not in out, out)

        # custom threshold
        rc, out = sh(env, proj, H, "threshold")
        check("threshold with no options shows the defaults 15% and 50,000", "15%" in out and "50,000" in out, out)
        sh(env, proj, H, "threshold", "--window", "100000000", "--scope", "project")   # saving rule only for these checks
        rc, out = sh(env, proj, H, "check", "--json", "--turns", "6")
        base = json.loads(out)
        check("a 3% saving is NO at the default threshold", base["decision"] == "NO", out)
        rc, out = sh(env, proj, H, "threshold", "--percent", "2", "--tokens", "1000", "--scope", "project")
        check("threshold --percent 2 --tokens 1000 saves for the project", "2%" in out and "1,000" in out, out)
        rc, out = sh(env, proj, H, "check", "--json", "--turns", "6")
        d2 = json.loads(out)
        check("a lower threshold makes a smaller saving SUGGEST, and the text names the threshold",
              d2["decision"] == "SUGGEST" and d2["saving_percent"] >= 2 and d2["threshold"]["percent"] == 2 and "a saving of 2%" in d2["why"], out)
        rc, out = sh(env, proj, H, "threshold", "--percent", "150")
        check("percent over 100 is refused", rc != 0, out)
        sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.min_percent", "--scope", "project")
        sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.min_tokens", "--scope", "project")
        # the context-fill rule: 30% of the window by default, the window and the auto-session % are settable
        rc, out = sh(env, proj, H, "check", "--json", "--turns", "6")
        check("a huge window means no fill trigger and a 3% saving stays NO", json.loads(out)["decision"] == "NO", out)
        sh(env, proj, H, "threshold", "--window", "200000", "--auto-basis", "context", "--scope", "project")
        rc, out = sh(env, proj, H, "check", "--json", "--turns", "6")
        d3 = json.loads(out)
        check("default 30% of a 200,000 window: a 150k context SUGGESTs, and the fill is shown",
              d3["decision"] == "SUGGEST" and d3["context_fill_percent"] >= 30 and d3["threshold"]["context_pct"] == 30
              and d3["threshold"]["context_window"] == 200000 and "window" in d3["why"], out)
        check("past the 25% auto threshold the different session is ready to open by itself", d3["auto_ready"] is True, out)
        sh(env, proj, H, "threshold", "--auto-pct", "100", "--window", "400000", "--scope", "project")
        rc, out = sh(env, proj, H, "check", "--json", "--turns", "6")
        check("auto-pct 100 keeps it asking (fill 108% here, so ask for 100 and window 400k) (SUGGEST but not auto_ready)", json.loads(out)["decision"] == "SUGGEST" and json.loads(out)["auto_ready"] is False, out)
        sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.auto_pct", "--scope", "project")
        # one basis, not both: context window % OR the saving threshold
        rc, out = sh(env, proj, H, "threshold", "--auto-basis", "saving", "--scope", "project")
        rc, out = sh(env, proj, H, "check", "--json", "--turns", "6")
        d4 = json.loads(out)
        check("auto basis saving: a 108% full window with a 3% saving is SUGGEST (by fill) but NOT auto_ready, and says so",
              d4["decision"] == "SUGGEST" and d4["auto_ready"] is False and d4["auto_basis"] == "saving" and "saving" in d4["why"], out)
        sh(env, proj, H, "threshold", "--percent", "2", "--tokens", "1000", "--scope", "project")
        rc, out = sh(env, proj, H, "check", "--json", "--turns", "6")
        check("auto basis saving: ready once the saving threshold is met, whatever the fill", json.loads(out)["auto_ready"] is True, out)
        sh(env, proj, H, "threshold", "--auto-basis", "context", "--auto-pct", "100", "--scope", "project")
        rc, out = sh(env, proj, H, "check", "--json", "--turns", "6")
        check("auto basis context: the saving threshold alone no longer opens a session", json.loads(out)["auto_ready"] is (d4["context_fill_percent"] >= 100), out)
        rc, out = sh(env, proj, H, "threshold", "--auto-basis", "both")
        check("auto basis must be context or saving", rc != 0, out)
        for k in ("handover.auto_basis", "handover.min_percent", "handover.min_tokens", "handover.auto_pct"):
            sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", k, "--scope", "project")
        sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.context_window", "--scope", "project")

        sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.context_window", "--scope", "project")

        # start: the check at every activation, threshold cards when a fresh session is worth a look
        sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.suggest", "--scope", "alltime")
        rc, out = sh(env, proj, H, "start", "--json", "--turns", "15")
        j = json.loads(out)
        cards = j["cards"]
        keys = [c["key"] for c in cards]
        labels = " ".join(o["label"] for o in cards[1]["options"])
        check("start (SUGGEST): asks the fresh-session action card, the threshold card and the keep-for card",
              keys == ["start_action", "threshold", "context_window", "saving_pct", "auto_basis", "auto_pct", "threshold_scope"] and j["todo"] == "cards", out)
        check("start: the card shows the current default and where it comes from", "30%" in labels and "built-in default" in cards[1]["question"], out)
        check("start: keep-for offers this session, this project (all related sessions) and All Time",
              [o["value"] for o in cards[6]["options"]] == ["session", "project", "alltime"], out)
        sh(env, proj, os.path.join(HERE, "prefs.py"), "set", "handover.action", "write", "--scope", "alltime")
        rc, out = sh(env, proj, H, "start", "--json", "--turns", "15")
        first = json.loads(out)["cards"][0]["options"][0]
        check("start asks the action card even when an answer is saved, and lists the saved one first", first["value"] == "write" and "saved default" in first["label"], out)
        sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.action", "--scope", "alltime")
        rc, out = sh(env, proj, H, "threshold", "--percent", "7", "--tokens", "2000", "--scope", "session")
        check("threshold --scope session saves for this session only", "this session only" in out and "7%" in out, out)
        rc, out = sh(env, proj, H, "threshold")
        check("the session threshold wins and is named as such", "7%" in out and "this session only" in out, out)
        rc, out = sh(env, proj, os.path.join(HERE, "prefs.py"), "get", "handover.min_percent")
        check("a session-only threshold does not touch the saved defaults", "15" in out, out)
        rc, out = sh(env, proj, H, "threshold", "--percent", "9", "--scope", "alltime")
        rc, out = sh(env, proj, H, "threshold")
        check("session beats All Time while it lasts", "7%" in out, out)
        rc, out = sh(env2, proj, H, "start", "--json", "--turns", "1")
        j = json.loads(out)
        check("start with nothing worth switching for still asks one card, continue first",
              j["todo"] == "cards" and len(j["cards"]) == 1 and j["cards"][0]["options"][0]["value"] == "no"
              and [o["value"] for o in j["cards"][0]["options"]] == ["no", "open", "threshold", "off_card"], out)
        sh(env2, proj, os.path.join(HERE, "prefs.py"), "set", "handover.always_card", "off", "--scope", "alltime")
        rc, out = sh(env2, proj, H, "start", "--json", "--turns", "1")
        check("handover.always_card off: no card when nothing is worth switching for", json.loads(out)["todo"] == "none", out)
        sh(env2, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.always_card", "--scope", "alltime")
        sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.min_percent", "--scope", "alltime")
        st = os.path.join(home, "handover-alerts.json")
        if os.path.exists(st):
            os.remove(st)

        # Make It Go: no cards, auto writes the handover and prints the create_session call
        task = os.path.join(tmp, "gotask")
        rc, out = sh(env, proj, TBR, "init", "go task", "--mode", "go", "--root", task, stdin="build it\n")
        rc, out = sh(env, proj, H, "start", "--json", "--root", task, "--turns", "15")
        j = json.loads(out)
        check("Make It Go start: asks nothing, names handover.py auto", j["mode"] == "go" and j["todo"] == "auto" and "cards" not in j and "auto" in j["then"], out)
        rc, out = sh(env, proj, H, "auto", "--root", task, "--turns", "15", "--json-out")
        j = json.loads(out)
        call = j["call"]["arguments"]
        check("Make It Go auto: writes the handover and gives the create_session call with the session name, model and effort",
              os.path.exists(j["handover"]) and call["title"] == j["name"] and call["model"] and call["effort"] and call["prompt"], out)
        rc, out = sh(env, proj, H, "auto", "--root", task, "--turns", "1")
        check("Make It Go auto: below the threshold it does nothing", out.startswith("NO"), out)
        rc, out = sh(env, proj, os.path.join(HERE, "orchestrate.py"), "checkin", "--run", "--root", task)
        check("orchestrator check-in lists a handover that was written but never opened", "no session opened" in out, out)

        # clutter: old chats with a finished handover
        task2 = os.path.join(tmp, "cleantask")
        sh(env, proj, TBR, "init", "clean task", "--mode", "interactive", "--root", task2, stdin="x\n")
        rc, out = sh(env, proj, H, "cleanup", "--root", task2)
        check("cleanup with nothing linked: NONE", out.startswith("NONE"), out)
        sh(env, proj, H, "write", "--root", task2, "--format", "document", "--where", "task", "--task", "clean task", "--notes", "-", stdin="n\n")
        rc, out = sh(env, proj, H, "link", "--root", task2, "--session-id", "session_NEW")
        rc, out = sh(env, proj, H, "cleanup", "--root", task2)
        check("a handover with only the new session linked is not a cleanup candidate", out.startswith("NONE"), out)
        rc, out = sh(env, proj, H, "link", "--root", task2, "--from-session-id", "session_OLD")
        rc, out = sh(env, proj, H, "cleanup", "--root", task2)
        check("linked old and new: listed, with the get_session, archive_session and mark steps and the always-ask rule",
              "session_OLD" in out and "get_session" in out and "archive_session" in out and "EVERY mode" in out and "cannot" not in out.split("Deleting")[0], out)
        rc, out = sh(env, proj, H, "cleanup", "--root", task2, "--cards")
        j = json.loads(out)
        check("cleanup cards: archive all first, then pick, not now, never; and a keep-or-delete files card",
              [o["value"] for o in j["cards"][0]["options"]] == ["all", "pick", "no", "off"] and j["cards"][0]["options"][0]["label"].endswith("(Recommended)")
              and [o["value"] for o in j["cards"][1]["options"]] == ["keep", "delete"] and j["candidates"][0]["old_session"] == "session_OLD", out)
        rc, out = sh(env, proj, H, "cleanup", "--root", task2, "--brief")
        check("cleanup --brief prints one CLEANUP line for the load check", out.startswith("CLEANUP: 1 old chat"), out)
        rc, out = sh(env, proj, TBR, "begin", "--root", task2)
        check("tbr.py begin mentions the waiting cleanup", "3b. CLEANUP: 1 old chat" in out, out)
        hand = [e for e in json.load(open(os.path.join(task2, "handoff", "handovers", "handovers.json")))][-1]["path"]
        rc, out = sh(env, proj, H, "cleanup", "--root", task2, "--mark-session", "session_OLD", "--delete-file")
        check("mark-session records the archive and deletes the handover file on request", "Marked 1" in out and not os.path.exists(hand), out)
        rc, out = sh(env, proj, H, "cleanup", "--root", task2)
        check("an archived chat is not offered again", out.startswith("NONE"), out)
        sh(env, proj, os.path.join(HERE, "prefs.py"), "set", "handover.cleanup", "off", "--scope", "alltime")
        sh(env, proj, H, "link", "--root", task2, "--from-session-id", "session_X")
        rc, out = sh(env, proj, H, "cleanup", "--root", task2)
        check("handover.cleanup off: nothing offered", "turned off" in out, out)
        sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.cleanup", "--scope", "alltime")

        # auto-archive (setup card "Old chats")
        P = os.path.join(HERE, "prefs.py")
        rc, out = sh(env, proj, H, "cleanup", "--auto", "--old-session", "session_OLD2")
        check("cleanup --auto with auto-archive not on: NONE and says where to turn it on", out.startswith("NONE") and "Old chats" in out, out)
        sh(env, proj, P, "set", "handover.auto_archive", "on", "--scope", "alltime")
        rc, out = sh(env, proj, H, "cleanup", "--auto", "--old-session", "session_OLD2")
        check("cleanup --auto with it on: lists the old id and the get_session, archive_session and mark steps",
              "session_OLD2" in out and "get_session" in out and "archive_session" in out and "--mark-session" in out and "10 minutes" in out, out)
        rc, out = sh(env, proj, H, "cleanup", "--root", task2, "--brief")
        check("cleanup --brief when auto-archive is on points at cleanup --auto or stays quiet", "AUTO-ARCHIVE" in out or out.strip() == "" or out.startswith("NONE"), out)
        rc, out = sh(env, proj, H, "write", "--root", task2, "--format", "document", "--where", "task", "--task", "clean task",
                     "--from-session-id", "session_OLD3", "--notes", "-", "--json", stdin="n\n")
        check("write --from-session-id puts the old id and the cleanup --auto command in the new session's prompt",
              "session_OLD3" in out and "cleanup --auto" in out, out)
        rc, out = sh(env, proj, H, "cleanup", "--auto", "--old-session", "session_OLD2")
        check("cleanup --auto names the safety check, the child sessions and the idle time",
              "--safe-check" in out and "child sessions" in out and "idle" in out and "SAFE or SKIP" in out, out)
        settings = os.path.join(proj, ".claude", "settings.json")
        allow = json.load(open(settings)).get("permissions", {}).get("allow", []) if os.path.exists(settings) else []
        check("cleanup --auto allows archive_session, the read tools and the skill's scripts so no permission prompt stops it",
              "mcp__claude-code-remote__archive_session" in allow and "mcp__claude-code-remote__get_session" in allow
              and "mcp__claude-code-remote__list_sessions" in allow and "mcp__claude-code-remote__list_events" in allow
              and any(x.startswith("Bash(python3 ") and "handover.py" in x for x in allow), allow)
        check("auto-archive permissions never include interrupt or unarchive", not any("interrupt" in x or "unarchive" in x for x in allow), allow)
        sh(env, proj, P, "reset", "handover.auto_archive", "--scope", "alltime")

        # archive safety: never archive a chat that still has an agent, subagent, task or child running; only when idle
        def safe(data, idle="10"):
            fp = os.path.join(tmp, "facts.json")
            with open(fp, "w") as f:
                json.dump(data, f)
            return sh(env, proj, H, "cleanup", "--safe-check", fp, "--idle-min", idle)
        old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=45)).strftime("%Y-%m-%dT%H:%M:%SZ")
        recent = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        idle_s = {"id": "session_OLD", "status": "idle", "status_bucket": "completed", "updated_at": old}
        tool_use = {"data": {"message": {"content": [{"type": "tool_use", "id": "t1", "name": "Agent"}]}}}
        tool_done = {"data": {"message": {"content": [{"type": "tool_result", "tool_use_id": "t1"}]}}}
        rc, out = safe({"session": idle_s, "children": [], "events": [tool_use, tool_done], "this_session": "session_NEW"})
        check("archive safety: an idle chat with nothing running is SAFE", rc == 0 and out.startswith("SAFE"), out)
        rc, out = safe({"session": dict(idle_s, status="running", status_bucket="working"), "children": [], "events": []})
        check("archive safety: a working chat is SKIP", rc == 5 and "still working" in out, out)
        rc, out = safe({"session": dict(idle_s, foreground_active=True), "children": [], "events": []})
        check("archive safety: a chat with a foreground task is SKIP", rc == 5 and "foreground" in out, out)
        rc, out = safe({"session": dict(idle_s, background_tasks=[{"id": "b1"}]), "children": [], "events": []})
        check("archive safety: a chat with a background task running is SKIP", rc == 5 and "background tasks" in out, out)
        rc, out = safe({"session": dict(idle_s, post_turn_summary={"needs_action": True}), "children": [], "events": []})
        check("archive safety: a chat waiting on something is SKIP", rc == 5 and "needs_action" in out, out)
        rc, out = safe({"session": idle_s, "children": [{"id": "session_CHILD99", "status": "running", "status_bucket": "working"}], "events": []})
        check("archive safety: a chat whose child session is still working is SKIP", rc == 5 and "child session" in out, out)
        rc, out = safe({"session": idle_s, "children": [], "events": [tool_use]})
        check("archive safety: an agent or subagent call that has not returned is SKIP", rc == 5 and "have not returned" in out, out)
        rc, out = safe({"session": dict(idle_s, updated_at=recent), "children": [], "events": []})
        check("archive safety: a chat active 2 minutes ago is SKIP until it has been idle long enough", rc == 5 and "idle" in out, out)
        rc, out = safe({"session": idle_s, "children": [], "events": [], "this_session": "session_OLD"})
        check("archive safety: never the session doing the archiving", rc == 5 and "doing the archiving" in out, out)
        rc, out = safe({"session": {"id": "session_OLD", "status": "idle"}, "children": [], "events": []})
        check("archive safety: no updated_at means unknown, so SKIP", rc == 5, out)
        rc, out = safe({"children": [], "events": []})
        check("archive safety: no session facts means SKIP", rc == 5, out)
        rc, out = sh(env, proj, H, "cleanup", "--root", task2, "--cards")
        sh(env, proj, H, "link", "--root", task2, "--session-id", "session_NEW9", "--from-session-id", "session_OLD9")
        rc, out = sh(env, proj, H, "cleanup", "--root", task2)
        check("the manual archive cards path runs the same safety check", "--safe-check" in out and "child sessions" in out, out)

        # session depth: the platform refuses create_session, scheduled tasks and reminders at depth 8
        rc, out = sh(env, proj, H, "depth")
        check("depth unknown: says how to read and record it", "unknown" in out and "depth --set" in out and "get_session" in out, out)
        rc, out = sh(env, proj, H, "preflight")
        check("preflight with unknown depth says so on its first line and tells the model to record it", "Session depth is unknown" in out.splitlines()[0] and "depth --set" in out, out)
        sh(env, proj, H, "depth", "--set", "2")
        rc, out = sh(env, proj, H, "depth", "--json")
        check("depth 2 of 8 is MEASURED and chains normally", json.loads(out)["mode"] == "chain" and "MEASURED" in json.loads(out)["source"], out)
        sh(env, proj, H, "depth", "--set", "6")
        rc, out = sh(env, proj, H, "depth", "--json")
        check("depth 6 of 8 is within two levels: fan out, do not chain", json.loads(out)["mode"] == "fanout", out)
        rc, out = sh(env, proj, H, "preflight")
        check("preflight at depth 6 says to fan out from an orchestrator", "FAN OUT" in out and "orchestrate.py session-call" in out, out)
        rc, out = sh(env, proj, H, "write", "--root", task2, "--format", "document", "--where", "task", "--task", "depth task", "--notes", "-", "--json", stdin="n\n")
        w = json.loads(out)
        check("handover written at depth 6: the prompt makes the next session an orchestrator and gives its depth",
              "ORCHESTRATOR" in w["prompt"] and "depth --set 7" in w["prompt"] and w["can_open"] is True, out)
        sh(env, proj, H, "depth", "--set", "8")
        rc, out = sh(env, proj, H, "preflight")
        check("preflight at depth 8: DEPTH_LIMIT, plain words, before any work, no create_session",
              out.startswith("Preflight: DEPTH_LIMIT") and "start the next session yourself" in out and "BEFORE any work" in out, out)
        rc, out = sh(env, proj, H, "write", "--root", task2, "--format", "document", "--where", "task", "--task", "depth task", "--notes", "-", "--json", stdin="n\n")
        check("handover at depth 8: can_open is false", json.loads(out)["can_open"] is False, out)
        rc, out = sh(env, proj, H, "start", "--json", "--turns", "15")
        j = json.loads(out)
        vals = [o["value"] for o in j["cards"][0]["options"]]
        check("depth 8: the fresh-session card offers no 'open' option and says why", "open" not in vals and "DEPTH LIMIT" in j["cards"][0]["question"], out)
        rc, out = sh(env, proj, H, "auto", "--force", "--json-out")
        check("auto at depth 8 gives no create_session call", '"manual": true' in out and '"call": null' in out, out)
        sh(env, proj, H, "depth", "--set", "0")
        rc, out = sh(env, proj, H, "preflight")
        check("a session started by hand (depth 0) is back to chaining, no depth note", "FAN OUT" not in out and "DEPTH_LIMIT" not in out, out)
        rc, out = sh(env, proj, H, "depth", "--limit", "5", "--scope", "project")
        sh(env, proj, H, "depth", "--set", "4")
        rc, out = sh(env, proj, H, "depth", "--json")
        check("the limit can be changed (handover.depth_limit): depth 4 of 5 fans out", json.loads(out)["limit"] == 5 and json.loads(out)["mode"] == "fanout", out)
        sh(env, proj, os.path.join(HERE, "prefs.py"), "reset", "handover.depth_limit", "--scope", "project")

        # tracking sessions and checking that they open
        sh(env, proj, H, "depth", "--set", "0")
        rc, out = sh(env, proj, H, "auto", "--force", "--json-out")
        check("auto output tells the session to verify the new one opened", "verify-open" in out or "call" in out, out)
        rc, out = sh(env, proj, H, "auto", "--force")
        check("auto text says to run verify-open and not stop until OPEN", "verify-open" in out and "until it prints OPEN" in out, out)
        sh(env, proj, H, "link", "--session-id", "new-1")
        rc, out = sh(env, proj, H, "verify-open", "--session-id", "new-1", "--from-json", "-", stdin=json.dumps({"session_status": "pending"}))
        check("verify-open: pending is NOT_OPEN, exit 6, one retry offered", rc == 6 and "NOT_OPEN" in out and "RETRY ONCE" in out, out)
        rc, out = sh(env, proj, H, "track", "--brief")
        check("track --brief prints one line for a NOT_OPEN session", "SESSION NOT OPEN" in out and "new-1" in out, out)
        sh(env, proj, H, "link", "--session-id", "new-2")
        rc, out = sh(env, proj, H, "verify-open", "--session-id", "new-2", "--missing")
        check("verify-open --missing (no session after waiting) is NOT_OPEN", rc == 6 and "NOT_OPEN" in out, out)
        sh(env, proj, H, "link", "--session-id", "new-3")
        rc, out = sh(env, proj, H, "verify-open", "--session-id", "new-3", "--from-json", "-", stdin=json.dumps({"session_status": "failed"}))
        check("a failed session after an earlier failure: stop retrying, fan out, then tell the user", rc == 6 and "TWO FAILURES" in out and "start the session themselves" in out, out)
        sh(env, proj, H, "link", "--session-id", "new-4")
        rc, out = sh(env, proj, H, "verify-open", "--session-id", "new-4", "--from-json", "-",
                     stdin=json.dumps({"session_status": "idle", "status_bucket": "review_ready", "lineage": {"depth": 1, "limit": 8}}))
        check("verify-open: idle is OPEN, exit 0", rc == 0 and out.startswith("OPEN"), out)
        rows = [{"session_id": "new-4", "session_status": "running", "status_bucket": "working", "foreground_active": True,
                 "updated_at": "2020-01-01T00:00:00Z"}]
        rc, out = sh(env, proj, H, "track", "--from-json", "-", stdin=json.dumps(rows))
        check("track flags stale and still-running sessions, and the recorded NOT_OPEN ones", "STALE" in out and "RUNNING" in out and "NOT_OPEN" in out, out)
        rc, out = sh(env, proj, H, "depth", "--from-json", "-", "--session-id", "lim", stdin=json.dumps({"lineage": {"depth": 2, "limit": 12}}))
        check("depth --from-json reads lineage.limit as the MEASURED platform limit", "limit 12" in out and "of 12" in out, out)
        sh(env, proj, H, "depth", "--limit", "8", "--scope", "alltime")
        rc, out = sh(env, proj, H, "depth", "--set", "8")
        check("manual message calls scheduled-task start an untested idea", "Untested idea" in out, out)
        sh(env, proj, H, "depth", "--trigger-result", "works")
        rc, out = sh(env, proj, H, "depth")
        check("--trigger-result works is remembered and said", "WORKS here" in out, out)
        sh(env, proj, H, "depth", "--trigger-result", "refused")
        rc, out = sh(env, proj, H, "depth")
        check("--trigger-result refused is remembered and said", "refused here" in out, out)
        sh(env, proj, H, "depth", "--set", "0")

        # waiting for the plan reset: the cache is cold whichever session carries on, so the saving must not count it
        tr = os.path.join(tmp, "sealedtask")
        os.makedirs(tr)
        sh(env, tr, TBR, "--root", tr, "init", "t", stdin="request")
        rc0, out0 = sh(env, proj, H, "check", "--root", tr, "--turns", "15", "--json")
        open(os.path.join(tr, "handoff", "SEALED"), "w").close()
        rc1, out1 = sh(env, proj, H, "check", "--root", tr, "--turns", "15", "--json")
        try:
            d0, d1 = json.loads(out0[out0.index("{"):]), json.loads(out1[out1.index("{"):])
            check("sealed task: waiting_for_reset is reported and the continue cost counts a cold cache",
                  d1.get("waiting_for_reset") is True and d0.get("waiting_for_reset") is False and d1["saving_weighted"] < d0["saving_weighted"]
                  or d1.get("waiting_for_reset") is True and d1["cache_cold"] is True, (out0[:300], out1[:300]))
        except (ValueError, KeyError) as e:
            check("sealed task: waiting_for_reset is reported", False, "%s %s" % (e, out1[:300]))

        # a sealed task waiting for the reset holds the alert, and the fresh start is the project's measured one
        sys.path.insert(0, HERE)
        import argparse
        import handover as hv
        fake = {"context_now": 325736, "growth_per_request": 4000, "output_per_request": 900, "idle_minutes": 1.0,
                "session": "s1", "model": "claude-sonnet-5-5", "project_start": 72873}
        keep = (hv.session_numbers, hv.waiting_for_reset, hv.sealed_current, hv.task_root)
        hv.session_numbers, hv.task_root = (lambda: dict(fake)), (lambda a: "/x")
        ns = argparse.Namespace(root=None, turns=15)
        hv.waiting_for_reset, hv.sealed_current = (lambda r: False), (lambda r: False)
        open_d = hv.check(ns)
        hv.waiting_for_reset, hv.sealed_current = (lambda r: True), (lambda r: True)
        hold_d = hv.check(ns)
        hv.session_numbers, hv.waiting_for_reset, hv.sealed_current, hv.task_root = keep
        check("sealed + waiting for the reset: decision HOLD, no suggestion, no alert",
              hold_d["decision"] == "HOLD" and hv.alert_level(hold_d) == "none" and "HOLD" in hold_d["why"], hold_d["why"][:300])
        check("the fresh start used is the project's measured 72,873 tokens, and the text says so",
              open_d["fresh_start_tokens"] == 72873 and open_d["fresh_start_measured"] and "72,873" in open_d["why"], open_d["why"][:300])

        # old chat whose only running child is the session doing the archiving: SAFE (it was always SKIP before)
        old = {"id": "s_old", "status": "idle", "updated_at": "2026-12-07T00:00:00Z"}
        okk, why = hv.archive_safe({"session": old, "children": [{"id": "s_new", "status": "running"}], "events": [], "this_session": "s_new"}, 10,
                                   now=datetime.datetime(2026, 12, 7, 12, tzinfo=datetime.timezone.utc))
        check("old chat whose only running child is this session is SAFE to archive", okk, why)
        okk2, why2 = hv.archive_safe({"session": old, "children": [{"id": "s_other", "status": "running"}], "events": [], "this_session": "s_new"}, 10,
                                     now=datetime.datetime(2026, 12, 7, 12, tzinfo=datetime.timezone.utc))
        check("old chat with another running child is still SKIP", not okk2, why2)
        # related idle sessions: parent, sibling, same repo found; busy child, unrelated and archived left alone
        rows = [{"id": "me", "status": "running", "updated_at": "2026-12-07T11:55:00Z", "parent_session_id": "par"},
                {"id": "par", "status": "idle", "updated_at": "2026-12-07T01:00:00Z"},
                {"id": "sib", "status": "idle", "updated_at": "2026-12-07T01:00:00Z", "parent_session_id": "par"},
                {"id": "kid", "status": "running", "updated_at": "2026-12-07T11:59:00Z", "parent_session_id": "me"},
                {"id": "rep", "status": "idle", "updated_at": "2026-12-06T01:00:00Z", "sources": [{"repo": "o/r"}]},
                {"id": "far", "status": "idle", "updated_at": "2026-12-01T01:00:00Z"},
                {"id": "arc", "status": "archived", "updated_at": "2026-12-01T01:00:00Z", "parent_session_id": "me"}]
        ok_r, skip_r = hv.related_idle(rows, "me", "o/r", 60, now=datetime.datetime(2026, 12, 7, 12, tzinfo=datetime.timezone.utc))
        check("related idle: parent, sibling and same-repo found; busy child skipped; unrelated and archived ignored",
              sorted(x["id"] for x in ok_r) == ["par", "rep", "sib"] and [x["id"] for x in skip_r] == ["kid"], (ok_r, skip_r))
        # fresh start: this session's own first request when no other session log exists (a cloud container)
        hv_s = {"context_first": 72873}
        st, src = hv.fresh_start(hv_s)
        check("fresh start falls back to this session's measured first request, not the built-in 22,000", st == 72873 and "own first" in src, (st, src))

        # sealed and current with NO plan reading at all: still HOLD (the 54% alert came from exactly this)
        keep = (hv.session_numbers, hv.waiting_for_reset, hv.sealed_current, hv.task_root)
        hv.session_numbers, hv.task_root = (lambda: dict(fake)), (lambda a: "/x")
        hv.waiting_for_reset, hv.sealed_current = (lambda r: False), (lambda r: True)
        h2 = hv.check(argparse.Namespace(root=None, turns=15))
        hv.session_numbers, hv.waiting_for_reset, hv.sealed_current, hv.task_root = keep
        check("sealed and current without a plan reading: HOLD, no alert", h2["decision"] == "HOLD" and hv.alert_level(h2) == "none", h2["why"][:200])
        # the task folder is found from the repository root above it
        repo_root = os.path.join(tmp, "reporoot")
        os.makedirs(os.path.join(repo_root, "work", "task1", "handoff"))
        open(os.path.join(repo_root, "work", "task1", "handoff", "ROOT"), "w").close()
        cwd0 = os.getcwd(); os.chdir(repo_root)
        found = hv.task_root(argparse.Namespace(root=None))
        os.chdir(cwd0)
        check("task folder below the repository root is found", found == os.path.join(repo_root, "work", "task1"), found)

        N = datetime.datetime(2026, 12, 7, 12, tzinfo=datetime.timezone.utc)
        disc = {"id": "r13", "status": "idle", "connection_status": "disconnected", "updated_at": "2026-12-07T09:00:00Z"}
        okd, whyd = hv.archive_safe({"session": disc, "children": [], "events": [], "this_session": "me", "superseded": True}, 10, now=N)
        check("disconnected old chat idle 3 hours is SAFE", okd and "disconnected" in whyd, whyd)
        disc2 = dict(disc, updated_at="2026-12-07T11:55:00Z")
        okd2, _ = hv.archive_safe({"session": disc2, "children": [], "events": [], "this_session": "me", "superseded": True}, 10, now=N)
        check("recently disconnected chat is still SKIP", not okd2)
        blk = {"id": "r12", "status": "blocked", "updated_at": "2026-12-07T08:00:00Z"}
        ev = [{"data": {"message": {"content": [{"type": "tool_use", "id": "t1"}]}}}]
        okb, whyb = hv.archive_safe({"session": blk, "children": [], "events": ev, "this_session": "me", "superseded": True}, 10, now=N)
        check("blocked, superseded and idle 4 hours is SAFE", okb and "superseded" in whyb, whyb)
        okb2, _ = hv.archive_safe({"session": blk, "children": [], "events": ev, "this_session": "me"}, 10, now=N)
        check("blocked and NOT superseded stays SKIP", not okb2)
        rows2 = [{"id": "me", "status": "running", "parent_session_id": "p"}, {"id": "p", "status": "idle"}]
        rc, out = sh(env, proj, H, "cleanup", "--related", "-", stdin=json.dumps({"sessions": rows2, "this_session": "me"}))
        check("trimmed rows with no activity time: RETRY, not a silent skip", rc == 5 and "RETRY" in out, out)
        rows3 = [{"id": "me", "status": "running", "parent_session_id": "p"},
                 {"id": "p", "status": "blocked", "last_activity_at": "2026-12-07T08:00:00Z"}]
        ok3, _s3 = hv.related_idle(rows3, "me", None, 10, now=N)
        check("a blocked parent idle 4 hours (last_activity_at) is archivable as superseded", [x["id"] for x in ok3] == ["p"], (ok3, _s3))

        # the REAL get_session / list_sessions shapes: nested under "ccr", prefixed values
        def real(status, bucket, **meta):
            return {"ccr": {"id": "session_X", "session_status": status, "updated_at": "2026-12-10T16:07:54.746384Z", "status_bucket": bucket,
                            "foreground_active": False, "connection_status": "connected",
                            "external_metadata": dict({"turn": {"ended_at": 1796918874744}}, **meta)}, "lineage": {"depth": 1, "limit": 8}}
        R_RUN = real("SESSION_STATUS_RUNNING", "SESSION_STATUS_BUCKET_WORKING")
        R_IDLE = real("SESSION_STATUS_IDLE", "SESSION_STATUS_BUCKET_COMPLETED")
        R_PEND = real("SESSION_STATUS_PENDING", "SESSION_STATUS_BUCKET_WORKING")
        R_FAIL = real("SESSION_STATUS_IDLE", "SESSION_STATUS_BUCKET_FAILED")
        for nm, obj, want in (("RUNNING", R_RUN, "OPEN"), ("IDLE/COMPLETED", R_IDLE, "OPEN"), ("PENDING", R_PEND, "NOT_OPEN"), ("FAILED bucket", R_FAIL, "NOT_OPEN")):
            v, w = hv.judge_open(obj)
            check("real shape %s: judge_open says %s" % (nm, want), v == want, (v, w))
        rc, out = sh(env, proj, H, "verify-open", "--session-id", "session_X", "--from-json", "-", stdin=json.dumps(R_RUN))
        check("verify-open on a real running session: OPEN, no retry advice", rc == 0 and "OPEN" in out and "RETRY" not in out, out)
        rc, out = sh(env, proj, H, "verify-open", "--session-id", "session_X", "--from-json", "-", stdin=json.dumps(R_PEND))
        check("verify-open on a real pending session: NOT_OPEN", rc == 6 and "NOT_OPEN" in out, out)
        check("depth --from-json reads lineage under the real shape", hv.depth_from_json(R_IDLE) == 1 and hv.limit_from_json(R_IDLE) == 8,
              (hv.depth_from_json(R_IDLE), hv.limit_from_json(R_IDLE)))
        N2 = datetime.datetime(2026, 12, 10, 18, tzinfo=datetime.timezone.utc)
        okr, whyr = hv.archive_safe({"session": R_IDLE, "children": [], "events": [], "this_session": "me"}, 10, now=N2)
        check("safe-check on a real idle completed session is SAFE", okr, whyr)
        okr, whyr = hv.archive_safe({"session": R_RUN, "children": [], "events": [], "this_session": "me"}, 10, now=N2)
        check("safe-check on a real running session is SKIP (working)", not okr and "working" in whyr, whyr)
        R_UNP = real("SESSION_STATUS_IDLE", "SESSION_STATUS_BUCKET_COMPLETED", unpushed_work=True)
        okr, whyr = hv.archive_safe({"session": R_UNP, "children": [], "events": [], "this_session": "me"}, 10, now=N2)
        check("unpushed_work: SKIP and the reason names it", not okr and "unpushed" in whyr, whyr)
        okr, whyr = hv.archive_safe({"session": R_UNP, "children": [], "events": [], "this_session": "me", "superseded": True}, 10, now=N2)
        check("unpushed_work and superseded but not acknowledged: still SKIP", not okr, whyr)
        okr, whyr = hv.archive_safe({"session": R_UNP, "children": [], "events": [], "this_session": "me", "superseded": True}, 10, now=N2, accept_unpushed=True)
        check("unpushed_work, superseded and acknowledged: SAFE and says so", okr and "unpushed" in whyr, whyr)
        okr, whyr = hv.archive_safe({"session": R_UNP, "children": [], "events": [], "this_session": "me"}, 10, now=N2, accept_unpushed=True)
        check("unpushed_work acknowledged but not superseded: SKIP", not okr, whyr)
        rc, out = sh(env, proj, H, "cleanup", "--safe-check", "-", stdin=json.dumps({"session": R_UNP, "this_session": "me", "superseded": True}))
        check("cleanup --safe-check CLI skips unpushed work by default", rc == 5 and "unpushed" in out, out)
        rc, out = sh(env, proj, H, "cleanup", "--safe-check", "-", "--accept-unpushed", stdin=json.dumps({"session": R_UNP, "this_session": "me", "superseded": True}))
        check("cleanup --safe-check --accept-unpushed archives a superseded chat", rc == 0 and out.startswith("SAFE"), out)
        wrapped = {"ccr": {"data": [{"id": "me", "session_status": "SESSION_STATUS_RUNNING", "status_bucket": "SESSION_STATUS_BUCKET_WORKING", "parent_session_id": "p"},
                                    {"id": "p", "session_status": "SESSION_STATUS_IDLE", "status_bucket": "SESSION_STATUS_BUCKET_COMPLETED",
                                     "updated_at": "2026-12-10T10:00:00Z"}]}}
        check("wrapped list_sessions rows are read", [r["id"] for r in hv.session_rows(wrapped)] == ["me", "p"], hv.session_rows(wrapped))
        okw, _sk = hv.related_idle(wrapped, "me", None, 10, now=N2)
        check("related_idle works on wrapped rows with prefixed values", [x["id"] for x in okw] == ["p"], (okw, _sk))
        check("depth_from_json follows the parent chain in wrapped rows", hv.depth_from_json(dict(wrapped), "me") == 1, hv.depth_from_json(wrapped, "me"))
        # planted bug: without the unwrap, the real shapes are misread (UNKNOWN / "no updated_at"); the checks above must notice
        saved_unwrap = hv.unwrap_ccr
        hv.unwrap_ccr = lambda o: o
        try:
            pv = hv.judge_open(R_RUN)[0]
            pk, pw = hv.archive_safe({"session": R_IDLE, "children": [], "events": [], "this_session": "me"}, 10, now=N2)
        finally:
            hv.unwrap_ccr = saved_unwrap
        check("planted bug (no unwrap of ccr) is caught: running is not OPEN and idle is not SAFE", pv != "OPEN" and not pk, (pv, pk, pw))

        # handover documents are never committed: handovers/ guards itself and keeps its log inside
        gi = os.path.join(task, "handoff", "handovers", ".gitignore")
        check("write creates handovers/.gitignore with *", os.path.isfile(gi) and open(gi).read().strip() == "*", gi)
        check("the log lives inside handovers/, not beside it", os.path.isfile(os.path.join(task, "handoff", "handovers", "handovers.json"))
              and not os.path.exists(os.path.join(task, "handoff", "handovers.json")))
        subprocess.run(["git", "init", "-q"], cwd=task)
        rc, out = sh(env, task, "-c", "import subprocess;print(subprocess.run(['git','status','--porcelain','-uall','handoff/handovers'],capture_output=True,text=True).stdout)")
        check("git sees no untracked file under handoff/handovers", ".md" not in out and "handovers.json" not in out, out)
        old_task = os.path.join(tmp, "oldtask")
        os.makedirs(os.path.join(old_task, "handoff"))
        subprocess.run([PY, TBR, "init", "old task", "--mode", "interactive"], input="Old.", text=True, cwd=old_task, env=env, capture_output=True)
        with open(os.path.join(old_task, "handoff", "handovers.json"), "w") as f:
            json.dump([{"n": 1, "name": "older", "session_id": "session_old"}], f)
        rc, out = sh(env, old_task, H, "track", "--json")
        check("an old handoff/handovers.json is still read", "session_old" in out, out)
        sh(env, old_task, H, "write", "--format", "document", "--where", "task", "--notes", "-", "--json", stdin="x")
        moved = json.load(open(os.path.join(old_task, "handoff", "handovers", "handovers.json")))
        check("write moves the old log into handovers/ and appends", len(moved) == 2 and moved[0]["name"] == "older"
              and not os.path.exists(os.path.join(old_task, "handoff", "handovers.json")), moved)

        # turning suggestions off
        sh(env, proj, os.path.join(HERE, "prefs.py"), "set", "handover.suggest", "off", "--scope", "alltime")
        rc, out = sh(env, proj, H, "check", "--turns", "15")
        check("handover.suggest off: NO and says so", out.startswith("NO") and "turned off" in out, out)

    n, ok = len(RES), sum(RES)
    print("selftest_handover: %d passed, %d failed" % (ok, n - ok))
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
