"""Per-worker accounts."""
from decimal import Decimal
from fractions import Fraction

from . import money


def new_account(name):
    return {"name": name, "seconds": 0, "pay": Decimal(0), "days": set(), "flags": []}


def add(acc, seconds, pay, day, kind, overtime_seconds):
    acc["seconds"] += seconds
    acc["pay"] += pay
    acc["days"].add(day)
    if overtime_seconds and "overtime" not in acc["flags"]:
        acc["flags"].append("overtime")
    if kind == "night" and "night" not in acc["flags"]:
        acc["flags"].append("night")


def as_result(acc):
    return {"hours": money.fmt(Fraction(acc["seconds"], 3600)), "pay": money.fmt(acc["pay"]),
            "days": sorted(acc["days"]), "flags": sorted(acc["flags"])}
