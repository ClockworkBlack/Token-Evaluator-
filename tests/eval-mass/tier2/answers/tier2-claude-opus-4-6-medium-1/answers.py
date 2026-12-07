def eval_expr(s: str):
    tokens = _tokenize(s)
    pos, result = _parse_expr(tokens, 0)
    if pos != len(tokens):
        raise ValueError("Unexpected token")
    return result

def _tokenize(s):
    tokens = []
    i = 0
    prev_type = None  # 'num', 'rparen', or 'op'/'lparen'/None
    while i < len(s):
        if s[i] == ' ':
            i += 1
            continue
        if s[i] in '(':
            tokens.append(('LPAREN',))
            prev_type = 'lparen'
            i += 1
        elif s[i] == ')':
            tokens.append(('RPAREN',))
            prev_type = 'rparen'
            i += 1
        elif s[i].isdigit():
            j = i
            while j < len(s) and s[j].isdigit():
                j += 1
            if j < len(s) and s[j] == '.':
                j += 1
                if j >= len(s) or not s[j].isdigit():
                    raise ValueError("Trailing dot")
                while j < len(s) and s[j].isdigit():
                    j += 1
                tokens.append(('NUM', float(s[i:j])))
            else:
                tokens.append(('NUM', int(s[i:j])))
            prev_type = 'num'
            i = j
        elif s[i:i+2] == '**':
            tokens.append(('OP', '**'))
            prev_type = 'op'
            i += 2
        elif s[i:i+2] == '//':
            tokens.append(('OP', '//'))
            prev_type = 'op'
            i += 2
        elif s[i] in '+-*/%':
            if s[i] in '+-' and prev_type not in ('num', 'rparen'):
                tokens.append(('UNARY', s[i]))
                prev_type = 'unary'
            else:
                tokens.append(('OP', s[i]))
                prev_type = 'op'
            i += 1
        else:
            raise ValueError(f"Invalid character: {s[i]}")
    return tokens

def _parse_expr(tokens, pos):
    return _parse_add(tokens, pos)

def _parse_add(tokens, pos):
    pos, left = _parse_mul(tokens, pos)
    while pos < len(tokens) and tokens[pos] == ('OP', '+') or pos < len(tokens) and tokens[pos] == ('OP', '-'):
        op = tokens[pos][1]
        pos, right = _parse_mul(tokens, pos + 1)
        left = left + right if op == '+' else left - right
    return pos, left

def _parse_mul(tokens, pos):
    pos, left = _parse_unary(tokens, pos)
    while pos < len(tokens) and tokens[pos][0] == 'OP' and tokens[pos][1] in ('*', '/', '//', '%'):
        op = tokens[pos][1]
        pos, right = _parse_unary(tokens, pos + 1)
        if op == '*':
            left = left * right
        elif op == '/':
            if right == 0:
                raise ZeroDivisionError
            left = left / right
        elif op == '//':
            if right == 0:
                raise ZeroDivisionError
            left = left // right
        else:
            if right == 0:
                raise ZeroDivisionError
            left = left % right
    return pos, left

def _parse_unary(tokens, pos):
    if pos < len(tokens) and tokens[pos][0] == 'UNARY':
        op = tokens[pos][1]
        pos, val = _parse_unary(tokens, pos + 1)
        return pos, -val if op == '-' else val
    return _parse_power(tokens, pos)

def _parse_power(tokens, pos):
    pos, base = _parse_atom(tokens, pos)
    if pos < len(tokens) and tokens[pos] == ('OP', '**'):
        pos, exp = _parse_unary(tokens, pos + 1)  # right-associative, unary for 2**-1
        base = base ** exp
    return pos, base

def _parse_atom(tokens, pos):
    if pos >= len(tokens):
        raise ValueError("Unexpected end")
    t = tokens[pos]
    if t[0] == 'NUM':
        return pos + 1, t[1]
    if t[0] == 'LPAREN':
        pos, val = _parse_expr(tokens, pos + 1)
        if pos >= len(tokens) or tokens[pos][0] != 'RPAREN':
            raise ValueError("Missing )")
        return pos + 1, val
    raise ValueError("Unexpected token")


# H1: Critical path analysis with 2 workers
# Dependencies: A(5), B(6,A), C(7), D(2,B,C), E(3,D), F(3,A,B), G(4,E,F), H(4,D), I(6,D)
# Earliest start times:
# A: 0, finish 5
# C: 0, finish 7
# B: 5, finish 11
# D: max(11,7)=11, finish 13
# F: max(5,11)=11, finish 14
# E: 13, finish 16
# H: 13, finish 17
# I: 13, finish 19
# G: max(16,14)=16, finish 20
# Critical path: A->B->D->I=19 or A->B->D->E->G=20
# With 2 workers, let's schedule:
# W1: A(0-5), B(5-11), D(11-13), E(13-16), G(16-20)
# W2: C(0-7), F(11-14), H(13-17), I(13-19)
# Wait, F needs A,B done (11), H needs D done (13), I needs D done (13)
# W1: A(0-5), B(5-11), D(11-13), E(13-16), G(16-20)
# W2: C(0-7), [idle 7-11], F(11-14), [idle 14-17 or do H/I]
# Actually W2 after F(14): H(14-18) or I(14-20)
# W2: C(0-7), F(11-14), I(14-20) -- but I needs D done at 13, ok
# But H(13) could start at 13... W2 is busy with F(11-14), W1 busy with D(11-13) then E(13-16)
# H can go on W2 after F: W2: C(0-7), F(11-14), H(14-18), then I needs to go somewhere
# W1: ..., E(13-16), G(16-20) -- I(6hrs) where?
# W1 after G at 20, I at 20-26? No.
# W2 after H at 18, I at 18-24? But I could start at 13.
# Let me try: W2: C(0-7), I(13-19), ... wait need to fit F,H too
# W2: C(0-7), [7-11 idle], F(11-14), H(14-18)
# W1: A(0-5), B(5-11), D(11-13), I(13-19), ... E(19-22), G(22-26)? Too long.
# W1: A(0-5), B(5-11), D(11-13), E(13-16), G(16-20)
# W2: C(0-7), F(11-14), I(13-19)? F ends 14, can't start I at 13 on same worker
# W2: C(0-7), H(13-17), I(17-23)? Too long
# W2: C(0-7), I(13-19), H(19-23)? 
# Then F? F needs to be on W1 somewhere. W1 has E(13-16), so F(11-13)? F takes 3hrs, 11-14 overlaps with D.
# Hmm. W1: A(0-5), B(5-11), D(11-13), F(13-16)... wait F needs A,B (done by 11). 
# W1: A(0-5), B(5-11), D(11-13), F(13-16), G(16-20)  -- but G needs E done
# E needs to finish before G. E takes 3hrs starting at 13 earliest.
# W2: C(0-7), E(13-16), ... E needs D done at 13. 
# W1: A(0-5), B(5-11), D(11-13), F(13-16), G(16-20)
# W2: C(0-7), E(13-16), H(16-20), I(13?)
# Wait I needs D(13). W2: C(0-7), I(13-19)... then E? E(19-22) too late for G.
# W2: C(0-7), E(13-16), I(16-22)
# W1: A(0-5), B(5-11), D(11-13), F(13-16), G(16-20), H(20-24)? H available at 13.
# Total: 24? That's worse.
# Back to: W1: A(0-5), B(5-11), D(11-13), E(13-16), G(16-20)
# W2: C(0-7), F(11-14), H(14-18), I(18-24)? I available at 13 but starts 18. Total 24.
# Or W2: C(0-7), F(11-14), I(14-20). Total max(20,20)=20. H?
# H(13) needs a slot. W1 busy 13-16(E), W2 busy 11-14(F) then 14-20(I).
# H on W1 after E: W1: ...E(13-16), H(16-20), G(20-24). Total 24.
# Or W1: ...E(13-16), G(16-20). H has to go after on some worker.
# W2: ...I(14-20), H(20-24). Total 24.
# Can we do H in parallel? W1: D(11-13), H(13-17)? Then E,G later.
# W1: A(0-5), B(5-11), D(11-13), H(13-17), E(17-20), G(20-24). But E needs D(13) ok. G needs E,F.
# That's 24 again. Hmm.
# What if we skip putting H anywhere nice:
# W1: A(0-5), B(5-11), D(11-13), E(13-16), G(16-20)
# W2: C(0-7), H(13-17), F(17-20), I(20-26)? F available at 11 but delayed. Total 26 worse.
# W2: C(0-7), F(11-14), H(14-18), I(18-24). Total 24.
# W2: C(0-7), I(13-19), F(19-22)? F available 11. G needs F done: G can't start until 22. Bad.
# Seems like 20 is achievable if we drop H somehow... but H must be done.
# W1: A(0-5), B(5-11), D(11-13), E(13-16), G(16-20)  -- finishes 20
# W2: C(0-7), H(13-17), I(13?)  -- can't do H and I simultaneously on one worker
# W2: C(0-7), F(11-14), H(14-18), I(18-24) -- 24
# W2: C(0-7), I(13-19), H(19-23) -- 23
# W2: C(0-7), H(13-17), I(17-23) -- 23
# W2: C(0-7), H(13-17), F(17-20), I(20-26) -- 26
# W2: C(0-7), F(11-14), I(14-20), H(20-24) -- 24
# Min so far: 23
# Can we do better? Try different W1:
# W1: C(0-7), B(?) -- B needs A. So A must be on W2.
# W2: A(0-5), ... W1: C(0-7), ...
# W2: A(0-5), B(5-11), D(11-13), E(13-16), G(16-20)
# W1: C(0-7), F(11-14), H(14-18), I(18-24) -- same, 24
# W1: C(0-7), H(13-17), I(17-23) -- 23
# W1: C(0-7), I(13-19), H(19-23) -- 23
# Try: W1: A(0-5), B(5-11), F(11-14), D(?) -- D needs B,C. C on W2.
# W2: C(0-7), D(11-13) -- D needs B(11) and C(7), so 11. 
# W1: A(0-5), B(5-11), F(11-14), G(?), need E done
# W2: C(0-7), D(11-13), E(13-16), H(16-20), I(20-26)
# W1: A(0-5), B(5-11), F(11-14), G(16-20) -- G needs E(16) and F(14), starts 16
# Total: max(20, 26) = 26. Worse.
# W2: C(0-7), D(11-13), E(13-16), I(16-22), H(22-26) -- 26
# W2: C(0-7), D(11-13), H(13-17), I(17-23), E(23-26) -- G needs E, starts 26, ends 30. No.
# W2: C(0-7), D(11-13), E(13-16), I(16-22)
# W1: ..., F(11-14), G(16-20), H(20-24). Total 24. Hmm still 24+.
# Let me try: 
# W1: A(0-5), B(5-11), D(11-13), H(13-17), I(17-23)
# W2: C(0-7), F(11-14), E(14-17)? E needs D(13) ok. G(17-21)
# Wait E needs D done(13), starts 14 ok. G needs E(17) and F(14). Starts 17.
# W2: C(0-7), F(11-14), E(14-17), G(17-21). Total max(23,21)=23.
# Or: W2: C(0-7), E(13-16), F(16-19)? F available at 11. G needs F(19),E(16). G(19-23).
# W1: A(0-5), B(5-11), D(11-13), H(13-17), I(17-23). Total 23.
# Or: W2: C(0-7), F(11-14), E(14-17), G(17-21), and W1 finishes 23. Total 23.
# Can we get 22?
# W1: A(0-5), B(5-11), D(11-13), I(13-19), H(19-23) -- 23
# W1: A(0-5), B(5-11), D(11-13), H(13-17), E(17-20), G(20-24) -- 24
# W1: A(0-5), B(5-11), D(11-13), E(13-16), H(16-20), I(20-26) -- 26
# W1: A(0-5), B(5-11), D(11-13), I(13-19)
# W2: C(0-7), F(11-14), E(14-17), G(17-21), H(21-25)? No, H available at 13.
# W2: C(0-7), H(13-17), F(17-20), E(20-23), G(23-27)? worse.
# W2: C(0-7), E(13-16), F(16-19), G(19-23), H... on W1 after I(19): H(19-23). Total 23.
# W2: C(0-7), F(11-14), E(14-17), H(17-21), G(21-25). Total max(19,25)=25.
# Try to get G earlier:
# W2: C(0-7), F(11-14), E(13?)-- E needs D. If D finishes 13 on W1. E on W2 can start 14 (after F? no, parallel with F?)
# No, one worker. W2: C(0-7), E(13-16), G(16-20)... but G needs F too. F not done.
# W2: C(0-7), F(11-14), E(14-17), G(17-21)
# W1: A(0-5), B(5-11), D(11-13), H(13-17), I(17-23). Total 23.
# Or W1: A(0-5), B(5-11), D(11-13), I(13-19), H(19-23). Total 23.
# Seems 23 is the minimum. But wait:
# W1: C(0-7), A(7-12)? No, A has no prereqs, can start at 0.
# Both workers start immediately:
# W1: A(0-5), C(5-12)? C has no prereqs. B needs A(5).
# W2: C(0-7), A(7-12)? Same issue.
# W1: A(0-5), B(5-11), D(11-13), ...
# W2: C(0-7), ...
# This is the only sensible start. A and C in parallel.
# I believe the answer is 23.
# Hmm wait, let me reconsider. Maybe:
# W1: A(0-5), B(5-11), F(11-14), ... 
# W2: C(0-7), D(11-13), E(13-16), G(16-20), H(20-24), I(24-30)? No way.
# W2: C(0-7), D(11-13)... D needs B(11). ok.
# W2: C(0-7), D(11-13), E(13-16), H(16-20), I(20-26)
# W1: A(0-5), B(5-11), F(11-14), G(16-20)... G needs E(16),F(14). starts 16.
# W1: ... G(16-20), I? I needs D(13). W1: G(16-20), I(20-26). Total 26.
# Or W1: A(0-5), B(5-11), F(11-14), I(14-20), G(20-24). G needs E. E done 16 on W2. F done 14. ok 20>=16. Total max(20 or 26, 24)
# W2: C(0-7), D(11-13), E(13-16), H(16-20). Total max(20, 20)=20? 
# Wait: W1: A(0-5), B(5-11), F(11-14), I(14-20). Total W1=20.
# W2: C(0-7), D(11-13), E(13-16), H(16-20). Total W2=20.
# G needs E(16) and F(14). G starts at max(16, end of worker). 
# G(4hrs) needs to go somewhere after 16. W2 finishes H at 20. W1 finishes I at 20.
# G on W1: I(14-20), G(20-24). Total 24.
# G on W2: H(16-20), G(20-24). Total 24.
# Hmm 24.
# But earlier I had 23 with:
# W1: A(0-5), B(5-11), D(11-13), H(13-17), I(17-23)
# W2: C(0-7), F(11-14), E(14-17), G(17-21)
# Total max(23, 21) = 23. Let me verify this schedule:
# F needs A(5),B(11) -> starts 11 on W2 after C(7), idle 7-11. F: 11-14. ✓
# E needs D(13) -> starts 14 (after F on W2). D done 13 on W1. ✓ 
# G needs E(17),F(14) -> starts 17. ✓
# H needs D(13) -> starts 13 on W1. ✓
# I needs D(13) -> starts 17 on W1 (after H). ✓
# All jobs scheduled. Total: 23. ✓
# Can we do 22? The critical path without resource constraints is 20 (A-B-D-E-G).
# With 2 workers we also need H(4) and I(6) after D(13). That's 10 more hours of work after D.
# On W1 after D(13): 10 hours -> finishes 23. On critical path E+G = 7 hours.
# So one worker handles E+G (7hrs from 13 = 20), other handles H+I (10hrs from 13 = 23).
# F(3hrs) also needs to fit after 11. It's on the E+G worker: F(11-14), E(14-17), G(17-21).
# That adds 3 more hours but E couldn't start until 14 anyway (F occupies 11-14).
# Without F constraint, E starts 13, G starts 16, finishes 20. With F: E starts 14, G starts 17, finishes 21.
# H+I on other worker: 13-17, 17-23. Total 23.
# Could we put F on the H+I worker? W1: D(11-13), F(13-16), H(16-20), I(20-26). Total 26. Worse.
# Or W1: D(11-13), H(13-17), F(17-20), I(20-26). 26. Worse.
# Or W1: D(11-13), I(13-19), H(19-23), and F on W2.
# W2: C(0-7), F(11-14), E(14-17), G(17-21). W1: 23. Same.
# So 23 it is.

# H2: Constraint satisfaction
# People: Ana, Ben, Cy, Dee, Eli, Fay, Gus - slots 1-7
# Constraints:
# 1. |Cy - Gus| != 1
# 2. |Ana - Dee| != 1
# 3. |Dee - Fay| = 3
# 4. |Cy - Ben| != 1
# 5. |Ben - Fay| != 1
# 6. Cy not in {1, 7}
# 7. |Ana - Cy| != 1
# 8. |Gus - Ana| = 3
# 9. Ana < Eli

# From 3: Dee and Fay are 3 apart: (1,4),(2,5),(3,6),(4,7),(5,2),(4,1),(6,3),(7,4)
# From 8: Gus and Ana are 3 apart: same pairs
# Let me try systematically.
# Ana and Gus: |A-G|=3. Pairs: (1,4),(4,1),(2,5),(5,2),(3,6),(6,3),(4,7),(7,4)
# Dee and Fay: |D-F|=3. Same type of pairs.
# Cy in {2,3,4,5,6}.

# Let me try Ana=1, Gus=4:
# Dee,Fay 3 apart from remaining {2,3,5,6,7} + Ben,Cy,Dee,Eli,Fay
# Slots used: 1=Ana, 4=Gus. Remaining slots: 2,3,5,6,7 for Ben,Cy,Dee,Eli,Fay.
# |Dee-Fay|=3: possible from {2,3,5,6,7}: (2,5),(5,2),(7,4)no-4taken. So Dee,Fay in {(2,5),(5,2)}.
# Case: Dee=2, Fay=5. Check |Ana-Dee|=|1-2|=1. Violates constraint 2. Skip.
# Case: Dee=5, Fay=2. |Ana-Dee|=|1-5|=4. OK. |Ben-Fay|!=1: Ben!=1(taken),3. 
# Remaining slots for Ben,Cy,Eli: {3,6,7}. Ben not 3 (|Ben-Fay|=|3-2|=1). Ben in {6,7}.
# Cy in {2,3,4,5,6} and not 7. From remaining {3,6,7}: Cy in {3,6}.
# |Ana-Cy|!=1: |1-Cy|!=1, Cy!=2. OK for 3,6.
# |Cy-Ben|!=1. |Cy-Gus|!=1: |Cy-4|!=1, Cy!=3,5. So Cy!=3. Cy=6.
# Then Ben,Eli in {3,7}. |Cy-Ben|!=1: |6-Ben|!=1, Ben!=5,7. Ben!=7. Ben=3.
# But Ben!=3 (from |Ben-Fay|=|3-2|=1). Contradiction. 
# Ben=3 violates Ben-Fay. So no solution here.
# Wait: Ben in {6,7} and Cy in {3,6}. If Cy=6, remaining {3,7} for Ben,Eli. Ben in {6,7} -> Ben=7.
# |Cy-Ben|=|6-7|=1. Violates constraint 4. 
# If Cy=3: |Cy-Gus|=|3-4|=1. Violates constraint 1. 
# Dead end for Ana=1, Gus=4, Dee=5, Fay=2.

# Ana=2, Gus=5:
# Remaining: {1,3,4,6,7} for Ben,Cy,Dee,Eli,Fay.
# |Dee-Fay|=3 from {1,3,4,6,7}: (1,4),(4,1),(4,7),(7,4). 
# Case Dee=1,Fay=4: |Ana-Dee|=|2-1|=1. Violates 2.
# Case Dee=4,Fay=1: |Ana-Dee|=|2-4|=2. OK. |Ben-Fay|!=1: |Ben-1|!=1, Ben!=2(taken). Ben in {3,6,7}.
# Remaining for Ben,Cy,Eli: {3,6,7}. Cy not in {1,7}: Cy in {3,6}.
# |Ana-Cy|!=1: |2-Cy|!=1, Cy!=1,3. Cy=6.
# |Cy-Gus|=|6-5|=1. Violates 1. Dead end.
# Case Dee=4,Fay=7: |Ana-Dee|=|2-4|=2 OK. |Ben-Fay|=|Ben-7|!=1, Ben!=6.
# Remaining {1,3,6} for Ben,Cy,Eli. Ben!=6, so Ben in {1,3}.
# Cy not in {1,7}: Cy in {3,6}. |Ana-Cy|!=1: Cy!=1,3. Cy=6.
# |Cy-Gus|=|6-5|=1. Violates 1. Dead end.
# Case Dee=7,Fay=4: |Ana-Dee|=|2-7|=5 OK. |Ben-Fay|=|Ben-4|!=1, Ben!=3,5(taken).
# Remaining {1,3,6} for Ben,Cy,Eli. Ben!=3, Ben in {1,6}.
# Cy not in {1,7}: Cy in {3,6}. |Ana-Cy|!=1: Cy!=1,3. Cy=6.
# |Cy-Gus|=|6-5|=1. Violates 1.
# If Cy=3: |Ana-Cy|=|2-3|=1. Violates 7. Dead end for Ana=2,Gus=5.

# Ana=3, Gus=6:
# Remaining: {1,2,4,5,7} for Ben,Cy,Dee,Eli,Fay.
# |Dee-Fay|=3: (1,4),(4,1),(2,5),(5,2),(4,7),(7,4).
# Cy not in {1,7}: Cy in {2,4,5}. |Ana-Cy|!=1: |3-Cy|!=1, Cy!=2,4. Cy=5.
# |Cy-Gus|=|5-6|=1. Violates 1. Dead end.

# Ana=4, Gus=1:
# Remaining: {2,3,5,6,7} for Ben,Cy,Dee,Eli,Fay.
# |Dee-Fay|=3: (2,5),(5,2),(3,6),(6,3),(7,4)no. So (2,5),(5,2),(3,6),(6,3).
# Cy not in {1,7}: Cy in {2,3,5,6}. |Ana-Cy|!=1: |4-Cy|!=1, Cy!=3,5. Cy in {2,6}.
# |Cy-Gus|=|Cy-1|!=1: Cy!=2. Cy=6.
# |Cy-Ben|!=1: |6-Ben|!=1, Ben!=5,7.
# Remaining {2,3,5,7} for Ben,Dee,Eli,Fay (Cy=6). Ben in {2,3} (not 5,7).
# Case Dee=2,Fay=5: |Ana-Dee|=|4-2|=2 OK. |Ben-Fay|=|Ben-5|!=1. Ben!=4(taken). Ben in {2,3} but Dee=2. Ben=3.
# |Ben-Fay|=|3-5|=2 OK. Eli=7. Ana=4 < Eli=7 ✓.
# Check all: 1=Gus,2=Dee,3=Ben,4=Ana,5=Fay,6=Cy,7=Eli.
# 1.|Cy-Gus|=|6-1|=5 ✓ 2.|Ana-Dee|=|4-2|=2 ✓ 3.|Dee-Fay|=|2-5|=3 ✓
# 4.|Cy-Ben|=|6-3|=3 ✓ 5.|Ben-Fay|=|3-5|=2 ✓ 6.Cy=6 ✓ 7.|Ana-Cy|=|4-6|=2 ✓
# 8.|Gus-Ana|=|1-4|=3 ✓ 9.Ana=4<Eli=7 ✓. ALL PASS!
# Answer: Gus, Dee, Ben, Ana, Fay, Cy, Eli

# H3:
# a = [f(10) for f in make()] -- closure over i, i=2 after loop. All return 10+2=12. a=[12,12,12]
# b = add(1) -> [1], c = add(2,[]) -> [2], d = add(3) -> [1,3] (same default list as b)
# b is d -> True (same object)
# print(b, c, d, b is d) -> [1, 3] [2] [1, 3] True
# g is a generator. first = [0,1,4,9]. second = [] (exhausted).
# m = {"b":1,"a":2}, m["c"]=0, m["b"]=5 -> {"b":5,"a":2,"c":0}
# list(m) = ["b","a","c"]. sum = 5+2+0=7.
# words = sorted(["pear","Fig","apple","kiwi"], key=len)
# len: pear=4, Fig=3, apple=5, kiwi=4. sorted by len: Fig(3), pear(4), kiwi(4), apple(5).
# Stable sort: ["Fig","pear","kiwi","apple"]... wait original order: "pear","Fig","apple","kiwi"
# By len: Fig=3, pear=4, apple=5, kiwi=4. So sorted: Fig(3), pear(4), kiwi(4), apple(5).
# Wait: pear(4) comes before kiwi(4) in original, so stable sort keeps that order.
# words = ['Fig', 'pear', 'kiwi', 'apple']
# round(0.5)=0, round(1.5)=2, round(2.5)=2, round(-0.5)=0 (banker's rounding)
# "abcdef"[4:1:-2]: start 4='e', step -2: indices 4,2 -> 'ec'
# [1,2,3][::-1] = [3,2,1], [1:] = [2,1]
# 7//-2 = -4 (floor division)
# -7%3 = 2

# H4:
# Weighted = input*1 + cache_write*2 + cache_read*0.1 + output*5
# R1: 12 + 82400 + 0 + 1550 = 83962
# R2: 4 + 3700 + 4120 + 475 = 8299
# R3: 6 + 4480 + 4305 + 3600 = 12391
# R4: 3 + 1920 + 4529 + 300 = 6752
# R5: 9 + 30600 + 4625 + 7400 = 42634
# R6: 2 + 960 + 6155 + 175 = 7292
# R7: 5 + 6240 + 6203 + 4450 = 16898
# R8: 7 + 1540 + 6515 + 1200 = 9262
# Total = 83962+8299+12391+6752+42634+7292+16898+9262
# = 83962+8299 = 92261
# +12391 = 104652
# +6752 = 111404
# +42634 = 154038
# +7292 = 161330
# +16898 = 178228
# +9262 = 187490

ANSWERS = {
    "h1": 23,
    "h2": ["Gus", "Dee", "Ben", "Ana", "Fay", "Cy", "Eli"],
    "h3": [
        "[12, 12, 12]",
        "[1, 3] [2] [1, 3] True",
        "[0, 1, 4, 9] []",
        "['b', 'a', 'c'] 7",
        "['Fig', 'pear', 'kiwi', 'apple']",
        "0 2 2 0",
        "ec [2, 1] -4 2",
    ],
    "h4": 187490,
}
