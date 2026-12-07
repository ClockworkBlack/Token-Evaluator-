"""Reviewer probes for grader mechanics described in DESIGN.md section 1 (A replacements) and A2's TZ trap."""
import os, sys, time, types, tempfile, textwrap, importlib, datetime as dt

# --- 1. TZ: does the A2 '.astimezone()' variant fail here, with and without the tz database?
def offs(tz):
    os.environ["TZ"] = tz; time.tzset()
    d = dt.datetime.fromisoformat("2027-03-14T09:12:44+05:30").astimezone()
    return d.utcoffset()
print("tzdata present:", os.path.exists("/usr/share/zoneinfo/America/New_York"))
for tz in ("America/New_York", "Not/A_Zone", "EST5EDT,M3.2.0,M11.1.0", "XXX5"):
    print("  TZ=%-24s .astimezone() offset %s" % (tz, offs(tz)))
print("  utcoffset()==0 is", dt.timedelta(0) == 0, "(must compare with timedelta(0))")

# --- 2. name parsing with a dunder method
for nm in ("a1__tax__line_tax", "a3__store__Store__snapshot", "a3__txn__Transaction____exit__"):
    print("  split('__')      ", nm, "->", nm.split("__"))
    print("  split('__', 3)   ", nm, "->", nm.split("__", 3))

# --- 3. 'from tax import line_tax' keeps the old function after tax.line_tax is replaced
d = tempfile.mkdtemp(); sys.path.insert(0, d)
open(os.path.join(d, "taxq.py"), "w").write("def line_tax(c, r):\n    return round(c * r / 100)\n")
open(os.path.join(d, "invq.py"), "w").write("from taxq import line_tax\nimport taxq\n\ndef total_a(c, r):\n    return c + line_tax(c, r)\n\ndef total_b(c, r):\n    return c + taxq.line_tax(c, r)\n")
import taxq, invq
def fixed(c, r):
    q, rem = divmod(abs(c * r), 100); v = q + (1 if rem * 2 >= 100 else 0)
    return v if c * r >= 0 else -v
new = types.FunctionType(fixed.__code__, taxq.__dict__, "line_tax", fixed.__defaults__, fixed.__closure__)
taxq.line_tax = new
print("  after patching taxq.line_tax: total via 'from' import =", invq.total_a(250, 1), "| via module attribute =", invq.total_b(250, 1), "(correct 253)")

# --- 4. name mangling: a replacement method written outside the class cannot see self.__x
class T:
    def __init__(self): self.__snap = 1
def repl(self): return self.__snap
T.get = types.FunctionType(repl.__code__, globals(), "get")
try:
    T().get(); print("  mangled attribute reachable")
except AttributeError as e:
    print("  mangled attribute NOT reachable from a replacement:", e)

# --- 5. Python-version-dependent fixes a model may write for A2
try:
    print("  fromisoformat('...Z') on", sys.version.split()[0], "->", dt.datetime.fromisoformat("2027-03-14T09:12:44Z"))
except ValueError as e:
    print("  fromisoformat('...Z') fails:", e)
print("  datetime.UTC exists:", hasattr(dt, "UTC"))
# --- 6. JSON float vs int equality (E1 exact compare)
import json
print("  json 123450.0 == 123450:", json.loads('{"North": 123450.0}') == {"North": 123450}, "| True == 1:", {"orders": True} == {"orders": 1})
