"""Per-worker accounts."""
from decimal import Decimal

from . import money


def new_account(name, template=None):
    acc = {"seconds": 0, "pay": Decimal(0), "flags": []}
    if template:
        acc.update(template)
        acc["flags"] = list(acc["flags"])
    acc["name"] = name
    acc["days"] = set()
    return acc


def add(acc, seconds, pay, day, kind, overtime_seconds):
    acc["seconds"] += seconds
    acc["pay"] += pay
    acc["days"].add(day)
    if overtime_seconds and "overtime" not in acc["flags"]:
        acc["flags"].append("overtime")
    if kind == "night" and "night" not in acc["flags"]:
        acc["flags"].append("night")


def as_result(acc):
    return {"hours": money.fmt(money.D(acc["seconds"]) / 3600), "pay": money.fmt(acc["pay"]),
            "days": sorted(acc["days"]), "flags": sorted(acc["flags"])}
