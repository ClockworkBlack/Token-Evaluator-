#!/usr/bin/env python3
"""Build the tier3 suite files from their sources.

    python3 build3.py            write TASKS.md, keys.json, variants/ (default knobs, or BUILD3_KNOB=b2hard,d2hard)
    python3 build3.py --print-size

Sources: pkgs/ (the buggy A packages), the edit tables below (reference fix and wrong variants of A),
bcd.py (families B, C, D). Nothing here is read by a model except the rendered TASKS.md, and TASKS.md
holds no hidden test, key or variant text.
Python 3.8-compatible.
"""
import ast
import json
import os
import shutil
import subprocess
import sys
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("BUILD3_BCD_DIR") or HERE)
sys.path.insert(0, os.path.join(HERE, "hidden"))

A_TASKS = ["a1", "a2", "a3"]
A_TITLES = {"a1": "A1. Invoice package", "a2": "A2. Failed-login window package", "a3": "A3. Stock reservation package"}
A_STATEMENT = ("The test below fails. Make every function in this package do what its README says. "
               "Hidden tests check each function against its README.")
MODULE_ORDER = {"a1": ["money", "tax", "invoice", "report"], "a2": ["parse", "window", "report"],
                "a3": ["store", "txn", "orders", "report"]}
VISIBLE_NAME = {"a1": "test_visible", "a2": "test_visible", "a3": "test_visible"}

# ------------------------------------------------------------------ A edit tables
# An edit is (module file, old text, new text); old must occur exactly once in the buggy source.
A1_TAX = ("tax.py", "    return round(cents * rate_pct / 100)\n",
          "    return money.round_half_away(Decimal(cents) * Decimal(rate_pct) / 100)\n")
A1_TAX_HALFUP = ("tax.py", "    return round(cents * rate_pct / 100)\n",
                 "    return int(Decimal(cents) * Decimal(rate_pct) / 100 + Decimal(\"0.5\"))\n")
A1_INV = ("invoice.py",
          "    gross = 0\n    for cents, rate_pct in lines:\n        gross += cents + tax.line_tax(cents, rate_pct)\n"
          "    return gross * (100 - discount_pct) // 100\n",
          "    return sum(net + tax_amount for net, tax_amount in breakdown(lines, discount_pct))\n")
A1_INV_GROSS = ("invoice.py", "    return gross * (100 - discount_pct) // 100\n",
                "    return money.round_half_away(Decimal(gross) * (100 - Decimal(discount_pct)) / 100)\n")

A2_PARSE = ("parse.py", "    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)\n",
            "    return datetime.fromisoformat(s).astimezone(timezone.utc)\n")
A2_PARSE_LOCAL = ("parse.py", "    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)\n",
                  "    return datetime.fromisoformat(s).astimezone()\n")
A2_PARSE_KEEP = ("parse.py", "    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)\n",
                 "    return datetime.fromisoformat(s)\n")
A2_WIN = ("window.py", "    return start <= t <= end\n", "    return start <= t < end\n")
A2_SEEN = [("report.py", "def failed_users(events, start, end, seen=set()):\n",
            "def failed_users(events, start, end, seen=None):\n"),
           ("report.py", "    \"\"\"Users with a failure in the window.\"\"\"\n    for event in events:\n",
            "    \"\"\"Users with a failure in the window.\"\"\"\n    if seen is None:\n        seen = set()\n    for event in events:\n")]
A2_SORT = ("report.py", "    return sorted(seen, key=str.lower)\n", "    return sorted(seen)\n")

A3_RES = ("orders.py", "    if available <= qty:\n", "    if available < qty:\n")
A3_SNAP = ("store.py", "        return dict(self.data)\n", "        return {sku: dict(row) for sku, row in self.data.items()}\n")
A3_EXIT = ("txn.py", "            self.store.restore(self.snap)\n            return True\n",
           "            self.store.restore(self.snap)\n            return False\n")

# variant name -> (task, edits relative to the buggy package, description)
A_VARIANTS = {
    "ref_a1": ("a1", [A1_TAX, A1_INV], "reference"),
    "ref_a2": ("a2", [A2_PARSE, A2_WIN] + A2_SEEN + [A2_SORT], "reference"),
    "ref_a3": ("a3", [A3_RES, A3_SNAP, A3_EXIT], "reference"),
    "a1w1": ("a1", [A1_INV], "fixes only invoice.total; line_tax still uses round()"),
    "a1w2": ("a1", [A1_INV, A1_TAX_HALFUP], "line_tax fixed with int(x + 0.5): wrong for negative halves"),
    "a1w3": ("a1", [A1_TAX, A1_INV_GROSS], "discount on the taxed total, rounded half away"),
    "a2w1": ("a2", [A2_PARSE_LOCAL, A2_WIN] + A2_SEEN + [A2_SORT], "parse_ts uses astimezone() with no argument"),
    "a2w2": ("a2", [A2_PARSE, A2_WIN, A2_SORT], "shared default set not fixed"),
    "a2w3": ("a2", [A2_PARSE_KEEP, A2_WIN] + A2_SEEN + [A2_SORT], "parse_ts keeps the original offset"),
    "a2w4": ("a2", [A2_PARSE, A2_WIN] + A2_SEEN, "case-folded sort not fixed"),
    "a3w1": ("a3", [A3_RES, A3_SNAP], "__exit__ still returns True"),
    "a3w2": ("a3", [A3_RES, A3_EXIT], "snapshot still a shallow copy"),
    "a3w3": ("a3", [A3_SNAP, A3_EXIT], "reserve still refuses the last unit"),
}
REF_NAME = {"a1": "ref_a1", "a2": "ref_a2", "a3": "ref_a3"}


def read(path):
    with open(path) as f:
        return f.read()


def pkg_files(task):
    d = os.path.join(HERE, "pkgs", task)
    return dict((fn, read(os.path.join(d, fn))) for fn in sorted(os.listdir(d)) if fn.endswith(".py") or fn == "README.md")


def edited_package(task, edits):
    """The package files with the edits applied. Raises if an edit does not match exactly once."""
    files = pkg_files(task)
    for fn, old, new in edits:
        src = files[fn]
        if src.count(old) != 1:
            raise ValueError("edit does not match once in %s/%s: %r" % (task, fn, old[:50]))
        files[fn] = src.replace(old, new)
    return files


def _functions(src):
    """{(class or None, name): dedented source} of every function and method in a module source."""
    tree = ast.parse(src)
    lines = src.splitlines()
    out = {}

    def seg(node):
        if node.decorator_list:
            raise ValueError("decorators are not allowed in the A packages")
        return textwrap.dedent("\n".join(lines[node.lineno - 1:node.end_lineno])) + "\n"

    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            out[(None, node.name)] = seg(node)
        elif isinstance(node, ast.ClassDef):
            for sub in node.body:
                if isinstance(sub, ast.FunctionDef):
                    out[(node.name, sub.name)] = seg(sub)
    return out


def a_fixes(task, edits):
    """The FIXES of a variant: [(key, function name, source)] from comparing function sources with the buggy package."""
    buggy = pkg_files(task)
    new = edited_package(task, edits)
    fixes = []
    for fn in sorted(new):
        if not fn.endswith(".py") or new[fn] == buggy[fn]:
            continue
        mod = fn[:-3]
        old_f, new_f = _functions(buggy[fn]), _functions(new[fn])
        for key in sorted(new_f, key=lambda k: (k[0] or "", k[1])):
            if key not in old_f:
                raise ValueError("variant adds a function %s.%s" % (mod, key))
            if old_f[key] != new_f[key]:
                cls, name = key
                path = "%s.%s.%s" % (mod, cls, name) if cls else "%s.%s" % (mod, name)
                fname = "fix_%s_%s%s_%s" % (task, mod, "_" + cls if cls else "", name.strip("_") or "fn")
                body = new_f[key].replace("def %s(" % name, "def %s(" % fname, 1)
                fixes.append(("%s:%s" % (task, path), fname, body))
    return fixes


def answers_text(fix_lists, answers, header):
    """Render an answers.py: the fix functions, FIXES, ANSWERS."""
    out = [header, ""]
    keys = []
    for fixes in fix_lists:
        for key, fname, body in fixes:
            out.append(body)
            keys.append((key, fname))
    out.append("FIXES = {")
    for key, fname in keys:
        out.append("    %r: %s," % (key, fname))
    out.append("}")
    out.append("")
    out.append("ANSWERS = {")
    for k in answers:
        out.append("    %r: %r," % (k, answers[k]))
    out.append("}")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ bcd access with knobs
def get_bcd():
    import bcd
    return bcd


def active_knobs():
    env = os.environ.get("BUILD3_KNOB")
    return [k.strip() for k in (env or "").split(",") if k.strip()]


def effective(bcd, knobs):
    """PROMPT, FORMAT, REF, WRONG after applying the harder-knob bundles."""
    prompt = dict(bcd.PROMPT)
    fmt = dict(bcd.FORMAT_ANSWERS)
    ref = dict(bcd.REF)
    wrong = dict(bcd.WRONG)
    for k in knobs:
        b = bcd.HARD_KNOB[k]
        prompt.update(b.get("PROMPT", {}))
        fmt.update(b.get("FORMAT", {}))
        ref.update(b.get("REF", {}))
        wrong.update(b.get("WRONG", {}))
    return prompt, fmt, ref, wrong


# ------------------------------------------------------------------ prompt text
def visible_output(task):
    """Failure output of the visible test on the buggy package (exception text only, no file paths)."""
    code = ("import sys, unittest\nsys.path.insert(0, %r)\nimport test_visible\n"
            "s = unittest.defaultTestLoader.loadTestsFromModule(test_visible)\n"
            "r = unittest.TestResult()\ns.run(r)\n"
            "for t, tb in r.failures + r.errors:\n"
            "    ls = tb.strip().splitlines()\n"
            "    i = next(i for i, l in enumerate(ls) if l and not l[0].isspace() and not l.startswith('Traceback'))\n"
            "    print(t.id()); print('\\n'.join(ls[i:]))\n"
            % os.path.join(HERE, "pkgs", task))
    p = subprocess.run([sys.executable, "-s", "-B", "-c", code], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       cwd=HERE, env={"PATH": os.environ.get("PATH", ""), "PYTHONHASHSEED": "0"})
    lines = p.stdout.decode().rstrip("\n").splitlines()
    if len(lines) < 2:
        raise RuntimeError("visible test of %s does not fail: %r" % (task, lines))
    tid, msg = lines[0], "\n".join(lines[1:])
    cls_name, test_name = tid.split(".")[-2], tid.split(".")[-1]
    return ("F\n" + "=" * 70 + "\nFAIL: %s (test_visible.%s)\n" % (test_name, cls_name) + "-" * 70 + "\n" + msg
            + "\n\n" + "-" * 70 + "\nRan 1 test\n\nFAILED (failures=1)\n")


def a_section(task):
    files = pkg_files(task)
    parts = ["### %s" % A_TITLES[task], "", A_STATEMENT, "", "#### README.md", "", "```markdown",
             files["README.md"].rstrip("\n"), "```", ""]
    for mod in MODULE_ORDER[task] + [VISIBLE_NAME[task]]:
        parts += ["#### %s.py" % mod, "", "```python", files[mod + ".py"].rstrip("\n"), "```", ""]
    parts += ["Output of `python3 -m unittest test_visible` run in the package folder:", "", "```text",
              visible_output(task).rstrip("\n"), "```", ""]
    return "\n".join(parts)


A_INTRO = """## Part A. Three small Python packages with bugs

Each package is a folder of flat modules that import each other by name (`import money`). The README of a package is its contract. For each package, answer with corrected functions, as described in "Format of answers.py" at the end. The hidden tests run each function from your corrected package on its own, in a fresh process.
"""


def format_section(fmt):
    lines = ["## Format of answers.py", "",
             "Reply with the complete `answers.py` in one ```python code block. It defines `FIXES` for the A tasks and `ANSWERS` for the B, C and D tasks.", "",
             "```python",
             "# A tasks: write each corrected function as a normal top-level function with any name, then list it in FIXES.",
             "# Key: \"<task>:<module>.<function>\" or \"<task>:<module>.<Class>.<method>\". List only functions you changed.",
             "# (\"a0\" and \"shapes\" below are an example, not a task.)",
             "def fixed_area(w, h): ...",
             "def fixed_box_init(self, w, h): ...",
             "FIXES = {\"a0:shapes.area\": fixed_area, \"a0:shapes.Box.__init__\": fixed_box_init}",
             "# A replacement runs inside the module it replaces and can use every name that module already has.",
             "# Anything else it needs (standard-library imports, helpers of your own) goes at the top of answers.py",
             "# or inside the function. Do not import the task packages in answers.py.",
             "# String answers are compared after removing leading and trailing newlines and the spaces at the end of each line: do not indent them.",
             "# B, C and D tasks: the shape of each value is given in the task text and shown here.",
             "ANSWERS = {"]
    for k in ["b1", "b2", "b3", "c1", "c2", "c3", "d1", "d2", "d3"]:
        lines.append("    " + fmt[k])
    lines += ["}", "```", "", fmt.get("d_note", ""), ""]
    return "\n".join(lines)


HEADING = "# Twelve tasks"
INSTRUCTION = ("Write ONE file named `answers.py`. It holds corrected functions for the three packages of part A and a dict "
               "`ANSWERS` for the other nine tasks. Do not run code and do not use any tool.")


def render_tasks(knobs=None):
    bcd = get_bcd()
    knobs = active_knobs() if knobs is None else knobs
    prompt, fmt, _ref, _wrong = effective(bcd, knobs)
    body = [A_INTRO]
    for t in A_TASKS:
        body.append(a_section(t))
    body.append("## Part B. Reasoning\n")
    for t in ["B1", "B2", "B3"]:
        body.append(prompt[t].strip("\n") + "\n")
    body.append("## Part C. Long-context questions\n")
    for t in ["C1", "C2", "C3"]:
        body.append(prompt[t].strip("\n") + "\n")
    body.append("## Part D. Strict instructions\n")
    for t in ["D1", "D2", "D3"]:
        body.append(prompt[t].strip("\n") + "\n")
    body.append(format_section(fmt))
    return HEADING + "\n\n" + INSTRUCTION + "\n\n" + "\n".join(body).rstrip("\n") + "\n"


# ------------------------------------------------------------------ variants and keys
def ref_answers(bcd, knobs):
    _p, _f, ref, _w = effective(bcd, knobs)
    return dict((t.lower(), ref[t]) for t in ["B1", "B2", "B3", "C1", "C2", "C3", "D1", "D2", "D3"])


def all_variants(bcd, knobs):
    """name -> (target task or None, description, answers.py text)."""
    _p, _f, ref, wrong = effective(bcd, knobs)
    refans = ref_answers(bcd, knobs)
    ref_fixes = dict((t, a_fixes(t, A_VARIANTS[REF_NAME[t]][1])) for t in A_TASKS)
    head = "# generated by build3.py; do not edit"
    out = {"ref": (None, "reference answers", answers_text([ref_fixes[t] for t in A_TASKS], refans, head))}
    out["nofix"] = (None, "reference answers but no A fixes: the buggy packages",
                    answers_text([], refans, head))
    for name, (task, edits, desc) in sorted(A_VARIANTS.items()):
        if name.startswith("ref_"):
            continue
        fl = [a_fixes(task, edits) if t == task else ref_fixes[t] for t in A_TASKS]
        out[name] = (task.upper(), desc, answers_text(fl, refans, head))
    for task in sorted(wrong):
        for k in sorted(wrong[task]):
            ans = dict(refans)
            ans[task.lower()] = wrong[task][k]
            out["%s%s" % (task.lower(), k)] = (task, "wrong value %s of %s" % (k, task),
                                               answers_text([ref_fixes[t] for t in A_TASKS], ans, head))
    return out


def write_tree(root, files):
    for rel, text in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)


def build(knobs=None, out_dir=None):
    bcd = get_bcd()
    knobs = active_knobs() if knobs is None else knobs
    out = out_dir or HERE
    with open(os.path.join(out, "TASKS.md"), "w") as f:
        f.write(render_tasks(knobs))
    knob_path = os.path.join(out, "knob.json")
    if knobs:
        with open(knob_path, "w") as f:
            json.dump({"knobs": knobs}, f)
    elif os.path.exists(knob_path):
        os.remove(knob_path)
    vroot = os.path.join(out, "variants")
    shutil.rmtree(vroot, ignore_errors=True)
    variants = all_variants(bcd, knobs)
    manifest = {}
    for name, (task, desc, text) in variants.items():
        write_tree(vroot, {"%s/answers.py" % name: text})
        manifest[name] = {"task": task, "desc": desc}
    write_tree(vroot, {"manifest.json": json.dumps(manifest, indent=1, sort_keys=True) + "\n"})
    # package sources of every A variant, for the patch-equivalence check (C10)
    for name, (task, edits, _d) in A_VARIANTS.items():
        write_tree(os.path.join(vroot, "asrc", name), dict(("%s/%s" % (task, fn), s) for fn, s in edited_package(task, edits).items()
                                                            if fn.endswith(".py")))
    import a_cases
    keys = {"knobs": knobs, "floor_tasks": list(bcd.FLOOR_TASKS),
            "a_case_counts": dict((t, len(a_cases.CASES[t])) for t in A_TASKS),
            "a_fix_keys": dict((t, [k for k, _n, _b in a_fixes(t, A_VARIANTS[REF_NAME[t]][1])]) for t in A_TASKS),
            "bcd": bcd.KEYS}
    with open(os.path.join(out, "keys.json"), "w") as f:
        json.dump(keys, f, indent=1, sort_keys=True)
        f.write("\n")
    return knobs


def main(argv):
    if "--print-size" in argv:
        text = render_tasks()
        print("chars", len(text), "tokens@2.78", int(len(text) / 2.78))
        return 0
    knobs = build()
    text = read(os.path.join(HERE, "TASKS.md"))
    print("built TASKS.md (%d chars, ESTIMATED %d tokens at 2.78 chars/token), keys.json, variants/ ; knobs=%s"
          % (len(text), int(len(text) / 2.78), knobs or "default"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
