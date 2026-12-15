"""SPEC2: specification with control flow and hidden state. The model writes `transform(rec)` from K numbered rules.

Same task form, record and phrase meanings as SPEC (`fam_spec.py`, whose record generator, condition atoms, actions,
English phrases, Python source phrases, child-process runner and exact comparison are reused unchanged), without SPEC's
control rules (skip, stop). New classes whose effect depends on control flow and state:
  tag loop     "For each tag, in order: if <tag condition>, <tag action>." builds a NEW list from the old one;
  original     "the original <field>" in a condition = the value the field had when `transform` was called;
  group        "Rules a to b form a group: only the first rule of the group whose condition is true is applied.";
  repeat       "Repeat rules a to b, in order, while <condition>, at most r rounds." (a group may stand in its body);
  counter      one integer per call: "add j to the counter", "the counter is at least c", "set F to the counter";
  expression   "set F to G * a + H // b - c" and "set code to the first c characters of name followed by the last digit
               of qty".
Level table (FIXED; fam level L: K rules, tag loops, original refs, groups (size), repeats (r <=), groups inside
repeats, counter rules, expression rules): 1: 6,1,0,0,0,0,0,1; 2: 9,1,1,0,0,0,0,1; 3: 13,2,1,1(3),0,0,0,2;
4: 18,2,2,1(3),0,0,2,2; 5: 25,3,2,1(4),1(3),0,3,3; 6: 34,4,3,2(4),1(3),0,4,3; 7: 46,5,4,2(4),2(4),1,5,4;
8: 62,7,5,3(5),2(4),1,6,5; 9: 84,9,6,4(5),3(5),2,8,6; 10: 113,12,8,5(5),3(5),2,10,8; 11: 152,16,10,6(6),4(6),3,12,10;
12: 205,20,12,8(6),5(6),4,15,12; above 12: K, tag loops, original refs, groups, counter rules and expression rules x1.35
per level (rounded), repeats +1 and groups inside repeats +1 per level, group size 6, r <= 6. A repeat body is a driver
rule, two further rules and the groups placed in it; every rule of the K counts once. Hidden tests: 300, and max(300, K)
above level 12. Counter rules = rules whose action adds to or reads the counter ("add j to the counter", "set F to the
counter", a repeat's own counter step); further conditions read it ("the counter is at least c"): the reading rules
after each counter step, one condition in about every second rule of the table's counter count, and counter-driven
repeats.

Coverage (asserted while generating; a structure that cannot be covered is regenerated with the next sub-seed):
 * every rule condition is true on some hidden test and false on another; every group member is the first true member
   on some test and is not applied on another (the first member: its condition false; the others: an earlier member
   true); every repeat runs 0, 1 and at least 2 rounds on some tests and stops at its cap with the condition still true
   on some test; every tag-loop condition is true for some tag and false for another;
 * mutation claims: deleting any rule, moving any numeric threshold (counter thresholds included) by one in either
   direction, reading any `original` as the current value, making a tag loop do nothing, reading a remove loop on the
   list it reads, reading a group as "apply every true member", reading a repeat as do-while, and moving a repeat's
   cap by one each change some hidden test's output. Each claim carries up to 3 witness records whose mutated state runs
   alongside the real one through every later unit; a candidate unit is redrawn unless it leaves every earlier claim a
   live witness. At the end every claim must still differ in the returned record, and the hidden tests are a greedy
   cover of the witnesses and the events, filled up with further pool records.
Generation is one left-to-right pass over a pool of records; the first unit is a conditional counter step (increment 1,
so counters differ), every counter step is followed by a reading rule ("if the counter is at least c then <action that
changes the record>", c chosen so that it tells the real run from the mutated run of each claim that so far differs
only in the counter) and the last units are such readers too, so no counter step is left unread; "set F to the counter" rules
carry a rare condition (a large counter) and rule bodies inside repeats use non-overwriting actions only, so that the
claims survive them. Builds levels 1-16 within the R1 limits.
check(): as SPEC (the answer runs in a child process, `python3 -I`, 20 s for all tests, every value compared exactly,
types included). score(): right = number of hidden tests whose returned dict is exactly the expected one.
Reference: Python source emitted from the program. Wrong: one mutant per claim class present (group applied as "every
true member", repeat as do-while, remove loop on its own list, original as current, counter threshold off by one,
other threshold off by one, a rule dropped, a repeat cap off by one), each verified by its claim to change some test.
Two-way key: the generator's interpreter against exec() of the emitted source on all hidden tests plus 2,000 random
records; selfcheck re-verifies the events and the mutation claims (all of them up to level 6, a sample above).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from rng import R, EPOCH  # noqa: E402
import fam_spec as S  # noqa: E402

NAME = "spec2"
TITLE = "Implement the specification with control flow"
SKILL = "specification with groups, repeats, a counter and tag loops to exact code without running it"
ANSWER_KIND = "code"

NUMS = S.NUMS
_TRIES_UNIT = 80      # redraws per unit
_ATTEMPTS = 24        # sub-seeds r.child("try", i); 24 since step 6: family 19 seed 2 builds at try 10, 20 seed 3 at try 9 (earlier tries unchanged)
_WIT = 3              # witnesses per claim
_WIT_MIN = 1         # a new claim needs at least this many
_BIG = 10 ** 15
_STRMAX = 3000

# fam level -> (K, tag loops, original refs, groups, group size, repeats, r max, groups in repeats, counter, expr)
_TABLE = {
    1: (6, 1, 0, 0, 0, 0, 0, 0, 0, 1),
    2: (9, 1, 1, 0, 0, 0, 0, 0, 0, 1),
    3: (13, 2, 1, 1, 3, 0, 0, 0, 0, 2),
    4: (18, 2, 2, 1, 3, 0, 0, 0, 2, 2),
    5: (25, 3, 2, 1, 4, 1, 3, 0, 3, 3),
    6: (34, 4, 3, 2, 4, 1, 3, 0, 4, 3),
    7: (46, 5, 4, 2, 4, 2, 4, 1, 5, 4),
    8: (62, 7, 5, 3, 5, 2, 4, 1, 6, 5),
    9: (84, 9, 6, 4, 5, 3, 5, 2, 8, 6),
    10: (113, 12, 8, 5, 5, 3, 5, 2, 10, 8),
    11: (152, 16, 10, 6, 6, 4, 6, 3, 12, 10),
    12: (205, 20, 12, 8, 6, 5, 6, 4, 15, 12),
}


def _x135(v):
    return (v * 135 + 50) // 100


def knobs(level):
    level = max(1, int(level))
    if level <= 12:
        row = _TABLE[level]
    else:
        row = _TABLE[12]
        for _ in range(level - 12):
            row = (_x135(row[0]), _x135(row[1]), _x135(row[2]), _x135(row[3]), 6, row[5] + 1, 6, row[7] + 1,
                   _x135(row[8]), _x135(row[9]))
    k, nt, no, ng, gs, nr, rmax, gin, nc, nx = row
    tests = 300 if level <= 12 else min(min(800, 400 + 4 * k), max(300, k))   # never more than the pool (800 from family 17)
    return {"rules": k, "tagloops": nt, "originals": no, "groups": ng, "gsize": gs, "repeats": nr, "rmax": rmax,
            "groups_in_repeats": gin, "counter_rules": nc, "expr_rules": nx, "tests": tests,
            "compound": level >= 3, "pool": min(800, 400 + 4 * k)}


# ---------------------------------------------------------------- program
# unit / item: rule   ["r", cond, act, rid]
#              group  ["g", [rule, ...], mode, gid]          mode None or "all" (wrong reading)
#              repeat ["p", cond, r, [item, ...], mode, pid] mode None or "dowhile" (wrong reading); items: rule, group
# cond: SPEC atoms and ["and"|"or", A, B] ["not", A] plus ["ctr", c] and ["orig", atom]
# act: SPEC actions plus ["tag", tc, ta, mode] ["cadd", j] ["cset", F] ["xe", F, G, a, H, b, c] ["xc", c]
# tag cond: ["starts", x] ["ends", x] ["lenge", n] ["lenle", n] ["has", ch] ["in", [x, ...]]
# tag action: ["up"] ["rep", w] ["rm"] ["app", s] ["once"] ["nop"]; tag mode None or "inplace" (wrong reading)
def _ccond(c, rec, o, ctr):
    k = c[0]
    if k == "and":
        return _ccond(c[1], rec, o, ctr) and _ccond(c[2], rec, o, ctr)
    if k == "or":
        return _ccond(c[1], rec, o, ctr) or _ccond(c[2], rec, o, ctr)
    if k == "not":
        return not _ccond(c[1], rec, o, ctr)
    if k == "orig":
        return S._cond(c[1], o)
    if k == "ctr":
        return ctr >= c[1]
    return S._cond(c, rec)


def _tcond(tc, t):
    k = tc[0]
    if k == "starts":
        return t[:len(tc[1])] == tc[1]
    if k == "ends":
        return t[len(t) - len(tc[1]):] == tc[1] if len(t) >= len(tc[1]) else False
    if k == "lenge":
        return len(t) >= tc[1]
    if k == "lenle":
        return len(t) <= tc[1]
    if k == "has":
        return t.find(tc[1]) >= 0
    return any(t == x for x in tc[1])


def _tag_loop(tc, ta, mode, rec, ev, rid):
    old = rec["tags"]
    if mode == "inplace":
        i = 0
        while i < len(old):
            t = old[i]
            if _tcond(tc, t):
                old.remove(t)
            i += 1
        return
    new = []
    kind = ta[0]
    for t in old:
        v = _tcond(tc, t)
        if ev is not None:
            ev.add(("tt" if v else "tf", rid))
        if not v or kind == "nop":
            new.append(t)
        elif kind == "up":
            new.append(t.upper())
        elif kind == "rep":
            new.append(ta[1])
        elif kind == "rm":
            pass
        elif kind == "app":
            new.append(t + ta[1])
        else:  # once
            if t not in new:
                new.append(t)
    rec["tags"] = new


def _apply(act, rec, ctr, ev, rid):
    k = act[0]
    if k == "cadd":
        return ctr + act[1]
    if k == "cset":
        rec[act[1]] = ctr
    elif k == "xe":
        rec[act[1]] = rec[act[2]] * act[3] + rec[act[4]] // act[5] - act[6]
    elif k == "xc":
        rec["code"] = rec["name"][:act[1]] + str(abs(rec["qty"]) % 10)
    elif k == "tag":
        _tag_loop(act[1], act[2], act[3], rec, ev, rid)
    else:
        S._act(act, rec)
    return ctr


def _run_rule(rule, rec, o, ctr, ev):
    cond = rule[1]
    if cond is not None:
        v = _ccond(cond, rec, o, ctr)
        if ev is not None:
            ev.add(("T" if v else "F", rule[3]))
        if not v:
            return ctr
    return _apply(rule[2], rec, ctr, ev, rule[3])


def _run_group(g, rec, o, ctr, ev):
    allmode = g[2] == "all"
    fired = False
    for i, m in enumerate(g[1]):
        if fired and not allmode:
            if ev is not None:
                ev.add(("blk", m[3]))
            continue
        cond = m[1]
        v = True if cond is None else _ccond(cond, rec, o, ctr)
        if v:
            if ev is not None:
                ev.add(("first", m[3]))
            ctr = _apply(m[2], rec, ctr, ev, m[3])
            fired = True
        elif ev is not None and i == 0:
            ev.add(("F", m[3]))
    return ctr


def _run_items(items, rec, o, ctr, ev):
    for it in items:
        k = it[0]
        if k == "r":
            ctr = _run_rule(it, rec, o, ctr, ev)
        elif k == "g":
            ctr = _run_group(it, rec, o, ctr, ev)
        else:
            cond, cap, body = it[1], it[2], it[3]
            rounds = 0
            if it[4] == "dowhile":
                while rounds < cap:
                    ctr = _run_items(body, rec, o, ctr, ev)
                    rounds += 1
                    if not _ccond(cond, rec, o, ctr):
                        break
            else:
                while rounds < cap and _ccond(cond, rec, o, ctr):
                    ctr = _run_items(body, rec, o, ctr, ev)
                    rounds += 1
                if ev is not None:
                    ev.add(("rd", it[5], min(rounds, 2)))
                    if rounds == cap and _ccond(cond, rec, o, ctr):
                        ev.add(("cap", it[5]))
    return ctr


def run_prog(prog, rec, ev=None):
    """The program interpreter (first way): the output record for one input record."""
    s = S._copy(rec)
    _run_items(prog, s, rec, 0, ev)
    return s


def _count_rules(items):
    n = 0
    for it in items:
        if it[0] == "r":
            n += 1
        elif it[0] == "g":
            n += len(it[1])
        else:
            n += _count_rules(it[3])
    return n


def _number(items, base):
    """Assign rule ids (0-based, flat order) to a list of items; returns the next free id."""
    for it in items:
        if it[0] == "r":
            it[3] = base
            base += 1
        elif it[0] == "g":
            it[3] = base
            for m in it[1]:
                m[3] = base
                base += 1
        else:
            it[5] = base
            base = _number(it[3], base)
    return base


def _required(items, out=None):
    """Event keys every hidden-test set must show (see the module docstring)."""
    out = [] if out is None else out
    for it in items:
        if it[0] == "r":
            if it[1] is not None:
                out += [("T", it[3]), ("F", it[3])]
            if it[2][0] == "tag":
                out += [("tt", it[3]), ("tf", it[3])]
        elif it[0] == "g":
            for i, m in enumerate(it[1]):
                out.append(("first", m[3]))
                if i == 0:
                    out.append(("F", m[3]))
                else:
                    out.append(("blk", m[3]))
        else:
            out += [("rd", it[5], 0), ("rd", it[5], 1), ("rd", it[5], 2), ("cap", it[5])]
            _required(it[3], out)
    return out


# ---------------------------------------------------------------- English
def _q(x):
    return json.dumps(x)


def _orig_en(a):
    k = a[0]
    op = S._OP_EN
    if k == "cmp":
        return "the original %s %s %d" % (a[1], op[a[2]], a[3])
    if k == "between":
        return "the original %s is between %d and %d (inclusive)" % (a[1], a[2], a[3])
    if k == "parity":
        return "the original %s is %s" % (a[1], "even" if a[2] == 0 else "odd")
    if k == "divisible":
        return "the original %s is divisible by %d" % (a[1], a[2])
    if k == "starts":
        return "the original %s starts with %s" % (a[1], _q(a[2]))
    if k == "contains":
        return "the original %s contains %s" % (a[1], _q(a[2]))
    if k == "len":
        return "the length of the original %s %s %d" % (a[1], op[a[2]], a[3])
    if k == "hastag":
        return "the original tags include %s" % _q(a[1])
    if k == "ntags":
        return "the number of the original tags %s %d" % (op[a[1]], a[2])
    if k == "vip":
        return "the original vip is %s" % ("true" if a[1] else "false")
    return "the original region is one of [%s]" % ", ".join(_q(x) for x in a[1])


def _cen(c):
    k = c[0]
    if k in ("and", "or"):
        return "(%s) %s (%s)" % (_cen(c[1]), k, _cen(c[2]))
    if k == "not":
        return "not (%s)" % _cen(c[1])
    if k == "ctr":
        return "the counter is at least %d" % c[1]
    if k == "orig":
        return _orig_en(c[1])
    return S._cond_en(c)


def _tcond_en(tc):
    k = tc[0]
    if k == "starts":
        return "the tag starts with %s" % _q(tc[1])
    if k == "ends":
        return "the tag ends with %s" % _q(tc[1])
    if k == "lenge":
        return "the tag has at least %d characters" % tc[1]
    if k == "lenle":
        return "the tag has at most %d characters" % tc[1]
    if k == "has":
        return "the tag contains the letter %s" % _q(tc[1])
    return "the tag is one of [%s]" % ", ".join(_q(x) for x in tc[1])


def _tact_en(ta):
    k = ta[0]
    if k == "up":
        return "uppercase it"
    if k == "rep":
        return "replace it by %s" % _q(ta[1])
    if k == "rm":
        return "remove it"
    if k == "app":
        return "append %s to it" % _q(ta[1])
    if k == "once":
        return "keep it once"
    return "leave it as it is"


def _aen(a):
    k = a[0]
    if k == "cadd":
        return "add %d to the counter" % a[1]
    if k == "cset":
        return "set %s to the counter" % a[1]
    if k == "xe":
        return "set %s to %s * %d + %s // %d - %d" % (a[1], a[2], a[3], a[4], a[5], a[6])
    if k == "xc":
        return "set code to the first %d characters of name followed by the last digit of qty" % a[1]
    return S._act_en(a)


def _rule_line(rule):
    n, cond, act = rule[3] + 1, rule[1], rule[2]
    if act[0] == "tag":
        return "Rule %d: For each tag, in order: if %s, %s." % (n, _tcond_en(act[1]), _tact_en(act[2]))
    if cond is None:
        return "Rule %d: always %s." % (n, _aen(act))
    return "Rule %d: if %s then %s." % (n, _cen(cond), _aen(act))


def _lines(items, out):
    for it in items:
        if it[0] == "r":
            out.append(_rule_line(it))
        elif it[0] == "g":
            a = it[3] + 1
            out.append("Rules %d to %d form a group: only the first rule of the group whose condition is true is "
                       "applied." % (a, a + len(it[1]) - 1))
            for m in it[1]:
                out.append(_rule_line(m))
        else:
            a = it[5] + 1
            out.append("Repeat rules %d to %d, in order, while %s, at most %d rounds." % (
                a, a + _count_rules(it[3]) - 1, _cen(it[1]), it[2]))
            _lines(it[3], out)
    return out


# ---------------------------------------------------------------- Python source (second way)
def _tcond_src(tc):
    k = tc[0]
    if k == "starts":
        return "_t.startswith(%s)" % _q(tc[1])
    if k == "ends":
        return "_t.endswith(%s)" % _q(tc[1])
    if k == "lenge":
        return "len(_t) >= %d" % tc[1]
    if k == "lenle":
        return "len(_t) <= %d" % tc[1]
    if k == "has":
        return "%s in _t" % _q(tc[1])
    return "_t in (%s,)" % ", ".join(_q(x) for x in tc[1])


def _csrc(c):
    k = c[0]
    if k in ("and", "or"):
        return "(%s) %s (%s)" % (_csrc(c[1]), k, _csrc(c[2]))
    if k == "not":
        return "not (%s)" % _csrc(c[1])
    if k == "ctr":
        return "ctr >= %d" % c[1]
    if k == "orig":
        return S._cond_src(c[1]).replace("r[", "o[")
    return S._cond_src(c)


def _asrc(a):
    k = a[0]
    if k == "cadd":
        return ["ctr += %d" % a[1]]
    if k == "cset":
        return ['r[%s] = ctr' % _q(a[1])]
    if k == "xe":
        return ['r[%s] = r[%s] * %d + r[%s] // %d - %d' % (_q(a[1]), _q(a[2]), a[3], _q(a[4]), a[5], a[6])]
    if k == "xc":
        return ['r["code"] = r["name"][:%d] + str(abs(r["qty"]) %% 10)' % a[1]]
    if k == "tag":
        tc, ta = a[1], a[2]
        if a[3] == "inplace":
            return ['for _t in r["tags"]:', "    if %s:" % _tcond_src(tc), '        r["tags"].remove(_t)']
        kind = ta[0]
        body = {"up": ["_new.append(_t.upper())"], "rep": ["_new.append(%s)" % _q(ta[1] if kind == "rep" else "")],
                "rm": ["pass"], "app": ["_new.append(_t + %s)" % _q(ta[1] if kind == "app" else "")],
                "once": ["if _t not in _new:", "    _new.append(_t)"], "nop": ["_new.append(_t)"]}[kind]
        return (["_new = []", 'for _t in r["tags"]:', "    if %s:" % _tcond_src(tc)] + ["        " + b for b in body] +
                ["    else:", "        _new.append(_t)", 'r["tags"] = _new'])
    return S._act_src(a)


def _rule_src(rule, ind):
    pad = " " * ind
    out = [pad + "# Rule %d" % (rule[3] + 1)]
    body = _asrc(rule[2])
    if rule[1] is None or rule[2][0] == "tag":
        out += [pad + b for b in body]
    else:
        out.append(pad + "if %s:" % _csrc(rule[1]))
        out += [pad + "    " + b for b in body]
    return out


def _items_src(items, ind):
    pad = " " * ind
    out = []
    for it in items:
        if it[0] == "r":
            out += _rule_src(it, ind)
        elif it[0] == "g":
            out.append(pad + "# Rules %d to %d: group" % (it[3] + 1, it[3] + len(it[1])))
            for i, m in enumerate(it[1]):
                head = "if" if (i == 0 or it[2] == "all") else "elif"
                out.append(pad + "%s %s:" % (head, "True" if m[1] is None else _csrc(m[1])))
                out.append(pad + "    # Rule %d" % (m[3] + 1))
                out += [pad + "    " + b for b in _asrc(m[2])]
        else:
            out.append(pad + "# Rules %d to %d: repeat" % (it[5] + 1, it[5] + _count_rules(it[3])))
            out.append(pad + "for _rd in range(%d):" % it[2])
            if it[4] == "dowhile":
                out += _items_src(it[3], ind + 4)
                out.append(pad + "    if not (%s):" % _csrc(it[1]))
                out.append(pad + "        break")
            else:
                out.append(pad + "    if not (%s):" % _csrc(it[1]))
                out.append(pad + "        break")
                out += _items_src(it[3], ind + 4)
    return out


def emit(prog):
    """Python source of transform(rec) for the program."""
    out = ["import re", "", "", "def transform(rec):", "    r = dict(rec)", '    r["tags"] = list(rec["tags"])',
           "    o = rec", "    ctr = 0"]
    out += _items_src(prog, 4)
    out.append("    return r")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- mutants (the coverage claims and the wrong answers)
def _thr(c, path=()):
    """[(path, index)] of every numeric threshold in condition c (counter thresholds included)."""
    if c is None:
        return []
    k = c[0]
    if k in ("and", "or"):
        return _thr(c[1], path + (1,)) + _thr(c[2], path + (2,))
    if k in ("not", "orig"):
        return _thr(c[1], path + (1,))
    if k == "ctr":
        return [(list(path), 1)]
    if k in ("cmp", "len"):
        return [(list(path), 3)]
    if k == "between":
        return [(list(path), 2), (list(path), 3)]
    if k == "ntags":
        return [(list(path), 2)]
    return []


def _orig_paths(c, path=()):
    if c is None:
        return []
    k = c[0]
    if k in ("and", "or"):
        return _orig_paths(c[1], path + (1,)) + _orig_paths(c[2], path + (2,))
    if k == "not":
        return _orig_paths(c[1], path + (1,))
    if k == "orig":
        return [list(path)]
    return []


def _unorig(c, path):
    c = json.loads(json.dumps(c))
    if not path:
        return c[1]
    node = c
    for p in path[:-1]:
        node = node[p]
    node[path[-1]] = node[path[-1]][1]
    return c


def _at(c, path):
    node = c
    for p in path:
        node = node[p]
    return node


def _cond_variants(cond):
    """[(class, text, new condition)] for one condition."""
    out = []
    for path, ix in _thr(cond):
        cls = "ctr" if _at(cond, path)[0] == "ctr" else "thr"
        for d in (-1, 1):
            out.append((cls, "a threshold moved by %d" % d, S._mut_cond(cond, path, ix, d)))
    for path in _orig_paths(cond):
        out.append(("orig", "an original value read as the current one", _unorig(cond, path)))
    return out


def _rule_variants(rule):
    """[(class, label, [replacement items])] for one rule item."""
    n = rule[3] + 1
    out = [("drop", "rule %d dropped" % n, [])]
    for cls, txt, nc in _cond_variants(rule[1]):
        out.append((cls, "rule %d: %s" % (n, txt), [["r", nc, rule[2], rule[3]]]))
    act = rule[2]
    if act[0] == "tag":
        out.append(("nop", "rule %d: the tag action skipped" % n, [["r", None, ["tag", act[1], ["nop"], None],
                                                                 rule[3]]]))
        if act[2][0] == "rm":
            out.append(("inplace", "rule %d: tags removed from the list being read" % n,
                        [["r", None, ["tag", act[1], act[2], "inplace"], rule[3]]]))
    return out


def _group_variants(g):
    out = []
    n = len(g[1])
    for i, m in enumerate(g[1]):
        for cls, label, repl in _rule_variants(m):
            if cls == "drop":
                if n < 2:
                    continue
                members = g[1][:i] + g[1][i + 1:]
            else:
                members = g[1][:i] + repl + g[1][i + 1:]
            out.append((cls, label.replace("rule", "group rule", 1), [["g", members, g[2], g[3]]]))
    out.append(("gall", "group at rule %d: every true member applied" % (g[3] + 1),
                [["g", g[1], "all", g[3]]]))
    return out


def _item_variants(it):
    return _rule_variants(it) if it[0] == "r" else _group_variants(it)


def _unit_variants(u):
    """All mutants of one top-level unit: [(class, label, [replacement units])]."""
    if u[0] != "p":
        return _item_variants(u)
    out = []
    for b, it in enumerate(u[3]):
        for cls, label, repl in _item_variants(it):
            body = u[3][:b] + repl + u[3][b + 1:]
            out.append((cls, label, [["p", u[1], u[2], body, u[4], u[5]]]))
    for cls, txt, nc in _cond_variants(u[1]):
        out.append((cls, "repeat at rule %d: %s" % (u[5] + 1, txt), [["p", nc, u[2], u[3], u[4], u[5]]]))
    for d in (-1, 1):
        if u[2] + d >= 1:
            out.append(("cap", "repeat at rule %d: cap moved by %d" % (u[5] + 1, d),
                        [["p", u[1], u[2] + d, u[3], u[4], u[5]]]))
    out.append(("dowhile", "repeat at rule %d: condition checked after each round" % (u[5] + 1),
                [["p", u[1], u[2], u[3], "dowhile", u[5]]]))
    return out


def _all_mutants(prog):
    out = []
    for ui, u in enumerate(prog):
        for cls, label, repl in _unit_variants(u):
            out.append((cls, label, ui, repl))
    return out


# ---------------------------------------------------------------- generation
class _Fail(Exception):
    pass


def _skeleton(kn, r):
    """The ordered top-level units with their special kinds; no rule content yet."""
    K, nt, no, ng, gs, nr, rmax, gin, nc, nx = (kn["rules"], kn["tagloops"], kn["originals"], kn["groups"],
                                                kn["gsize"], kn["repeats"], kn["rmax"], kn["groups_in_repeats"],
                                                kn["counter_rules"], kn["expr_rules"])
    members = ng * gs
    plain_total = K - members - nr
    top_n = plain_total - 2 * nr
    nset = max(1, nc // 3) if nc >= 2 else 0
    nadd = nc - nset
    nd = max(0, min(nr // 2, nadd - 1)) if nadd >= 1 else 0
    nadd_free = nadd - nd
    nxc = nx // 3
    nxe = nx - nxc
    kinds = ["tag"] * nt + ["xe"] * nxe + ["xc"] * nxc + ["cadd"] * max(0, nadd_free - 1)
    if top_n + 2 * nr < len(kinds) + nset + nadd_free + nd + 1:
        raise _Fail("level too small for its special rules")
    first = {"t": "r", "k": "cadd", "orig": 0, "ctr": 0, "first": 1} if nadd_free >= 1 else None
    last = None
    body_n = top_n + 2 * nr - (1 if first else 0)
    slots = [{"t": "r", "k": "plain", "orig": 0, "ctr": 0} for _ in range(body_n)]
    spec_kinds = kinds + ["cset"] * nset
    nex = 2 * nr
    free_top = r.shuffle(list(range(nex, len(slots))))
    free_all = r.shuffle(list(range(len(slots))))
    used = set()
    for kd in [k for k in spec_kinds if k in ("xe", "xc", "cset", "cadd")]:
        j = next(x for x in free_top if x not in used)
        used.add(j)
        slots[j]["k"] = kd
    for kd in [k for k in spec_kinds if k not in ("xe", "xc", "cset", "cadd")]:
        j = next(x for x in free_all if x not in used)
        used.add(j)
        slots[j]["k"] = kd
    for sl in slots[:nex]:
        sl["safe"] = 1
    # flags
    cand = [s for s in slots if s["k"] != "tag"]
    allg = [[{"t": "r", "k": "plain", "orig": 0, "ctr": 0} for _ in range(gs)] for _ in range(ng)]
    for g in allg:
        cand += g
    if cand:
        for j in r.shuffle(list(range(len(cand))))[:no]:
            cand[j]["orig"] = 1
        if nc >= 1:
            nctr = max(1, nc // 2)
            for j in r.shuffle(list(range(len(cand))))[:nctr]:
                cand[j]["ctr"] = 1
    # repeats
    repeats = []
    for i in range(nr):
        rc = r.between(max(2, rmax - 2), rmax)
        repeats.append({"t": "p", "r": rc, "cd": i < nd, "extra": [], "groups": []})
    gslots = [{"t": "g", "members": g} for g in allg]
    for i in range(min(gin, ng)):
        repeats[i % nr]["groups"].append(gslots[i])
        for m in gslots[i]["members"]:
            m["safe"] = 1
    top_groups = gslots[min(gin, ng):]
    # distribute plain slots: two extras per repeat, the rest top level
    pos = 0
    for rp in repeats:
        rp["extra"] = slots[pos:pos + 2]
        pos += 2
    top = slots[pos:] + top_groups + repeats
    r.shuffle(top)
    if first:
        top.insert(0, first)

    def plain(u):
        return u["t"] == "r" and u["k"] == "plain" and not u.get("reader") and not u.get("orig")
    i = 0
    while i < len(top):
        u = top[i]
        if (u["t"] == "r" and u["k"] == "cadd") or (u["t"] == "p" and u["cd"]):
            j = i + 1
            if not (j < len(top) and plain(top[j])):
                k = next((x for x in range(j, len(top)) if plain(top[x])), None)
                if k is None:
                    raise _Fail("no unit left to read the counter")
                top.insert(j, top.pop(k))
            rd = top[j]
            rd["reader"] = rd["strict"] = rd["safe"] = 1
            i = j
        i += 1
    # closers: the last three top-level units are readers as well (the very last one is strict)
    ends = [] if nc < 2 else [x for x in range(len(top)) if top[x]["t"] == "r" and top[x]["k"] == "plain"
                              and not top[x].get("orig") and not top[x].get("reader")]
    for x in ends[-3:]:
        top[x]["reader"] = top[x]["strict"] = top[x]["safe"] = 1
    if ends and not (top[-1]["t"] == "r" and top[-1].get("reader")):
        k = next(x for x in range(len(top) - 1, -1, -1) if top[x]["t"] == "r" and top[x].get("reader"))
        top.append(top.pop(k))
    return top


class _Ctx(object):
    def __init__(self, sts, origs, ctrs, compound, rc=None, t=0):
        self.sts, self.origs, self.ctrs, self.compound, self.rc, self.t = sts, origs, ctrs, compound, rc, t


def _ctr_atom(r, ctrs):
    vals = sorted(set(ctrs))
    c = S._pick_threshold(r, ctrs, ">=")
    if c is None:
        c = r.choice(vals[1:]) if len(vals) > 1 else vals[-1] + 1
    return ["ctr", c]


def _cond_for(r, ctx, slot, force):
    if not (force or slot.get("orig") or slot.get("ctr")) and r.chance(1, 4):
        return None
    c = S._make_cond(r, ctx.sts, ctx.compound)
    extra = []
    if slot.get("orig"):
        extra.append(["orig", S._atom(r, ctx.origs)])
    if slot.get("ctr"):
        extra.append(_ctr_atom(r, ctx.ctrs))
    if not extra:
        return c
    parts = extra if r.chance(1, 3) else [c] + extra
    r.shuffle(parts)
    out = parts[0]
    for q in parts[1:]:
        out = [r.choice(["and", "or"]), out, q]
    return out


def _mk_tag(r, ctx):
    tags = [t for s in ctx.sts for t in s["tags"]]
    pool = sorted(set(tags)) or list(S.TAGS)
    t = r.choice(pool)
    k = r.choice(["starts", "ends", "lenge", "lenle", "has", "in", "starts", "in"])
    if k == "starts":
        tc = ["starts", t[:r.between(1, 2)]]
    elif k == "ends":
        tc = ["ends", t[len(t) - r.between(1, 2):]]
    elif k == "lenge":
        tc = ["lenge", r.between(3, 5)]
    elif k == "lenle":
        tc = ["lenle", r.between(3, 4)]
    elif k == "has":
        tc = ["has", r.choice(t)]
    else:
        tc = ["in", sorted(r.sample(pool, min(len(pool), r.between(1, 3))))]
    a = r.choice(["up", "up", "rep", "rep", "app", "app", "rm", "once"])
    if a == "rep":
        ta = ["rep", r.choice(S.TAGS + S.TAGS_EXTRA + ["zz"])]
    elif a == "app":
        ta = ["app", S._short(r)]
    else:
        ta = [a]
    return ["tag", tc, ta, None]


_SAFE = frozenset(["add", "sub", "mul", "addf", "addlen", "addntags", "append", "prefix", "addtag", "togglevip",
                   "upper", "lower", "swap"])


def _mk_rule(r, ctx, slot, force=False):
    kind = slot["k"]
    if kind == "tag":
        return ["r", None, _mk_tag(r, ctx), -1]
    if kind == "xe":
        f, g, h = r.choice(NUMS), r.choice(NUMS), r.choice(NUMS)
        act = ["xe", f, g, r.between(2, 4), h, r.between(2, 5), r.between(1, 20)]
    elif kind == "xc":
        act = ["xc", r.between(2, 4)]
    elif kind == "cadd":
        act = ["cadd", 1 if slot.get("first") else r.choice([1, 1, 2, 3])]
        force = True
    elif kind == "cset":
        act = ["cset", r.choice(NUMS)]
        have = sorted(set(ctx.ctrs))
        low = max(3, len(ctx.ctrs) // 20)
        cs = [c for c in have if c >= 2 and c - 1 in have and sum(1 for x in ctx.ctrs if x >= c) >= low]
        if cs and not slot.get("orig"):
            # a rare condition: few records hold such a counter, so little of what the claims track is overwritten
            ca = ["ctr", r.choice(cs)]
            return ["r", ca if r.chance(1, 3) else ["and", ca, S._atom(r, ctx.sts)], act, -1]
    elif slot.get("reader") and getattr(ctx, "fb", False):
        return ["r", ["ctr", ctx.rc[0]], ["cset", r.choice(NUMS)], -1]
    elif slot.get("reader"):
        f = r.choice(["add", "sub", "append", "prefix", "togglevip"])
        if f in ("add", "sub"):
            act = [f, r.choice(NUMS), r.between(1, 25)]
        elif f == "togglevip":
            act = [f]
        else:
            act = [f, r.choice(S.STRS), S._short(r)]
        c = ctx.rc[ctx.t % len(ctx.rc)] if ctx.rc else None
        cond = ["ctr", c] if c is not None else _ctr_atom(r, ctx.ctrs)
        return ["r", cond, act, -1]
    else:
        act = S._make_action(r, ctx.sts)
        if slot.get("safe"):
            for _ in range(40):
                if act[0] in _SAFE:
                    break
                act = S._make_action(r, ctx.sts)
            else:
                act = ["add", r.choice(NUMS), r.between(1, 25)]
    if kind == "cadd":
        cond = None
        for _ in range(12):
            cond = _cond_for(r, ctx, slot, True)
            frac = sum(1 for a, b, c in zip(ctx.sts, ctx.origs, ctx.ctrs) if _ccond(cond, a, b, c)) / \
                float(len(ctx.sts))
            if 0.15 <= frac <= 0.7:
                break
        return ["r", cond, act, -1]
    return ["r", _cond_for(r, ctx, slot, force), act, -1]


def _mk_group(r, ctx, gslot):
    """Members are drawn one after another against the states where every earlier member is false."""
    ms = gslot["members"]
    out = []
    sts, ors, cs = list(ctx.sts), list(ctx.origs), list(ctx.ctrs)
    for i, m in enumerate(ms):
        last = i == len(ms) - 1
        force = not (last and r.chance(1, 3))
        best = None
        for _ in range(12):
            use = len(sts) >= 12
            c2 = _Ctx(sts if use else ctx.sts, ors if use else ctx.origs, cs if use else ctx.ctrs, ctx.compound)
            rule = _mk_rule(r, c2, m, force)
            if best is None:
                best = rule
            if rule[1] is None:
                best = rule
                break
            frac = sum(1 for a, b, c in zip(c2.sts, c2.origs, c2.ctrs) if _ccond(rule[1], a, b, c)) / \
                float(len(c2.sts))
            if 0.12 <= frac <= 0.7:
                best = rule
                break
        out.append(best)
        if best[1] is not None and len(sts) >= 12:
            keep = [t for t in range(len(sts)) if not _ccond(best[1], sts[t], ors[t], cs[t])]
            if len(keep) >= 12:
                sts, ors, cs = [sts[t] for t in keep], [ors[t] for t in keep], [cs[t] for t in keep]
    return ["g", out, None, -1]


def _mk_repeat(r, ctx, rp, t):
    cap = rp["r"]
    if rp["cd"] and t < 12:
        j = r.between(1, 2)
        mn, mx = min(ctx.ctrs), max(ctx.ctrs)
        c = r.between(mn + 1, max(mn + 1, mx))
        cond = ["not", ["ctr", c]]
        driver = ["r", None, ["cadd", j], -1]
    else:
        f = r.choice(NUMS)
        vals = sorted(s[f] for s in ctx.sts)
        n = len(vals)
        if r.chance(1, 2):
            tv = vals[n * r.between(20, 55) // 100]
            hi = vals[n * 85 // 100]
            d = max(1, (hi - tv) // cap)
            cond = ["cmp", f, ">", tv]
            driver = ["r", None, ["sub", f, d], -1]
        else:
            tv = vals[n * r.between(45, 80) // 100]
            lo = vals[n * 15 // 100]
            d = max(1, (tv - lo) // cap)
            cond = ["cmp", f, "<", tv]
            driver = ["r", None, ["add", f, d], -1]
    body = [driver] + [_mk_rule(r, ctx, s) for s in rp["extra"]] + [_mk_group(r, ctx, g) for g in rp["groups"]]
    r.shuffle(body)
    return ["p", cond, cap, body, None, -1]


def _build(r, ctx, slot, t):
    if slot["t"] == "r":
        return _mk_rule(r, ctx, slot)
    if slot["t"] == "g":
        return _mk_group(r, ctx, slot)
    return _mk_repeat(r, ctx, slot, t)


def _ok_state(rec):
    return abs(rec["qty"]) <= _BIG and abs(rec["price"]) <= _BIG and abs(rec["score"]) <= _BIG


_TAGKINDS = frozenset(["hastag", "ntags", "tag", "addntags", "addtag", "rmtag", "sorttags", "revtags", "keeptags",
                       "deduptags"])
_KEYSET = frozenset(S.KEYS)


def _touch(x, out=None):
    """Fields (and "_c" for the counter) a unit may read or write; an over-approximation."""
    out = set() if out is None else out
    if isinstance(x, list):
        if x and isinstance(x[0], str):
            k = x[0]
            if k in _TAGKINDS:
                out.add("tags")
            elif k in ("vip", "setvip", "togglevip"):
                out.add("vip")
            elif k in ("regionin", "setregion"):
                out.add("region")
            elif k == "xc":
                out.update(("code", "name", "qty"))
            elif k in ("cadd", "cset", "ctr"):
                out.add("_c")
        for y in x:
            _touch(y, out)
    elif isinstance(x, str) and x in _KEYSET:
        out.add(x)
    return out


def _delta(m, mc, main, mainc):
    d = {}
    for f in S.KEYS:
        if m[f] != main[f]:
            d[f] = list(m[f]) if f == "tags" else m[f]
    if mc != mainc:
        d["_c"] = mc
    return d


def _materialize(pre, prec, delta):
    m = S._copy(pre)
    for f, v in delta.items():
        if f != "_c":
            m[f] = list(v) if f == "tags" else v
    return m, delta.get("_c", prec)


def _attempt(level, seed, att):
    kn = knobs(level)
    r = R("tier4", EPOCH, NAME, level, seed).child("try", att)
    n = kn["pool"]
    rp = r.child("pool")
    pool = [S._record(rp) for _ in range(n)]
    cur = [S._copy(x) for x in pool]
    ctrs = [0] * n
    order = r.child("order").shuffle(list(range(n)))
    skel = _skeleton(kn, r.child("skel"))
    prog, claims, need = [], [], {}
    rid = 0
    for ui, slot in enumerate(skel):
        done = False
        win = [order[(ui * 53 + i) % n] for i in range(90)]
        sub = [order[(ui * 31 + i) % n] for i in range(120)]
        strict = ui == len(skel) - 1 or bool(slot.get("strict"))
        rc = None
        fb = False
        if slot.get("strict"):
            # counter thresholds c for which a rule "if the counter is at least c then ..." tells the main run from
            # the mutated run of every claim that so far differs only in the counter
            pend = []
            for cl in claims:
                if all(set(dl) == {"_c"} for _j, dl in cl["wit"]):
                    pend.append([(min(ctrs[j], dl["_c"]), max(ctrs[j], dl["_c"])) for j, dl in cl["wit"]])
            if pend:
                have = set(ctrs)
                top_c = max(hi for iv in pend for _lo, hi in iv) + 1
                cover = []
                for c in range(1, top_c + 1):
                    if c in have and c - 1 in have:
                        nsat = sum(1 for iv in pend if any(lo < c <= hi for lo, hi in iv))
                        cover.append((-nsat, c))
                cover.sort()
                if cover and -cover[0][0] == len(pend):
                    rc = [c for ns, c in cover if -ns == len(pend)]
                elif ui == len(skel) - 1 or not cover:
                    # no single threshold tells every claim apart: read the counter into a field instead
                    rc = [min(max(hi for _lo, hi in iv) for iv in pend)]
                    fb = True
                else:
                    best = -cover[0][0]
                    rc = [c for ns, c in cover if -ns == best]
                    strict = False
        for t in range(_TRIES_UNIT):
            rr = r.child("u", ui, t)
            ctx = _Ctx([cur[j] for j in win], [pool[j] for j in win], [ctrs[j] for j in win], kn["compound"], rc, t)
            ctx.fb = fb
            try:
                unit = _build(rr, ctx, slot, t)
            except (IndexError, ValueError):
                continue
            _number([unit], rid)
            req = _required([unit])
            units = [unit]
            # stage A: a sample of the pool
            seen = set()
            good = True
            for j in sub:
                s = S._copy(cur[j])
                ev = set()
                _run_items(units, s, pool[j], ctrs[j], ev)
                seen |= ev
                if not _ok_state(s):
                    good = False
                    break
            if not good or any(k not in seen for k in req):
                continue
            # earlier claims keep a live witness (the main run is made on demand)
            tch = _touch(unit)
            mem = {}

            def main_after(j):
                v = mem.get(j)
                if v is None:
                    s = S._copy(cur[j])
                    c2 = _run_items(units, s, pool[j], ctrs[j], None)
                    v = mem[j] = (s, c2)
                return v
            upd = []
            for cl in claims:
                keep = []
                for (j, dl) in cl["wit"]:
                    if not (tch & dl.keys()):
                        if not strict or any(f != "_c" for f in dl):
                            keep.append((j, dl))
                        continue
                    m, mc = _materialize(cur[j], ctrs[j], dl)
                    c2 = _run_items(units, m, pool[j], mc, None)
                    ms, mcs = main_after(j)
                    d2 = _delta(m, c2, ms, mcs)
                    if d2 and (not strict or any(f != "_c" for f in d2)):
                        keep.append((j, d2))
                if not keep:
                    good = False
                    break
                upd.append(keep)
            if not good:
                continue
            # stage B: the whole pool
            new_cur, new_ctr, evpos = [], [], {}
            for j in range(n):
                s = S._copy(cur[j])
                ev = set()
                c2 = _run_items(units, s, pool[j], ctrs[j], ev)
                if not _ok_state(s):
                    good = False
                    break
                new_cur.append(s)
                new_ctr.append(c2)
                for k in ev:
                    lst = evpos.setdefault(k, [])
                    if len(lst) < 4:
                        lst.append(j)
            if not good or any(k not in evpos for k in req):
                continue
            # new claims
            newcl = []
            for cls, label, repl in _unit_variants(unit):
                wit = []
                for j in order:
                    m = S._copy(cur[j])
                    c2 = _run_items(repl, m, pool[j], ctrs[j], None)
                    d2 = _delta(m, c2, new_cur[j], new_ctr[j])
                    if d2:
                        wit.append((j, d2))
                        if len(wit) >= _WIT:
                            break
                if len(wit) < (1 if unit[0] == "p" else _WIT_MIN):
                    good = False
                    break
                newcl.append({"cls": cls, "label": label, "ui": ui, "repl": repl, "wit": wit})
            if not good:
                continue
            for cl, keep in zip(claims, upd):
                cl["wit"] = keep
            claims.extend(newcl)
            for k, lst in evpos.items():
                need[k] = lst
            cur, ctrs = new_cur, new_ctr
            prog.append(unit)
            rid += _count_rules([unit])
            done = True
            break
        if not done:
            raise _Fail("unit %d (%s) not placeable" % (ui, slot.get("k", slot["t"])))
    if _count_rules(prog) != kn["rules"]:
        raise _Fail("rule count")
    # final claims: the returned record itself must still differ
    items = []
    for k, lst in need.items():
        items.append(set(lst))
    for cl in claims:
        ok = [j for (j, dl) in cl["wit"] if any(f != "_c" for f in dl)]
        if not ok:
            raise _Fail("claim %s lost its witness (counter only)" % cl["label"])
        items.append(set(ok))
    chosen = _cover(items)
    if len(chosen) > kn["tests"]:
        raise _Fail("cover needs %d tests" % len(chosen))
    rest = [j for j in r.child("fill").shuffle(list(range(n))) if j not in chosen]
    pick = list(chosen) + rest[:kn["tests"] - len(chosen)]
    pick = r.child("shuf").shuffle(pick)
    tests = [S._copy(pool[j]) for j in pick]
    expect = [S._copy(cur[j]) for j in pick]
    return prog, tests, expect, claims


def _cover(items):
    """Greedy set cover: pool indices hitting every item (a set of acceptable indices)."""
    by = {}
    for i, it in enumerate(items):
        for j in it:
            by.setdefault(j, set()).add(i)
    left = set(range(len(items)))
    chosen = []
    while left:
        best, bj = -1, None
        for j in sorted(by):
            c = len(by[j] & left)
            if c > best:
                best, bj = c, j
        chosen.append(bj)
        left -= by[bj]
    return chosen


_WRONG_ORDER = ["gall", "dowhile", "inplace", "orig", "ctr", "thr", "cap", "drop"]


def _build_instance(level, seed):
    last = None
    for att in range(_ATTEMPTS):
        try:
            prog, tests, expect, claims = _attempt(level, seed, att)
        except _Fail as e:
            last = e
            continue
        r = R("tier4", EPOCH, NAME, level, seed).child("wrong")
        wrongs = []
        for cls in _WRONG_ORDER:
            cl = [c for c in claims if c["cls"] == cls]
            if cl:
                c = r.choice(cl)
                wrongs.append([c["label"], c["ui"], c["repl"]])
        return prog, tests, expect, wrongs, att, len(claims)
    raise RuntimeError("spec2 L%s s%s: no attempt succeeded (%s)" % (level, seed, last))


# ---------------------------------------------------------------- prompt
_EXAMPLE = S._EXAMPLE

_NEW_RULES_LINE = ("- The rules are applied in the order given, one after another, except where a group or a repeat "
                   "(below) says otherwise. Each rule sees the values left by the rules before it.")

_EXTRA = """
The counter, original values and expressions:
- The counter is one integer. It is 0 when `transform` is called, is kept across all rules and all repeat rounds of that one call, is not part of the record and is not returned. A new call starts again from 0.
- `add j to the counter`: the counter becomes the counter plus j. `set F to the counter`: F becomes the current value of the counter. `the counter is at least c` (a condition): the counter >= c.
- Inside a condition, `the original F` (likewise `the original S`, `the length of the original S`, `the original tags`, `the number of the original tags`, `the original vip`, `the original region`) means the value that field had when `transform` was called, before any rule ran. The rest of the condition is read as usual with that value.
- `set F to G * a + H // b - c` (F, G, H are int fields, G and H may be F itself; a, b, c are integers): first G * a is computed, then H // b (floor division as above, rounding toward negative infinity), the two are added and c is subtracted; every field is read BEFORE F changes; then F becomes the result.
- `set code to the first c characters of name followed by the last digit of qty`: code becomes the first c characters of name (spaces count as characters; all of name if it is shorter) followed by one decimal digit character, the last digit of qty, which is abs(qty) modulo 10.

Tag loops:
- `For each tag, in order: if TC, TA.` is a rule of its own. It builds a NEW list, empty at the start, from the list tags as it is when the rule starts, reading that list from its first tag to its last. For each tag t: if TC is true for t, TA is applied to t; otherwise t is appended to the new list unchanged. After the last tag the new list becomes tags.
- TC is one of: `the tag starts with "x"`, `the tag ends with "x"`, `the tag has at least n characters`, `the tag has at most n characters`, `the tag contains the letter "x"`, `the tag is one of ["x", "y"]` (case-sensitive; "contains the letter" means the character occurs in the tag).
- TA is one of: `uppercase it` (the upper-cased t is appended), `replace it by "w"` (the string "w" is appended instead of t), `remove it` (nothing is appended), `append "s" to it` (t followed by "s" is appended), `keep it once` (t is appended only if the new list does not yet contain an equal tag at that moment; otherwise nothing is appended).

Groups and repeats:
- A line `Rules a to b form a group: only the first rule of the group whose condition is true is applied.` stands once, right before rule a. The rules a to b are looked at in order; the first one whose condition is true for the current values (a rule written with "always" counts as true) is applied; no other rule of the group is applied. If no condition is true, nothing happens. Only the rule that is applied changes the values; later members are not applied even if their conditions are true.
- A line `Repeat rules a to b, in order, while C, at most r rounds.` stands once, right before rule a. Rules a to b are applied ONLY by the repeat, at the position of rule a (the rules after rule b come next), and not again afterwards. One round applies rules a to b in order. Before each round the condition C is checked on the current values and the current counter; if it is false the repeat ends (so it may run 0 rounds). The repeat also ends after r rounds even if C is still true. A group may stand inside the rules of a repeat, and then it is applied inside every round; a repeat never stands inside a group or inside another repeat.

The rules:
"""


def _preamble():
    lines = S._PREAMBLE.replace("{EXAMPLE}", _EXAMPLE).split("\n")
    keep = []
    for ln in lines:
        if ln.startswith("- `skip the next rule`") or ln.startswith("- `stop`"):
            continue
        if ln.startswith("- The rules are applied one after another"):
            ln = _NEW_RULES_LINE
        keep.append(ln)
    text = "\n".join(keep)
    head, sep, _tail = text.rpartition("\nThe rules:\n")
    assert sep
    return head + "\n" + _EXTRA


def _render(prog):
    lines = [_preamble().rstrip("\n")]
    lines.append("")
    lines.extend(_lines(prog, []))
    lines.append("")
    lines.append("Finish with one ```python code block that defines `transform(rec)` (standard library only; helper "
                 "functions are fine). The grader runs only the last ```python block in your reply.")
    return "\n".join(lines) + "\n"


def generate(level, seed):
    prog, tests, expect, wrongs, att, nclaims = _build_instance(level, seed)
    prompt = _render(prog)
    key = {"prog": prog, "tests": tests, "expect": expect, "wrong": wrongs}
    kn = knobs(level)
    meta = dict(kn, chars=len(prompt), hidden_tests=len(tests), attempt=att, claims=nclaims,
                work=work(key), groups_built=sum(1 for u in prog if u[0] == "g") + sum(
                    1 for u in prog if u[0] == "p" for b in u[3] if b[0] == "g"))
    return {"prompt": prompt, "key": key, "meta": meta}


def work(key):
    """Worst-case rule evaluations of one call: every rule once, a repeat body r times."""
    def w(items, mult):
        n = 0
        for it in items:
            if it[0] == "r":
                n += mult
            elif it[0] == "g":
                n += mult * len(it[1])
            else:
                n += w(it[3], mult * it[2])
        return n
    return int(w(key["prog"], 1))


# ---------------------------------------------------------------- checking
def check(key, answer):
    """(ok, reason): exact, as SPEC (the expected records are the key's own)."""
    return S.check(key, answer)


def _split(kind, q, extra=None):
    d = {"sub": [], "parsed": [], "wrong_kind": kind, "num": [], "diag": {"field_share": {}}}
    if extra:
        d["diag"].update(extra)
    return d


def score(key, answer):
    """(right, Q, dict): right = hidden tests whose returned dict equals the expected one exactly. Never raises."""
    tests = key["tests"]
    q = len(tests)
    try:
        if not isinstance(answer, str) or not answer.strip():
            return 0, q, _split("unreadable", q)
        if "transform" not in answer:   # EXPANSION-SPEC 5 "Grader": no `transform` is a code-error
            return 0, q, _split("code-error", q)
        res, why = S._run_child(answer, tests)
        if res is None:
            return 0, q, _split("code-timeout" if "timed out" in why else "code-error", q)
        if res.get("status") != "ok" or not isinstance(res.get("outs"), list) or len(res["outs"]) != q:
            return 0, q, _split("code-error", q)
        right, raised = 0, 0
        share = dict((f, 0) for f in S.KEYS)
        for got, exp in zip(res["outs"], key["expect"]):
            e = S._enc(exp)
            if got == e:
                right += 1
            if isinstance(got, list) and got and got[0] == "E":
                raised += 1
            if isinstance(got, list) and len(got) == 2 and got[0] == "d" and isinstance(got[1], list):
                gm = {}
                for item in got[1]:
                    if isinstance(item, list) and len(item) == 2 and isinstance(item[0], list) and len(item[0]) == 2:
                        gm[item[0][1]] = item[1]
                for f in S.KEYS:
                    if gm.get(f) == S._enc(exp[f]):
                        share[f] += 1
        kind = None
        if right == 0:
            kind = "code-error" if raised == q else "wrong-output"
        d = _split(kind, q, {"field_share": dict((f, round(share[f] / float(q), 4)) for f in S.KEYS)})
        return right, q, d
    except Exception:
        return 0, q, _split("code-error", q)


def _mutated(key, ui, repl):
    prog = json.loads(json.dumps(key["prog"]))
    return prog[:ui] + json.loads(json.dumps(repl)) + prog[ui + 1:]


def reference(key):
    return emit(key["prog"])


def wrong(key):
    return [(lab, emit(_mutated(key, ui, repl))) for lab, ui, repl in key["wrong"]]


# ---------------------------------------------------------------- selfcheck
def _compiled(src):
    ns = {}
    exec(compile(src, "<emitted>", "exec"), ns)
    return ns["transform"]


def _robustness(key):
    fails = []
    good = reference(key)
    cases = [
        ("raises", "def transform(rec):\n    raise ValueError('x')\n", False),
        ("prints", good.replace("def transform(rec):\n", "def transform(rec):\n    print('ANSWER: 1')\n"), True),
        ("no transform", "def transfrom(rec):\n    return rec\n", False),
        ("syntax error", "def transform(rec)\n    return rec\n", False),
        ("vip as int", good.replace("    return r\n", "    r['vip'] = int(r['vip'])\n    return r\n"), False),
        ("tags as tuple", good.replace("    return r\n", "    r['tags'] = tuple(r['tags'])\n    return r\n"), False),
        ("not a string", None, False),
    ]
    for label, code, want in cases:
        ok, detail = check(key, code)
        if ok != want:
            fails.append("robustness: %s answer %s (%s)" % (label, "accepted" if ok else "rejected", detail))
    res, why = S._run_child("def transform(rec):\n    while True:\n        pass\n", key["tests"][:2], timeout=2)
    if res is not None or "timed out" not in why:
        fails.append("robustness: a looping answer was not stopped")
    right, q, d = score(key, good)
    if right != q or d["wrong_kind"] is not None:
        fails.append("score: reference not full marks")
    right, q, d = score(key, "def transform(rec):\n    raise ValueError('x')\n")
    if right != 0 or d["wrong_kind"] != "code-error":
        fails.append("score: raising answer not code-error")
    right, q, d = score(key, None)
    if right != 0 or d["wrong_kind"] != "unreadable":
        fails.append("score: missing answer not unreadable")
    return fails


def _verify_claims(key, tag, limit):
    fails = []
    prog, tests = key["prog"], key["tests"]
    exp = [S._enc(e) for e in key["expect"]]
    ms = _all_mutants(prog)
    if limit is not None and len(ms) > limit:
        step = len(ms) // limit
        ms = ms[::step][:limit]
    for cls, label, ui, repl in ms:
        fn = _compiled(emit(prog[:ui] + repl + prog[ui + 1:]))
        if not any(S._enc(fn(S._copy(x))) != e for x, e in zip(tests, exp)):
            fails.append(tag + ": claim without effect on the hidden tests (%s)" % label)
    return fails


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    fails = []
    robust_done = False
    for level in levels:
        for seed in seeds:
            tag = "%s L%s s%s" % (NAME, level, seed)
            try:
                a = generate(level, seed)
                b = generate(level, seed)
            except Exception as e:
                fails.append(tag + ": generate failed (%s: %s)" % (type(e).__name__, e))
                continue
            if a != b:
                fails.append(tag + ": not deterministic")
            key = json.loads(json.dumps(a["key"]))
            if key != a["key"]:
                fails.append(tag + ": key changes in a JSON round trip")
            prog, tests, prompt = key["prog"], key["tests"], a["prompt"]
            kn = knobs(level)
            if _count_rules(prog) != kn["rules"]:
                fails.append(tag + ": wrong number of rules")
            if len(tests) != kn["tests"]:
                fails.append(tag + ": %d hidden tests (want %d)" % (len(tests), kn["tests"]))
            # table counts
            ls = _lines(prog, [])
            n_tag = sum(1 for ln in ls if "For each tag" in ln)
            n_grp = sum(1 for ln in ls if " form a group" in ln)
            n_rep = sum(1 for ln in ls if ln.startswith("Repeat rules"))
            n_orig = sum(1 for ln in ls if "the original" in ln and ln.startswith("Rule"))
            if n_tag != kn["tagloops"] or n_grp != kn["groups"] or n_rep != kn["repeats"]:
                fails.append(tag + ": structure counts differ from the table (%d/%d/%d)" % (n_tag, n_grp, n_rep))
            if n_orig < kn["originals"]:
                fails.append(tag + ": fewer original references than the table")
            # two-way: interpreter against exec() of the emitted source
            fn = _compiled(reference(key))
            extra = R("tier4", EPOCH, NAME, level, seed).child("selfcheck-random")
            recs = list(tests) + [S._record(extra) for _ in range(2000)]
            for j, x in enumerate(recs):
                if S._enc(run_prog(prog, x)) != S._enc(fn(S._copy(x))):
                    fails.append(tag + ": interpreter and emitted source disagree on record %d" % j)
                    break
            if any(S._enc(run_prog(prog, x)) != S._enc(e) for x, e in zip(tests, key["expect"])):
                fails.append(tag + ": stored expectations differ from the interpreter")
            # events on the hidden tests
            seen = set()
            for x in tests:
                ev = set()
                run_prog(prog, x, ev)
                seen |= ev
            miss = [k for k in _required(prog) if k not in seen]
            if miss:
                fails.append(tag + ": %d coverage events missing on the hidden tests (first %r)" % (len(miss),
                                                                                                   miss[0]))
            fails.extend(_verify_claims(key, tag, None if level <= 6 else 40))
            ok, detail = check(key, reference(key))
            if not ok:
                fails.append(tag + ": reference rejected (%s)" % detail)
            right, q, _d = score(key, reference(key))
            if right != q:
                fails.append(tag + ": reference scores %d of %d" % (right, q))
            ws = wrong(key)
            if len(ws) < 2:
                fails.append(tag + ": fewer than 2 wrong answers")
            for lab, ans in ws:
                if check(key, ans)[0]:
                    fails.append(tag + ": wrong answer accepted (%s)" % lab)
                rr, qq, _d = score(key, ans)
                if not 0 <= rr < qq:
                    fails.append(tag + ": wrong answer scores %d of %d (%s)" % (rr, qq, lab))
            if reference(key) in prompt:
                fails.append(tag + ": the answer occurs in the prompt")
            try:
                prompt.encode("ascii")
            except UnicodeEncodeError:
                fails.append(tag + ": prompt is not ASCII")
            if any(ln != ln.rstrip() for ln in prompt.split("\n")):
                fails.append(tag + ": trailing spaces in the prompt")
            if not robust_done:
                robust_done = True
                fails.extend(tag + ": " + f for f in _robustness(key))
    return fails


def export_prompts(outdir, levels=range(1, 17), seeds=(1, 2, 3)):
    """Write the full prompt (header included, as `ladder.py show`) of every family level and seed to outdir."""
    import ladder
    os.makedirs(outdir, exist_ok=True)
    for lv in levels:
        for sd in seeds:
            text = ladder.HEADER + generate(lv, sd)["prompt"].rstrip("\n") + "\n"
            with open(os.path.join(outdir, "spec2-L%02d-s%d.txt" % (lv, sd)), "w", encoding="utf-8") as f:
                f.write(text)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "export":
        export_prompts(sys.argv[2])
        print("exported to %s" % sys.argv[2])
        raise SystemExit(0)
    lv = tuple(range(1, 5))
    sd = (1, 2)
    if len(sys.argv) > 1 and sys.argv[1] == "full":
        lv, sd = tuple(range(1, 17)), (1, 2, 3)
    f = selfcheck(lv, sd)
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
