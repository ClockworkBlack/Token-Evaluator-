import re
from math import floor

def compare_semver(a: str, b: str) -> int:
    def parse(v):
        # Strip build metadata
        v = v.split('+')[0]
        if '-' in v:
            main, pre = v.split('-', 1)
        else:
            main, pre = v, None
        parts = tuple(int(x) for x in main.split('.'))
        return parts, pre

    def pre_key(pre):
        if pre is None:
            return (1,)  # no pre-release > any pre-release
        ids = []
        for p in pre.split('.'):
            if p.isdigit():
                ids.append((0, int(p), ''))
            else:
                ids.append((1, 0, p))
        return (0, ids)

    def cmp_pre(a, b):
        ka, kb = pre_key(a), pre_key(b)
        if ka < kb: return -1
        if ka > kb: return 1
        return 0

    ma, pa = parse(a)
    mb, pb = parse(b)
    if ma < mb: return -1
    if ma > mb: return 1
    return cmp_pre(pa, pb)


def parse_duration(text: str) -> int:
    if not text:
        raise ValueError
    neg = False
    s = text
    if s.startswith('-'):
        neg = True
        s = s[1:]
    if not s:
        raise ValueError

    units = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}
    order = list(units.keys())

    pattern = re.fullmatch(r'((?:[0-9]+(?:\.[0-9]+)?[wdhms])+)', s)
    if not pattern:
        raise ValueError

    parts = re.findall(r'([0-9]+(?:\.[0-9]+)?)([wdhms])', s)
    # Verify full match
    if ''.join(n + u for n, u in parts) != s:
        raise ValueError

    total = 0.0
    last_idx = -1
    for i, (num, unit) in enumerate(parts):
        idx = order.index(unit)
        if idx <= last_idx:
            raise ValueError
        last_idx = idx
        # Only last part may have fraction
        if '.' in num and i < len(parts) - 1:
            raise ValueError
        # No leading zeros
        if '.' in num:
            whole, frac = num.split('.')
            if not whole or not frac:
                raise ValueError
            if len(whole) > 1 and whole[0] == '0':
                raise ValueError
        else:
            if len(num) > 1 and num[0] == '0':
                raise ValueError
        total += float(num) * units[unit]

    # Round half away from zero
    if total >= 0:
        result = floor(total + 0.5)
    else:
        result = -floor(-total + 0.5)

    return -result if neg else result


def merge_intervals(intervals):
    if not intervals:
        return []
    s = sorted([lst[:] for lst in intervals])
    out = [s[0]]
    for start, end in s[1:]:
        if start <= out[-1][1]:
            if end > out[-1][1]:
                out[-1][1] = end
        else:
            out.append([start, end])
    return out


# C1: Simpson's paradox. A is better in both city and rural.
# City: A=81/87=93.1%, B=234/270=86.7%. Rural: A=192/263=73.0%, B=55/80=68.75%.
# With 60% rural, A is better.

# C2: Critical path analysis
# A(4)->D(5)->H(6) = 15
# A(4)->C(2)->G(2)->I(3) = 11
# B(3)->E(4)->G(2)->I(3) = 12
# B(3)->F(3)->I(3) = 9
# With 2 workers, let's schedule:
# W1: A(0-4), D(4-9), H(9-15)
# W2: B(0-3), E(3-7), C(4-6 wait until 4)... 
# W2: B(0-3), F(3-6), E(3-7)... 
# W2: B(0-3), E(3-7), G(max(6,7)=7, 7-9), I(max(6,9)=9, 9-12)
# W1: A(0-4), C(4-6), D(4-9)... can't do both. 
# W1: A(0-4), D(4-9), H(9-15)
# W2: B(0-3), E(3-7), C(needs A done=4, so 7), G(max(C=7?,E=7)=7, but C needs to finish)
# Wait: W2: B(0-3), E(3-7), then C can start at max(4,7)=7 (A done at 4, W2 free at 7), C(7-9), G(9-11), I(11-14)
# But W1 finishes at 15. So 15.
# Try: W1: A(0-4), C(4-6), D(6-11), H(11-17) = 17. Worse.
# W1: A(0-4), D(4-9), H(9-15)=15
# W2: B(0-3), E(3-7), F(7-10)... G needs C,E. C not done yet.
# W2: B(0-3), E(3-7), C(7-9 since A done at 4), G(9-11), I(max(F?,11))
# F not scheduled. Hmm.
# W2: B(0-3), F(3-6), E(6-10)... no, E needs B(done at 3), could start at 3
# Let me try: W1: A(0-4), C(4-6), D(6-11), H(11-17). W2: B(0-3), E(3-7), G(7-9), F(9-12), I(12-15). Total=17. Worse.
# Back to: W1: A(0-4), D(4-9), H(9-15). W2: B(0-3), E(3-7), C(7-9), G(9-11), I(11-14), F(?).
# F needs B(done 3). W2 is busy. Could do F on W1 after... W1 free at 15. Not helpful.
# F(3-6) on W2? W2: B(0-3), F(3-6), E(6-10)... E only needs B(done 3), can start at 3 but W2 busy with F.
# W2: B(0-3), E(3-7), F(7-10), C(max(4,10)=10-12), G(max(12,7)=12-14), I(max(10,14)=14-17)=17.
# Best so far: 15. F can go on W1: W1: A(0-4), D(4-9), F(need B done=3, so 9-12 wait no F needs B done at 3, W1 free at 9), F(9-12), H(needs D done=9, 12-18). Worse.
# Stick with 15. F on W2 between something: W2: B(0-3), F(3-6), E(6-10), C(10-12), G(12-14), I(14-17)=17.
# Or W2: B(0-3), E(3-7), C(7-9), F(9-12), G(9-11)... can't do F and G simultaneously on one worker.
# So: W1: A(0-4), D(4-9), H(9-15). W2: B(0-3), E(3-7), C(7-9), G(9-11), F(11-14), I(14-17). = 17.
# Hmm I needs F and G. G done 11, F done 14. I starts 14. Total 17.
# Or: W2: B(0-3), F(3-6), E(6-10), C(10-12), G(12-14), I(14-17)=17.
# Or schedule F earlier: W2: B(0-3), E(3-7), F(7-10), C(10-12), G(12-14), I(14-17)=17.
# What about putting F on W1? W1: A(0-4), F(needs B=3, start 4), F(4-7), D(7-12), H(12-18)=18.
# Or W1: B(0-3), F(3-6), ... W2: A(0-4)...
# W1: B(0-3), F(3-6), E(6-10)... W2: A(0-4), C(4-6), D(6-11), H(11-17).
# W1: ..., E(6-10), G(max(C=6,E=10)=10-12), I(max(F=6,G=12)=12-15). Total=max(17,15)=17.
# Hmm. W1: B(0-3), E(3-7), ... W2: A(0-4), D(4-9), H(9-15).
# W1: B(0-3), E(3-7), F(7-10), C(max(4,10)=10-12), G(12-14), I(14-17)=17.
# W1: B(0-3), E(3-7), C(max(4,7)=7-9), G(9-11), F(11-14), I(14-17)=17. Still 17? No wait.
# I needs F,G. If G done 11, F done 14, I=14-17. Max(15,17)=17.
# Can we get I to start earlier? Need both F and G done.
# G needs C,E. C needs A. E needs B. F needs B.
# Fastest G: A and B start at 0. C at 4, E at 3. G at max(6,7)=7. 
# F at 3, done 6. I at max(6, 9)=9. Done 12.
# But need 2 workers. Let's see if we can get I done by 12 and H done by 15.
# W1: A(0-4), C(4-6), [free 6-7], G(7-9), I(max(6,9)=9-12). 
# W2: B(0-3), E(3-7), F(7-10), D(needs A=4, start 10-15), H(15-21). Too late.
# W2: B(0-3), F(3-6), E(6-10), D(10-15), H(15-21)=21. Way worse.
# The critical path A-D-H = 15 is unavoidable. So minimum is 15.
# Can we fit everything else within 15?
# W1: A(0-4), D(4-9), H(9-15).
# W2 must do B,C,E,F,G,I. B(0-3), E(3-7), C(7-9), G(9-11), F(11-14), I(14-17). =17. Over by 2.
# W2: B(0-3), F(3-6), E(6-10), C(10-12), G(12-14), I(14-17). Still 17.
# Can W1 help? After H at 15 there's nothing. What if W1 takes some?
# W1: A(0-4), D(4-9), F(needs B, 9-12), H(needs D=9, but W1 busy with F until 12, so H at 12-18)=18. Worse.
# W1: A(0-4), C(4-6), D(6-11), H(11-17). W2: B(0-3), F(3-6), E(6-10), G(max(6,10)=10-12), I(max(6,12)=12-15). Max(17,15)=17.
# Hmm always 17? Let me try harder.
# W1: A(0-4), C(4-6), ... W2: B(0-3), E(3-7), F(7-10).
# G needs C(6) and E(7), so G starts 7. 
# W1: A(0-4), C(4-6), G(7-9)... wait W1 free at 6, G can't start until 7. W1 idle 6-7.
# W1: A(0-4), C(4-6), [idle 6-7], G(7-9), I(max(10,9)=10-13), then free at 13.
# W2: B(0-3), E(3-7), F(7-10), D(needs A=4, start 10), D(10-15), H(15-21). Bad.
# Need D on same worker as A to not delay. 
# W1: A(0-4), D(4-9), H(9-15). This path is 15 and can't be shortened.
# W2 needs: B,C,E,F,G,I = 3+2+4+3+2+3 = 17 hours of work. With one worker, minimum 17 if no gaps.
# But there are dependency gaps. C needs A(done 4). If W2 starts B(0-3), next E(3-7), then C(7-9) (A done at 4, ok), G(9-11), F(11-14) hmm F only needs B(done 3), I(max(14,11)=14-17).
# Or B(0-3), E(3-7), C(7-9), F(9-12), G(max(9,7)... G needs C(9) and E(7)=9, G(9-11), but F is 9-12 on W2. Can't do both.
# Single worker for 6 jobs = 17 hours minimum (just summing). Plus dependency waits. So >15 always.
# Can W1 take one job to help? W1 has A(4)+D(5)+H(6)=15, fully packed.
# What if W1 takes C? W1: A(0-4), C(4-6), D(6-11), H(11-17)=17.
# W2: B(0-3), E(3-7), F(7-10), G(max(6,7)=10... wait C done at 6 on W1, E done 7), G(10-12), I(max(10,12)=12-15). Max(17,15)=17.
# What if we delay nothing? W2: B(0-3), E(3-7), G(max(C?,7)), need C done.
# If W1: A(0-4), C(4-6), D(6-11), H(11-17). C done 6.
# W2: B(0-3), F(3-6), E(6-10), G(max(6,10)=10-12), I(max(6,12)=12-15)=15. W1=17. Total=17.
# W2: B(0-3), E(3-7), G(max(6,7)=7-9), F(9-12), I(max(12,9)=12-15)=15. W1=17. Total=17.
# Seems like 17 if W1 takes C. And 17 if not (since W2 has 17h of work).
# What if W1 takes F? W1: A(0-4), D(4-9), F(9-12), H(12-18)=18. Worse.
# What if W1: A(0-4), D(4-9), G(max(C?,E?,9)), need C and E done.
# If W2 does C... C needs A done at 4. W2: B(0-3), C(needs A=4, start 4), E(... 
# W2: B(0-3), [idle 3-4], C(4-6), E(6-10)... but E only needs B(done 3). Wasting time.
# W2: B(0-3), E(3-7), C(needs A=4, 7-9). W1: A(0-4), D(4-9), G(max(9,7)=9-11), H(needs D=9, 11-17)=17.
# I needs F,G. F not scheduled. W2: ..., C(7-9), F(9-12), I(max(12,11)=12-15). W1=17. Total=17.
# Always 17 it seems. Let me check if 16 is possible.
# Total work = 4+3+2+5+4+3+2+6+3 = 32. With 2 workers, lower bound = 16.
# Critical path A-D-H = 15. So lower bound = max(16, 15) = 16.
# Can we achieve 16?
# Need each worker to do 16h. W1: 16h, W2: 16h.
# A-D-H = 15h on W1, leaving 1h spare. Could W1 do one more 1h job? No jobs are 1h.
# Could W1 do a 2h job C? A(0-4),C(4-6),D(6-11),H(11-17)=17. Over.
# A(0-4),D(4-9),H(9-15), then 1h free but no 1h jobs.
# What about rearranging the critical path? Can't, A-D-H is fixed at 15.
# W2 has B,E,F,G,I = 3+4+3+2+3=15 (without C) or with C: 17.
# If C on W1: W1=17. If C on W2: W2=17 (at minimum due to work sum + dependency waits).
# Without C on W2: W2 does B,E,F,G,I=15h of work. G needs C (on W1, done 6) and E.
# W2: B(0-3), E(3-7), F(7-10), G(max(6,7)=10-12)... wait G needs C done. C on W1 done at 6. E done 7. G starts max(10,...)=10 since W2 busy until 10. G(10-12), I(max(10,12)=12-15). W2=15.
# W1: A(0-4), C(4-6), D(6-11), H(11-17)=17. Total=17.
# W1: A(0-4), C(4-6), D(... D needs A=4, start 6), D(6-11), H(11-17)=17.
# What if we don't put C on critical-path worker?
# W1: A(0-4), D(4-9), H(9-15). W2: B(0-3), C(needs A=4, so start 4... but E could go 3-7).
# W2: B(0-3), C(4-6)... idle 3-4. E(6-10)... wasting E's early availability.
# W2: B(0-3), E(3-7), C(7-9), F(9-12), G(max(9,7)=12-14), I(max(12,14)=14-17)=17.
# W2: B(0-3), E(3-7), C(7-9), G(9-11), F(11-14), I(14-17)=17.
# Argh. The issue is I needs both F and G, and they compete for W2 time.
# What about: W2: B(0-3), F(3-6), C(max(4,6)=6-8), E(8-12), G(max(8,12)=12-14), I(14-17)=17.
# Or interleave with W1 help: after H at 15, W1 does I(15-18). Still worse.
# What if W1 does F? W1: A(0-4), F(needs B... B on W2 done at 3, so 4-7), D(7-12), H(12-18)=18.
# 17 seems to be the answer. But let me check one more arrangement.
# W1: B(0-3), F(3-6), A(... A has no prereqs, could start at 0 but W1 busy). 
# W1: B(0-3), A(3-7), C(7-9), D(9-14), H(14-20)=20. Bad.
# W1: A(0-4), D(4-9), H(9-15), [free]. W2: B(0-3), F(3-6), E(6-10), C(max(4,10)=10-12), G(12-14), I(14-17)=17.
# I think 17 is the answer, not 15.

# C3: Convert all timestamps to UTC and check [13:55:00, 14:05:00)
# ana: 08:56:10-05:00 = 13:56:10 UTC. FAILED. IN RANGE. 
# ben: 14:57:00+01:00 = 13:57:00 UTC. FAILED. IN RANGE.
# cyd: 13:54:59Z = 13:54:59 UTC. OUT (before 13:55:00).
# dev: 19:31:00+05:30 = 14:01:00 UTC. FAILED. IN RANGE.
# eli: 14:04:59Z = 14:04:59 UTC. OK. Not FAILED.
# fay: 23:05:00+09:00 = 14:05:00 UTC. OUT (not before 14:05:00).
# ana: 06:00:30-08:00 = 14:00:30 UTC. FAILED. IN RANGE. (already counted ana)
# gus: 13:55:00Z. FAILED. IN RANGE.
# hal: 14:02:00+00:00 = 14:02:00 UTC. OK.
# ivy: 00:58:00+11:00 = 13:58:00 UTC (Nov 21 00:58 - 11:00 = Nov 20 13:58). FAILED. IN RANGE.
# jon: 10:03:00-04:00 = 14:03:00 UTC. FAILED. IN RANGE.
# kim: 14:04:00+01:00 = 13:04:00 UTC. OUT.
# cyd: OK, skip.
# lee: 15:59:30+02:00 = 13:59:30 UTC. FAILED. IN RANGE.
# max: 05:54:00-08:00 = 13:54:00 UTC. OUT.
# nia: 19:35:00+05:30 = 14:05:00 UTC. OUT (not before 14:05:00).
# Distinct FAILED users in range: ana, ben, dev, gus, ivy, jon, lee = 7

ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
