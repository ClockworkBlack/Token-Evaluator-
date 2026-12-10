import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paykit import payroll, local_day, shift_pay, rank_earners, format_report  # noqa: E402
from paykit.names import normalize_name  # noqa: E402

CFG = {"base_rate": "18.40", "multipliers": {"regular": "1", "night": "1.25", "weekend": "1.5", "holiday": "2"},
       "site_offset": "+01:00", "overtime_after": 40, "overtime_multiplier": "1.5"}


def show(label, value):
    print(label, repr(value))


show("name", normalize_name("  Ana \tRUIZ \n  "))
show("name nfc", normalize_name("Café") == normalize_name("Café"))
show("name casefold", normalize_name("Straße"))
show("local_day", local_day("2026-03-01T23:30:00-05:00", "+01:00"))
show("local_day2", local_day("2026-03-02T00:30:00+01:00", "-05:00"))
show("shift_pay", shift_pay({"worker": "x", "start": "2026-03-02T08:00:00+01:00",
                             "end": "2026-03-02T09:00:00+01:00", "kind": "regular"},
                            dict(CFG, base_rate="2.675", multipliers=dict(CFG["multipliers"]))))
show("shift_pay night", shift_pay({"worker": "x", "start": "2026-03-02T08:00:00+01:00",
                                   "end": "2026-03-02T10:00:00+01:00", "kind": "night"}, CFG, 3600))
long_shift = [{"worker": "Ann", "start": "2026-03-01T22:00:00+01:00", "end": "2026-03-03T06:00:00+01:00",
               "kind": "night"}]
show("payroll long", payroll(long_shift, CFG))
ties = [
    {"worker": "Zed", "start": "2026-03-02T08:00:00+01:00", "end": "2026-03-02T09:00:00+01:00", "kind": "regular"},
    {"worker": "Amy", "start": "2026-03-02T08:00:00+01:00", "end": "2026-03-02T09:00:00+01:00", "kind": "regular"},
    {"worker": "Bob", "start": "2026-03-02T08:00:00+01:00", "end": "2026-03-02T09:30:00+01:00", "kind": "regular"},
]
res = payroll(ties, CFG)
show("ties", res)
show("rank", rank_earners(res))
show("rank n0", rank_earners(res, 0))
show("report", format_report(res))
try:
    payroll([{"worker": "a", "start": "2026-03-02T08:00:00+01:00", "end": "2026-03-02T10:00:00+01:00",
              "kind": "regular"}, {"worker": "A ", "start": "2026-03-02T09:00:00+01:00",
                                   "end": "2026-03-02T11:00:00+01:00", "kind": "regular"}], CFG)
    print("overlap NOT detected")
except ValueError as e:
    print("overlap ok", e)
touch = [{"worker": "a", "start": "2026-03-02T08:00:00+01:00", "end": "2026-03-02T10:00:00+01:00", "kind": "regular"},
         {"worker": "a", "start": "2026-03-02T10:00:00+01:00", "end": "2026-03-02T11:00:00+01:00", "kind": "regular"}]
show("touch", payroll(touch, CFG)["a"])
nested = [{"worker": "a", "start": "2026-03-02T08:00:00+01:00", "end": "2026-03-02T20:00:00+01:00", "kind": "regular"},
          {"worker": "a", "start": "2026-03-02T09:00:00+01:00", "end": "2026-03-02T10:00:00+01:00", "kind": "regular"},
          {"worker": "a", "start": "2026-03-02T19:30:00+01:00", "end": "2026-03-02T21:00:00+01:00", "kind": "regular"}]
try:
    payroll(nested, CFG)
    print("nested overlap NOT detected")
except ValueError as e:
    print("nested overlap ok")
