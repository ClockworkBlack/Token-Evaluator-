# E3. Job scheduler simulation

Implement `simulate(jobs, workers, age_step, limits=None)` in `jobsim.py` (a stub now), importable as `from jobsim import simulate` from inside this folder. Standard library only. It returns the list of events described below and never modifies its arguments.

## Input

- `jobs`: a list of dicts. Each job has `"id"` (str), `"submit"` (int >= 0), `"duration"` (int >= 1), `"priority"` (int, may be negative), `"deps"` (list of job ids) and `"fails"` (int >= 0), and may have `"retries"` (int >= 0; 0 when the key is absent), `"backoff"` (int >= 0; 0 when absent) and `"group"` (str; a job without it is in no group). A job's *index* is its position in `jobs`.
- `workers`: the number of workers (int), numbered `0` to `workers - 1`.
- `age_step`: an int >= 1.
- `limits`: `None` or a dict from group name to an int >= 1: the most attempts of that group that may run at the same time.

`simulate` raises `ValueError` before simulating anything when: `workers < 1`, two jobs share an id, a dep names an id that is not a job, or the deps contain a cycle (a job that depends on itself, directly or through other jobs), or a limit is below 1, or a job has a group that is not a key of `limits` (`limits=None` has no keys). A dep may be listed more than once in one job; it counts once.

## Rules

A job *succeeds* when one of its attempts ends successfully. Each attempt takes `duration` time units on one worker. The first `fails` attempts of a job fail; the attempt after them succeeds. A job may make at most `retries + 1` attempts: if an attempt fails and the job has no attempts left, the job is *dead*.

A job becomes *ready* at time `max(submit, t)` where `t` is the time its last dep succeeded (`t = 0` when it has no deps). That time is its *ready time*. A job whose attempt failed while it has attempts left becomes ready again at time `T + backoff * 2**(f - 1)`, where `T` is the time the attempt ended and `f` is the number of attempts of the job that have failed so far, this one included. That time is its new ready time. A ready job waits until it is started.

When a job is dead, every job that depends on it, directly or through other jobs, and is not dead or cancelled yet, is *cancelled* at that same time; a cancelled job never runs. (A job can be cancelled before its submit time.)

The *urgency* of a ready job at time `T` is `priority * age_step + (T - ready time)`. More urgent jobs start first; between equal urgencies, the job with the higher priority starts first, and between equal priorities too, the lower index.

## Time steps and events

Time jumps from one moment to the next moment at which something happens; nothing happens between them. At each moment `T`, do these steps in order:

1. Every attempt that ends at `T`, in increasing worker number: emit `[T, "done", id, worker]` for a success or `[T, "fail", id, worker]` for a failure, and free the worker.
2. Emit `[T, "cancel", id, None]` for every job cancelled at `T` (because of a death in step 1), in increasing index.
3. Make ready every job whose ready time is `T`.
4. While there is a free worker and a ready job that may start (it has no group, or fewer attempts of its group are running than the limit of the group): start the most urgent such job on the free worker with the lowest number and emit `[T, "start", id, worker]`. The attempt ends at `T + duration`. A job that may not start waits; it does not hold back less urgent jobs.

The simulation ends when no attempt is running and no job can still become ready. The result is the list of all events in the order emitted. Each event is a list of four items: an int, a str, a str, and an int or `None`.

## Size and speed

Hidden tests include inputs of up to 200,000 jobs, 400,000 deps in all, 1,000 workers, times and durations up to 10**12, dependency chains up to 100,000 jobs long, more than 100,000 jobs waiting at once, and groups with tens of thousands of waiting jobs and a limit of 1. Each call must return within 10 seconds on the grading machine (one core; a straightforward event-driven solution with heaps needs about 2 seconds there). Time is not simulated one unit at a time.

## Example

    jobs = [{"id": "a", "submit": 0, "duration": 3, "priority": 1, "deps": [], "fails": 0},
            {"id": "b", "submit": 0, "duration": 2, "priority": 5, "deps": ["a"], "fails": 1, "retries": 1},
            {"id": "c", "submit": 1, "duration": 1, "priority": 0, "deps": [], "fails": 0}]
    simulate(jobs, 1, 10) == [[0, "start", "a", 0], [3, "done", "a", 0], [3, "start", "b", 0],
                              [5, "fail", "b", 0], [5, "start", "b", 0], [7, "done", "b", 0],
                              [7, "start", "c", 0], [8, "done", "c", 0]]

At time 5, `b` (urgency 50) beats `c` (urgency 0 + 4).
