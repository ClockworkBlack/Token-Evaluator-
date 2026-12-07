import unittest
from datetime import datetime

import report


def at(text):
    return datetime.fromisoformat(text)


class WindowTest(unittest.TestCase):
    def test_event_at_the_end_is_outside(self):
        events = [
            {"user": "alice", "ts": "2027-03-14T10:00:00+00:00", "status": "FAILED"},
            {"user": "bob", "ts": "2027-03-14T11:00:00+00:00", "status": "FAILED"},
            {"user": "carol", "ts": "2027-03-14T10:30:00+00:00", "status": "OK"},
        ]
        start = at("2027-03-14T09:00:00+00:00")
        end = at("2027-03-14T11:00:00+00:00")
        self.assertEqual(report.failed_users(events, start, end), ["alice"])


if __name__ == "__main__":
    unittest.main()
