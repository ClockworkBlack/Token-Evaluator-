#!/usr/bin/env python3
"""Offline test: the window a task fills first is the one whose point buys the fewest dollars."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tbr  # noqa: E402

bad = 0


def check(name, cond):
    global bad
    if not cond:
        bad += 1
        print("FAIL:", name)


# Pro, measured 7 Dec 2026: one 5-hour point bought far fewer dollars than one weekly point
pro = {"seven_day": {"usd_per_point_low": 18.1}, "five_hour": {"usd_per_point_low": 3.0}}
check("5-hour binds when its point is cheaper", tbr.binding_window(pro) == "five_hour")
check("weekly binds when its point is cheaper", tbr.binding_window({"seven_day": {"usd_per_point_low": 2.0},
                                                                   "five_hour": {"usd_per_point_low": 3.0}}) == "seven_day")
check("one window is that window", tbr.binding_window({"seven_day": {"usd_per_point_low": 9.5}}) == "seven_day")
check("no calibration gives None", tbr.binding_window({}) is None and tbr.binding_window(None) is None)
check("a bad entry is skipped", tbr.binding_window({"x": {}, "seven_day": {"usd_per_point_low": 5}}) == "seven_day")
print("windows: %s" % ("OK" if not bad else "%d FAILED" % bad))
sys.exit(1 if bad else 0)
