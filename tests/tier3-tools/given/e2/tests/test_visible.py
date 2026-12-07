import unittest

from paykit import format_report, local_day, payroll

CONFIG = {"base_rate": "18.40", "multipliers": {"regular": "1", "night": "1.25", "weekend": "1.5", "holiday": "2"},
          "site_offset": "+01:00", "overtime_after": 40, "overtime_multiplier": "1.5"}

SHIFTS = [
    {"worker": "Ana Ruiz", "start": "2026-03-02T08:00:00+01:00", "end": "2026-03-02T16:00:00+01:00", "kind": "regular"},
    {"worker": "Ben Okafor", "start": "2026-03-02T22:00:00+01:00", "end": "2026-03-03T06:00:00+01:00", "kind": "night"},
    {"worker": "ana ruiz", "start": "2026-03-07T09:00:00+01:00", "end": "2026-03-07T13:30:00+01:00", "kind": "weekend"},
]


class VisibleTests(unittest.TestCase):
    def test_local_day(self):
        self.assertEqual(local_day("2026-03-02T22:00:00+01:00", "+01:00"), "2026-03-02")

    def test_report_layout(self):
        expected = "\n".join([
            "ana ruiz               12.50    271.40",
            "ben okafor              8.00    184.00",
        ])
        self.assertEqual(format_report(payroll(SHIFTS, CONFIG)), expected)


if __name__ == "__main__":
    unittest.main()
