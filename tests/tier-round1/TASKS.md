# Six tasks

Write ONE file named `answers.py` in the folder you were given. It must define the three functions for B1-B3 and a dict `ANSWERS` for C1-C3. Use exactly one tool call (the Write). Do not run code, do not use any other tool, and do not read any other file: reason everything out yourself.

## B1. compare_semver(a: str, b: str) -> int

Return -1, 0 or 1 according to Semantic Versioning 2.0.0 precedence. Inputs are valid SemVer strings and may carry pre-release and build-metadata parts.

## B2. parse_duration(text: str) -> int

Convert a duration string to whole seconds.

- Format: an optional leading "-", then one or more parts. Each part is a number followed by a unit. Units: w (week), d (day), h, m, s. Lower case only.
- Units must appear in strictly descending order (w, d, h, m, s), each at most once.
- Numbers are ASCII digits with no leading zeros ("0" itself is allowed). Only the last part may have a fraction, written digits "." digits, e.g. "1.5h". "1." and ".5" are invalid.
- No whitespace or any other character anywhere in the string.
- Result: the total in seconds, rounded to the nearest integer with halves rounded away from zero. A leading "-" negates the total.
- Anything else raises ValueError.

## B3. merge_intervals(intervals)

This implementation is wrong. A test shows that `merge_intervals([[1, 2], [2, 3]])` returns `[[1, 2], [2, 3]]` where `[[1, 3]]` is expected. Provide a corrected function that meets its docstring.

```python
def merge_intervals(intervals):
    """Merge closed intervals given as [start, end] lists (start <= end).
    Intervals that overlap or share an endpoint are merged. Returns a new
    list of new [start, end] lists sorted by start. The input list and its
    inner lists are not modified. An empty input returns []."""
    intervals.sort()
    out = [intervals[0]]
    for s, e in intervals[1:]:
        if s < out[-1][1]:
            out[-1][1] = e
        else:
            out.append([s, e])
    return out
```

## C1. Courier recommendation

Last year courier A delivered 273 of 350 parcels on time, and courier B delivered 289 of 350. By area: A delivered 81 of 87 city parcels and 192 of 263 rural parcels on time; B delivered 234 of 270 city parcels and 55 of 80 rural parcels on time. Next year all parcels, about 60% of them rural, must go to a single courier. Which courier should be recommended for on-time delivery? Answer "A" or "B".

## C2. Project plan

Nine jobs, two workers. Each job runs without interruption on one worker, a worker does one job at a time, and a job can start only after all its prerequisites have finished. What is the minimum total elapsed time in hours to finish all jobs? Answer with an integer.

| Job | Hours | Prerequisites |
|---|---|---|
| A | 4 | none |
| B | 3 | none |
| C | 2 | A |
| D | 5 | A |
| E | 4 | B |
| F | 3 | B |
| G | 2 | C, E |
| H | 6 | D |
| I | 3 | F, G |

## C3. Incident analysis

An outage began at 14:05:00 UTC on 20 November 2026. From the log below, how many distinct users had at least one FAILED login in the ten minutes before the outage, that is from 13:55:00 UTC inclusive to 14:05:00 UTC exclusive? Answer with an integer.

```
2026-11-20T08:56:10-05:00 user=ana FAILED
2026-11-20T14:57:00+01:00 user=ben FAILED
2026-11-20T13:54:59Z user=cyd FAILED
2026-11-20T19:31:00+05:30 user=dev FAILED
2026-11-20T14:04:59Z user=eli OK
2026-11-20T23:05:00+09:00 user=fay FAILED
2026-11-20T06:00:30-08:00 user=ana FAILED
2026-11-20T13:55:00Z user=gus FAILED
2026-11-20T14:02:00+00:00 user=hal OK
2026-11-21T00:58:00+11:00 user=ivy FAILED
2026-11-20T10:03:00-04:00 user=jon FAILED
2026-11-20T14:04:00+01:00 user=kim FAILED
2026-11-20T09:04:00-05:00 user=cyd OK
2026-11-20T15:59:30+02:00 user=lee FAILED
2026-11-20T05:54:00-08:00 user=max FAILED
2026-11-20T19:35:00+05:30 user=nia FAILED
```

## Format of answers.py

```python
def compare_semver(a, b): ...
def parse_duration(text): ...
def merge_intervals(intervals): ...
ANSWERS = {"c1": "A", "c2": 0, "c3": 0}   # replace with your answers
```
