# failed-login window package

Events are dicts `{"user": str, "ts": str, "status": str}`. `ts` is an ISO 8601 timestamp that
carries a numeric UTC offset, for example `2027-03-14T09:30:00+05:30` or `2027-03-14T09:30:00+00:00`;
a `ts` with no offset, such as `2027-03-14T09:30:00`, means UTC. `status` is compared exactly: only the
text `FAILED` is a failure. All window bounds and datetime arguments are aware datetimes. No function
changes its arguments. Modules are flat files that import each other by name (`import parse`).

## parse.py
- `parse_ts(s)`: an aware datetime in UTC for the instant `s` names. Its `utcoffset()` equals
  `timedelta(0)`, and `parse_ts("2027-03-14T09:30:00+05:30")` is 04:00 on the same day in UTC.
- `parse_line(line)`: parse `user,ts,status` into an event dict. Each field is stripped of surrounding
  spaces. A line that does not have exactly three fields, or that has a field that is empty after
  stripping, raises ValueError.
- `parse_lines(text)`: the events of a multi-line text; blank lines and lines whose first non-space
  character is `#` are skipped.

## window.py
- `in_window(t, start, end)`: half-open, `start <= t < end`.
- `day_window(day)`: for a date string `YYYY-MM-DD`, the pair `(start, end)` of aware UTC datetimes at
  00:00 of that day and 00:00 of the next day.
- `overlaps(a_start, a_end, b_start, b_end)`: True when the two half-open windows share an instant.
  A window whose start is not before its end is empty and overlaps nothing.
- `merge(windows)`: `windows` is a list of `(start, end)` pairs in any order. Returns the shortest list
  of disjoint non-empty windows that covers the same instants, sorted by start. Windows that overlap
  or touch (one's end equals the other's start) become one window. Empty windows are dropped.
- `bucket(t, size_minutes)`: the aware UTC start of the bucket that holds `t`. Buckets are
  `size_minutes` long and are counted from 00:00 of `t`'s UTC day (so the last bucket of a day may be
  shorter); `t` may have any offset. `size_minutes` must be an int from 1 to 1440, otherwise ValueError.

## report.py
- `failed_users(events, start, end)`: the sorted list of distinct users with at least one FAILED event
  in the window. Names are sorted in plain code-point order (Python's default string sort), so `"Zed"`
  comes before `"alice"`. Each call is independent of every earlier call.
- `failure_counts(events, start, end)`: a dict of user to the number of FAILED events in the window.
- `top_users(events, start, end, n=3)`: the `n` users with the most FAILED events in the window, most
  first; users with equal counts are ordered by name in plain code-point order.
- `failed_on_day(events, day)`: `failed_users` for the UTC day `day` (`YYYY-MM-DD`).
- `bursts(events, gap_minutes)`: a dict of user to the number of bursts of FAILED events. The events
  may be in any order. Take a user's FAILED events in time order: the first starts a burst, and each
  later one continues the burst when it is at most `gap_minutes` after the user's previous FAILED
  event (exactly `gap_minutes` continues it), otherwise it starts a new burst. Users with no FAILED event are absent.
