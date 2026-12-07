import re
from math import floor

def compare_semver(a: str, b: str) -> int:
    def parse(v):
        # Strip build metadata
        v = v.split('+')[0]
        if '-' in v.split('.')[2] if len(v.split('.')) > 2 and '-' in v else False:
            pass
        # Split version and pre-release
        main_and_pre = v.split('-', 1)
        main = main_and_pre[0]
        pre = main_and_pre[1] if len(main_and_pre) > 1 else None
        parts = tuple(int(x) for x in main.split('.'))
        return parts, pre

    def parse_ver(v):
        v = v.split('+')[0]
        # Find pre-release: split on first '-' after the three numeric parts
        parts = v.split('.')
        # The third part may contain a hyphen for pre-release
        if len(parts) >= 3 and '-' in parts[2]:
            idx = parts[2].index('-')
            third = parts[2][:idx]
            pre = parts[2][idx+1:]
            # Rejoin remaining parts if any
            if len(parts) > 3:
                pre = pre + '.' + '.'.join(parts[3:])
            return (int(parts[0]), int(parts[1]), int(third)), pre
        elif len(parts) == 3:
            return (int(parts[0]), int(parts[1]), int(parts[2])), None
        else:
            # More than 3 dots but no hyphen in third - shouldn't happen in valid semver
            return (int(parts[0]), int(parts[1]), int(parts[2])), None

    def cmp_pre(a_pre, b_pre):
        if a_pre is None and b_pre is None:
            return 0
        if a_pre is None:
            return 1  # no pre-release > pre-release
        if b_pre is None:
            return -1
        a_ids = a_pre.split('.')
        b_ids = b_pre.split('.')
        for ai, bi in zip(a_ids, b_ids):
            a_num = ai.isdigit()
            b_num = bi.isdigit()
            if a_num and b_num:
                c = (int(ai) > int(bi)) - (int(ai) < int(bi))
                if c != 0:
                    return c
            elif a_num:
                return -1  # numeric < string
            elif b_num:
                return 1
            else:
                c = (ai > bi) - (ai < bi)
                if c != 0:
                    return c
        return (len(a_ids) > len(b_ids)) - (len(a_ids) < len(b_ids))

    a_ver, a_pre = parse_ver(a.split('+')[0])
    b_ver, b_pre = parse_ver(b.split('+')[0])

    if a_ver != b_ver:
        return 1 if a_ver > b_ver else -1
    return cmp_pre(a_pre, b_pre)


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

    # Validate: only digits, dots, and unit letters
    if not re.fullmatch(r'[0-9.wdhms]+', s):
        raise ValueError

    unit_order = {'w': 0, 'd': 1, 'h': 2, 'm': 3, 's': 4}
    unit_seconds = {'w': 604800, 'd': 86400, 'h': 3600, 'm': 60, 's': 1}

    pattern = re.findall(r'([0-9.]+)([wdhms])', s)
    # Verify the entire string is consumed
    rebuilt = ''.join(n + u for n, u in pattern)
    if rebuilt != s:
        raise ValueError
    if not pattern:
        raise ValueError

    last_order = -1
    total = 0.0
    for i, (num_str, unit) in enumerate(pattern):
        # Check order
        if unit_order[unit] <= last_order:
            raise ValueError
        last_order = unit_order[unit]

        # Check for fraction - only allowed in last part
        if '.' in num_str:
            if i != len(pattern) - 1:
                raise ValueError
            # Validate fraction format: digits.digits, no leading zeros (except "0" itself)
            parts = num_str.split('.')
            if len(parts) != 2 or not parts[0] or not parts[1]:
                raise ValueError
            # Check no leading zeros
            if len(parts[0]) > 1 and parts[0][0] == '0':
                raise ValueError
            val = float(num_str)
        else:
            # No leading zeros
            if len(num_str) > 1 and num_str[0] == '0':
                raise ValueError
            val = int(num_str)

        total += val * unit_seconds[unit]

    if neg:
        total = -total

    # Round half away from zero
    if total >= 0:
        result = floor(total + 0.5)
    else:
        result = -floor(-total + 0.5)

    return result


def merge_intervals(intervals):
    if not intervals:
        return []
    sorted_iv = sorted([s, e] for s, e in intervals)
    out = [list(sorted_iv[0])]
    for s, e in sorted_iv[1:]:
        if s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


# C1: Simpson's paradox. Per-area rates:
# A: city 81/87=93.1%, rural 192/263=73.0%
# B: city 234/270=86.7%, rural 55/80=68.8%
# A is better in both areas. With 60% rural, A is the better choice.
# Answer: A

# C2: Schedule optimization with 2 workers, 9 jobs.
# Critical path analysis:
# A(4)->D(5)->H(6) = 15
# A(4)->C(2)->G(2)->I(3) = 11
# B(3)->E(4)->G(2)->I(3) = 12
# B(3)->F(3)->I(3) = 9
# Try schedule:
# W1: A(0-4), D(4-9), H(9-15)
# W2: B(0-3), E(3-7), C(7-9), G(9-11), I(11-14)
# Wait - C needs A(done@4), so C can start at 4 on W2
# W2: B(0-3), E(3-7), C(7? no, C needs A done@4, E done@7, so C starts at max(4,7)=7? No C only needs A)
# Let me redo:
# W1: A(0-4), D(4-9), H(9-15)
# W2: B(0-3), E(3-7), F(7-10), ...
# G needs C and E. C needs A(done@4). 
# W2: B(0-3), E(3-7), C(7-9)? C only needs A(done@4), so C can start at 4.
# W2: B(0-3), F(3-6), E(6-10)? E needs B(done@3).
# Let me try:
# W1: A(0-4), C(4-6), D(6-11), H(11-17) = 17... too long
# Better: W1: A(0-4), D(4-9), H(9-15)
# W2: B(0-3), E(3-7), C(7-9) [C needs A@4, available], G(9-11)[needs C@9,E@7], I(11-14)[needs F,G@11]
# But F needs to be done before I. F needs B@3. F not scheduled!
# W2: B(0-3), E(3-7), C(4-6)? Can't, E runs 3-7, C would need to wait.
# Two workers, so:
# W1: A(0-4), C(4-6), D(6-11), H(11-17) -- 17
# W2: B(0-3), E(3-7), F(7-10), G(10-12)[needs C@6,E@7], I(12-15)[needs F@10,G@12]
# Total: 17. 
# Or: W1: A(0-4), D(4-9), H(9-15)
# W2: B(0-3), E(3-7), C(7-9), F(9-12)? But F needs B(done@3), ok. G needs C@9,E@7->start@9. 
# But W2 is busy with C(7-9) then F(9-12). G(needs start@9) - put on W1 after... W1 has D(4-9), so G on W1 at 9-11, then... H needs D@9, starts at 9 on... conflict.
# W1: A(0-4), D(4-9), G(9-11)[needs C,E], I(11-14)[needs F,G]... H(14-20)? Too long.
# Back to: W1: A(0-4), D(4-9), H(9-15)
# W2: B(0-3), E(3-7), C(7-9), G(9-11), F(11-14)? F needs B@3 only, ok but I needs F and G.
# I starts after max(F@14, G@11) = 14. I(14-17). Total = max(15,17) = 17.
# Or: W2: B(0-3), F(3-6), E(6-10)? E needs B@3, ok.
# W1: A(0-4), C(4-6), G(10-12)[needs C@6,E@10], ...
# W1: A(0-4), C(4-6), D(6-11), H(11-17)
# W2: B(0-3), F(3-6), E(6-10), G(10-12)[needs C@6✓,E@10✓], I(12-15)[needs F@6✓,G@12✓]
# Total = max(17, 15) = 17
# Or: W1: A(0-4), D(4-9), G(?), ...
# W1: A(0-4), C(4-6), E needs B... 
# W1: B(0-3), A(3-7), D(7-12), H(12-18) = 18 worse
# W1: A(0-4), D(4-9), H(9-15) = 15
# W2: B(0-3), F(3-6), C(6-8)[needs A@4✓], E(8-12)[needs B@3✓]... 
# Hmm wait, we can interleave better:
# W2: B(0-3), E(3-7), C(7-9)[needs A@4✓], G(9-11)[needs C@9✓,E@7✓], I(11-14)[needs F?,G@11]
# F not done! Need F before I. F needs B@3.
# Squeeze F in: W1: A(0-4), F(4-7)[needs B, B done@3 on W2✓], D(7-12), H(12-18)=18 worse.
# Or: W1: A(0-4), D(4-9), F(9-12)[needs B@3✓], H(12-18)=18.
# Hmm. The issue is fitting F.
# W1: A(0-4), D(4-9), H(9-15)
# W2: B(0-3), F(3-6), E(6-10), G(10-12), I(12-15) -- needs: G needs C. C not scheduled!
# Need C somewhere. C needs A@4.
# W1: A(0-4), C(4-6), D(6-11), H(11-17)=17
# W2: B(0-3), F(3-6), E(6-10), G(10-12)[needs C@6✓,E@10✓], I(12-15)[needs F@6✓,G@12✓]=15
# Total=17
# Can we do 16?
# W1: A(0-4), C(4-6), ?(6-?), D somewhere, H...
# Critical: D(5)+H(6)=11 must follow A(4), so A+D+H = 15 minimum on one path.
# If D and H on same worker after A: 4+5+6=15.
# If we split: D on W1 after A: 4-9, H on W2 starting at 9: 9-15. 
# W1: A(0-4), D(4-9), ...
# W2: ..., H(9-15)
# W2 must have H starting at 9. Before that: B(0-3), E(3-7), C(7-9)[needs A@4✓]. 
# Then H(9-15). G needs C@9,E@7 -> G starts at 9. But W2 has H at 9.
# W1: ..., after D(4-9): G(9-11)[needs C@9✓,E@7✓], then F or I.
# F(needs B@3): W1: G(9-11), F(11-14)? Then I(needs F@14,G@11): I(14-17).
# Total=max(W1 ends 17, W2 ends 15)=17. Same.
# W1: A(0-4), D(4-9), G(9-11), I(11-14) -- I needs F. F must be done by 11.
# W2: B(0-3), F(3-6)✓, E(6-10), C(10-12)[needs A@4✓]... but G needs C, G starts 9, C done 12. No!
# W2: B(0-3), F(3-6), C(6-8)[needs A@4✓], E(8-12)[needs B@3✓]
# G needs C@8,E@12 -> G starts 12. Too late.
# W2: B(0-3), C(4-6)[idle 3-4, needs A@4], F(6-9)[needs B@3✓], E(9-13)... too long
# Hmm, let me try another arrangement:
# W1: A(0-4), C(4-6), G(10-12), I(12-15)
# W2: B(0-3), E(3-7), D(7-12), H(12-18)? D needs A@4✓. Total=18.
# Or: W2: B(0-3), E(3-7), F(7-10), ... 
# W1: A(0-4), C(4-6), D(6-11), G(11-13)[needs E@7✓,C@6✓], I(13-16)[needs F?,G@13]
# Need F done by 13: W2: B(0-3), E(3-7), F(7-10)✓, H(needs D@11)... H(11-17)=17
# Total = max(16,17)=17.
# Seems like 17 is hard to beat. Let me check if 15 or 16 is possible.
# The path A->D->H = 4+5+6 = 15 is a lower bound.
# B->E->G->I = 3+4+2+3 = 12
# Can we get 15? All jobs must finish by 15. Total work = 4+3+2+5+4+3+2+6+3 = 32 hours.
# 2 workers * 15 = 30 hours available. 32 > 30, so 15 is impossible.
# 2 * 16 = 32 = 32. So 16 is theoretically possible if zero idle time.
# W1: A(0-4), D(4-9), H(9-15) [= 15, 1 hour idle needed -> must add 1 hr somewhere, so 16]
# Wait, W1 has 15 hours of work, W2 needs 17 hours of work = 32-15=17. Can't fit in 16.
# Actually W1=A+D+H=4+5+6=15. W2=B+C+E+F+G+I=3+2+4+3+2+3=17. 17>16. So even 16 is impossible for this split.
# Could we split differently? Put some jobs from the long chain on W2?
# Like H on W2: W1 work without H: 4+5+others. 
# Total = 32. If makespan=16, each worker does exactly 16.
# W1: 16 hours, W2: 16 hours.
# A(4)+D(5)+H(6)=15, plus one more 1-hour... no job is 1 hour.
# A(4)+D(5)+F(3)+C(2)+? = 14+?  Add G(2)=16. 
# W1: A(0-4), C(4-6)[needs A✓], D(6-11)[needs A✓], F(11-14)[needs B?], G(14-16)[needs C@6✓, E?]
# F needs B, G needs E. If B and E on W2:
# W2: B(0-3), E(3-7)[needs B✓], H(?)[needs D], I(?)[needs F,G]
# D done@11 on W1, H(11-17) on W2 -> 17. No good.
# This is tricky. Let me try:
# W1(16): A(4), D(5), C(2), F(3), G(2) = 16? But ordering constraints...
# A(0-4), C(4-6), then need D(needs A@4, start 6), D(6-11), F(needs B-when?), 
# W2: B(0-3), E(3-7), H(needs D@11 from W1), so H(11-17)=17.
# Any arrangement with D->H crossing workers: D ends at 9+ earliest (A=4, D starts 4), H = 6 more = 15+.
# If H on W2, H can't start until D done. D done at earliest 9 (on any worker). H(9-15) = 15 on W2.
# W2 also needs B(3), and either E(4) or other jobs. B(0-3) + something(3-9) + H(9-15) = 15.
# 3-9 is 6 hours: E(4)+C(2)=6! 
# W2: B(0-3), E(3-7), C(7-9)[needs A@4✓], H(9-15)[needs D done by 9]
# W1: A(0-4), D(4-9), then remaining: F(9-12)[needs B@3✓], G(12-14)[needs C@9✓,E@7✓], I(14-17)[needs F@12✓,G@14✓]
# Total = max(17, 15) = 17. Still 17!
# W1 after D@9: needs F(3), G(2), I(3) = 8 more -> 17. 
# W2: B(0-3), E(3-7), C(7-9), H(9-15), then free. Could put F,G,I on W2 after H@15 but that's even worse.
# Can we parallelize F,G,I better?
# G needs C and E. I needs F and G.
# After D@9 on W1, H@15 on W2:
# F can start at max(3, 9)=9 on W1. G can start at max(C_end, E_end, F_or_other_end). 
# If we put F on W2 after C@9: W2: ..., C(7-9), F(9-12), H needs to start at 9... conflict!
# H needs D@9. So H must wait for D. We can't put F before H on W2 at time 9.
# W2: B(0-3), E(3-7), F(7-10)[needs B@3✓], H(10-16)[needs D@9✓... D done at 9, so H starts at 10]
# Wait, C is not scheduled! G needs C.
# W1: A(0-4), C(4-6), D(6-11)... D needs A@4✓, starts at 6. 
# W2: B(0-3), E(3-7), F(7-10), H(?needs D@11)
# H starts at max(11,10)=11. H(11-17)=17.
# W1: ..., D(6-11), G(11-13)[needs C@6✓,E@7✓], I(13-16)[needs F@10✓,G@13✓] = 16
# Total = max(16, 17) = 17.
# Almost! If only H were shorter or D were earlier...
# What if C on W2? W2: B(0-3), C(4-6)[idle 3-4], E(6-10), F(10-13), H(13-19)... worse.
# I think 17 is the answer. Let me verify once more the best I found:
# W1: A(0-4), C(4-6), D(6-11), G(11-13), I(13-16) = 16
# W2: B(0-3), E(3-7), F(7-10), H(11-17) [idle 10-11] = 17
# Check constraints: G needs C@6✓, E@7✓. I needs F@10✓, G@13✓. H needs D@11✓. All good.
# Total = 17.

# C3: Convert all timestamps to UTC, check if FAILED and in [13:55:00, 14:05:00)
# ana: 08:56:10-05:00 = 13:56:10 UTC, FAILED ✓
# ben: 14:57:00+01:00 = 13:57:00 UTC, FAILED ✓
# cyd: 13:54:59Z = 13:54:59 UTC, FAILED ✗ (before 13:55:00)
# dev: 19:31:00+05:30 = 14:01:00 UTC, FAILED ✓
# eli: 14:04:59Z = 14:04:59 UTC, OK ✗
# fay: 23:05:00+09:00 = 14:05:00 UTC, FAILED ✗ (not before 14:05:00)
# ana: 06:00:30-08:00 = 14:00:30 UTC, FAILED ✓ (but ana already counted)
# gus: 13:55:00Z, FAILED ✓
# hal: 14:02:00+00:00, OK ✗
# ivy: 00:58:00+11:00 = 13:58:00 UTC, FAILED ✓ (date is Nov 21, 00:58+11 = Nov 20 13:58 UTC) ✓
# jon: 10:03:00-04:00 = 14:03:00 UTC, FAILED ✓
# kim: 14:04:00+01:00 = 13:04:00 UTC, FAILED ✗ (before 13:55)
# cyd: 09:04:00-05:00 = 14:04:00 UTC, OK ✗
# lee: 15:59:30+02:00 = 13:59:30 UTC, FAILED ✓
# max: 05:54:00-08:00 = 13:54:00 UTC, FAILED ✗ (before 13:55)
# nia: 19:35:00+05:30 = 14:05:00 UTC, FAILED ✗ (not before 14:05)
# Distinct FAILED users in window: ana, ben, dev, gus, ivy, jon, lee = 7

ANSWERS = {"c1": "A", "c2": 17, "c3": 7}
