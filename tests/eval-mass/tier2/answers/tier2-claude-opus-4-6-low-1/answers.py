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
        elif s[i] == '*' and i+1 < len(s) and s[i+1] == '*':
            tokens.append(('OP', '**'))
            prev_type = 'op'
            i += 2
        elif s[i] == '/' and i+1 < len(s) and s[i+1] == '/':
            tokens.append(('OP', '//'))
            prev_type = 'op'
            i += 2
        elif s[i] in '+-' and prev_type not in ('num', 'rparen'):
            tokens.append(('UNARY', s[i]))
            prev_type = 'op'
            i += 1
        elif s[i] in '+-*/%':
            tokens.append(('OP', s[i]))
            prev_type = 'op'
            i += 1
        elif s[i].isdigit():
            j = i
            while j < len(s) and s[j].isdigit():
                j += 1
            if j < len(s) and s[j] == '.':
                j += 1
                if j >= len(s) or not s[j].isdigit():
                    raise ValueError("Bad number")
                while j < len(s) and s[j].isdigit():
                    j += 1
                tokens.append(('NUM', float(s[i:j])))
            else:
                tokens.append(('NUM', int(s[i:j])))
            prev_type = 'num'
            i = j
        else:
            raise ValueError(f"Unexpected char: {s[i]}")
    return tokens

def _parse_expr(tokens, pos):
    return _parse_add(tokens, pos)

def _parse_add(tokens, pos):
    pos, left = _parse_mul(tokens, pos)
    while pos < len(tokens) and tokens[pos] == ('OP', '+') or pos < len(tokens) and tokens[pos] == ('OP', '-'):
        op = tokens[pos][1]
        pos, right = _parse_mul(tokens, pos+1)
        left = left + right if op == '+' else left - right
    return pos, left

def _parse_mul(tokens, pos):
    pos, left = _parse_unary(tokens, pos)
    while pos < len(tokens) and tokens[pos][0] == 'OP' and tokens[pos][1] in ('*', '/', '//', '%'):
        op = tokens[pos][1]
        pos, right = _parse_unary(tokens, pos+1)
        if op == '*': left = left * right
        elif op == '/':
            if right == 0: raise ZeroDivisionError
            left = left / right
        elif op == '//':
            if right == 0: raise ZeroDivisionError
            left = left // right
        else:
            if right == 0: raise ZeroDivisionError
            left = left % right
    return pos, left

def _parse_unary(tokens, pos):
    if pos < len(tokens) and tokens[pos][0] == 'UNARY':
        op = tokens[pos][1]
        pos, val = _parse_unary(tokens, pos+1)
        return pos, -val if op == '-' else val
    return _parse_power(tokens, pos)

def _parse_power(tokens, pos):
    pos, base = _parse_atom(tokens, pos)
    if pos < len(tokens) and tokens[pos] == ('OP', '**'):
        pos, exp = _parse_unary(tokens, pos+1)  # right-assoc via unary which recurses
        base = base ** exp
    return pos, base

def _parse_atom(tokens, pos):
    if pos >= len(tokens):
        raise ValueError("Unexpected end")
    t = tokens[pos]
    if t[0] == 'NUM':
        return pos+1, t[1]
    if t[0] == 'LPAREN':
        pos, val = _parse_expr(tokens, pos+1)
        if pos >= len(tokens) or tokens[pos][0] != 'RPAREN':
            raise ValueError("Missing )")
        return pos+1, val
    raise ValueError("Unexpected token")

# H1: Critical path analysis with 2 workers
# Dependencies: A(5), B(6,A), C(7), D(2,B,C), E(3,D), F(3,A,B), G(4,E,F), H(4,D), I(6,D)
# Earliest starts: A=0,C=0, B=5(A), D=max(11,7)=11, F=max(5,11)=11, E=13, H=11, I=11, G=max(16,14)=16
# Earliest finishes: A=5,C=7,B=11,D=13,F=14,E=16,H=15,I=17,G=20
# With 2 workers, need to schedule. Critical path: A->B->D->E->G = 5+6+2+3+4=20
# Can we do 20? W1: A(0-5),B(5-11),D(11-13),E(13-16),G(16-20) W2: C(0-7),F(11-14),H(13-17) or I(13-19)
# Wait, I takes 6, so I finishes at 17 or 19. Let me check: W2: C(0-7), then idle 7-11, F(11-14), I(14-20) or H(14-18)
# Actually W2: C(0-7), idle til 11, H(11-15), I(15-21)? No I needs D done at 13.
# W2: C(0-7), wait, F(11-14), H(14-18), but I(?) needs to fit. I=6hrs after D(13). 
# W1: A,B,D,E,G = 0-5,5-11,11-13,13-16,16-20. W2: C(0-7),F(11-14),I(14-20),H? H needs after 13, but W2 busy 14-20. 
# H on W1? W1 busy 16-20 with G. H(13-17) conflicts with E(13-16) and G(16-20). 
# Rearrange: W1: A,B,D,I(13-19),G(19-23)? Too long.
# W1: A,B,D,H(13-17),G(17-21)? G needs E done. E not scheduled yet.
# W1: A,B,D,E(13-16),G(16-20). W2: C(0-7),F(11-14),H(14-18),I(18-24)? No I needs D@13, starts 18, fine. But 24 is bad.
# W2: C(0-7), F(11-14), I(14-20). H on W1 after G? H(20-24) no.
# W2: C(0-7), H(13-17), I(17-23)? Still 23.
# Hmm. Let me reconsider. W1: A,B,D,E,G=20. W2: C, then {F,H,I}=3+4+6=13 hrs, starting at max(7,prerequisite).
# F needs A,B done (11). H needs D(13). I needs D(13).
# W2: C(0-7), F(11-14), H(14-18), I(18-24) -> 24
# W2: C(0-7), H(13-17), I(17-23), F somewhere? F(11-13)? F=3hrs, 11-14. Conflicts with H(13-17).
# W2: C(0-7), I(13-19), F(19-22)? -> 22
# W2: C(0-7), F(11-14), I(14-20) -> 20. H where? H on W1 somehow.
# W1: A(0-5),B(5-11),D(11-13),H(13-17)... then E(17-20),G(20-24). Nope.
# W1: A(0-5),B(5-11),D(11-13),E(13-16),H(16-20),G(20-24). No good.
# Can we do: W1: C(0-7),D(11-13)... D needs B. B finishes 11 on W2?
# W2: A(0-5),B(5-11). W1: C(0-7), idle 7-11, D(11-13),E(13-16),G(16-20). W2: ...,F(11-14),H(14-18),I(18-24). 24.
# W2: A,B(0-11),F(11-14),I(14-20). W1: C(0-7),D(11-13),E(13-16),H(16-20),G(20-24). Still 24.
# W2: A,B,F(11-14),H(14-18). W1: C,D(11-13),I(13-19),E(19-22),G(22-26). Worse.
# W1: C,D,E,G = 7+wait4+2+3+4. W2: A,B,F,H,I.
# Seems like 20 is achievable: W1: A,B,D,E,G(0-20). W2: C(0-7),F(11-14),I(14-20). H?
# H needs D done(13). Both workers busy. H can go on W2 after I: (20-24). Or squeeze in.
# W2: C(0-7),F(11-14),H(14-18),I(18-24). -> 24
# W2: C(0-7),H(13-17),F(17-20),I(20-26). Worse.
# Is there a way to fit H? Maybe not in 20. Let's try other arrangements.
# W1: A,B,D,H(13-17),I(17-23). W2: C(0-7),F(11-14),E(14-17),G(17-21). -> 23. 
# W1: A,B,D,E(13-16),I(16-22). W2: C,F(11-14),H(14-18),G(18-22). G needs E(16) and F(14). G starts 18>=16. -> 22.
# W1: A,B,D,E(13-16),H(16-20). W2: C,F(11-14),I(14-20),G(20-24). G needs E(16),F(14). 20>=16. -> 24.
# W1: A,B,D,E,I(16-22). W2: C,F(11-14),H(14-18),G(18-22). -> 22.
# W1: A,B,D,E,H(16-20). W2: C,F(11-14),I(14-20),G(20-24). -> 24.
# W1: A,B,D,E,G(16-20). W2: C,F(11-14),H(14-18),I(18-24). -> 24.
# Hmm. 22 from: W1:A,B,D,E,I. W2:C,F,H,G.
# W2: C(0-7),F(11-14),H(14-18),G(18-22). Check G: needs E(16) and F(14). 18>=16. OK. -> 22.
# Can we do 21? W1:A,B,D,E(13-16),I(16-22). W2:C,F(11-14),G(16-20),H(20-24). -> 24.
# W2:C,H(13-17),F(17-20),G(20-24). -> 24.
# W1:A(0-5),B(5-11),F(11-14),E(??). E needs D. D not done.
# W1:C(0-7),A(7-12),B(12-18)... too late.
# W1:A,B,D,E,I=22. W2:C,F,H,G=22. That's 22.
# Can we try W1:A,B,F(11-14),D... D needs B(11) and C. If C on W2 finishes at 7, D can start at 11.
# But D on W1 at 14: W1:A,B,F,D(14-16),E(16-19),G(19-23). W2:C(0-7),H(16-20),I(16-22). -> 23.
# I think 22 might be optimal. Let me try once more.
# W1:A,B,D,H(13-17),E(17-20),G(20-24). W2:C,F(11-14),I(14-20). -> 24.
# W1:A,B,D,I(13-19),E(19-22),G(22-26). Bad.
# 22 seems to be the answer.

# H2: Constraint satisfaction
# People: Ana, Ben, Cy, Dee, Eli, Fay, Gus
# Let me try to solve by brute force reasoning.
# Constraints:
# 1. |Cy-Gus|!=1  2. |Ana-Dee|!=1  3. |Dee-Fay|=3  4. |Cy-Ben|!=1  5. |Ben-Fay|!=1
# 6. Cy not in {1,7}  7. |Ana-Cy|!=1  8. |Gus-Ana|=3  9. Ana < Eli

# From 3: Dee-Fay pairs: (1,4),(4,1),(2,5),(5,2),(3,6),(6,3),(4,7),(7,4)
# From 8: Gus-Ana pairs: same type, diff 3.

# Let me try Dee=1, Fay=4. Ana-Gus diff 3.
# Ana not adj Dee(1), so Ana not in 2. Ana-Gus=3.
# If Ana=3,Gus=6: Cy not adj Ana(3), so Cy not in {2,4}. Fay=4. Cy not in {1,7} so Cy in {5}(only left from {2,4,5,6,7} minus taken). Taken:1,4,3,6. Left:2,5,7 for Ben,Cy,Eli. Cy=5. Cy not adj Ben: Ben not in {4,6}=taken. Ben in {2,7}. Ben not adj Fay(4): Ben!=3(taken),5(taken). Ben=2 or 7. If Ben=2: adj Fay? |2-4|=2, ok. adj Cy? |2-5|=3, ok. Good. Eli=7. Ana(3)<Eli(7). Check: |Ana-Dee|=|3-1|=2!=1✓ |Cy-Gus|=|5-6|=1✗. Fail.
# If Ana=4: taken by Fay. Skip.
# If Ana=5,Gus=2: Cy not adj Ana(5), Cy not in {4,6}. Cy not in {1,7}. Taken:1,4,5,2. Cy in {3,6}\{4,6}={3}. Cy=3. Cy not adj Ben: Ben not in {2,4}. 2 taken. Ben in {6,7}. Ben not adj Fay(4): Ben!=3(taken),5(taken). Ben=6:|6-4|=2 ok. Ben=7:|7-4|=3 ok. 
# If Ben=6, Eli=7. Ana(5)<Eli(7)✓. |Cy(3)-Gus(2)|=1✗. Fail.
# If Ana=6,Gus=3: Taken:1,4,6,3. Cy not adj Ana(6): not 5,7. Cy not in{1,7}. Cy in {2,5}\{5,7}={2}. Cy=2. Not adj Ben: Ben not in {1,3}. 1,3 taken. Ben in {5,7}. Not adj Fay(4): Ben!=3,5. Ben=7. Eli=5. Ana(6)<Eli(5)? No. Fail.
# If Ana=7,Gus=4: Gus=Fay=4. No.

# Try Dee=2,Fay=5. Ana not adj Dee(2): Ana not in {1,3}.
# Ana-Gus=3. Ana in {4,5,6,7}\{2,5}={4,6,7}.
# Ana=4,Gus=7 or Gus=1. Ana=6,Gus=3 or 9(no). Ana=7,Gus=4.
# Ana=4,Gus=1: Cy not adj Ana(4): not {3,5}. Fay=5. Cy not in{1,7}. Taken:2,5,4,1. Cy in {3,6}\{3,5}={6}. Cy=6. Not adj Ben: Ben not in {5,7}. 5 taken. Ben in {3,7}\{7}... Ben=3 or 7. Not adj Fay(5): Ben!=4,6. Ben=3:|3-5|=2 ok. Ben=7:|7-5|=2 ok.
# Ben=3, Eli=7. Ana(4)<Eli(7)✓. |Cy(6)-Gus(1)|=5✓. |Cy(6)-Ben(3)|=3✓. |Ana(4)-Dee(2)|=2✓. All good!
# Order: 1=Gus,2=Dee,3=Ben,4=Ana,5=Fay,6=Cy,7=Eli.
# Verify all: 1.|Cy(6)-Gus(1)|=5✓ 2.|Ana(4)-Dee(2)|=2✓ 3.|Dee(2)-Fay(5)|=3✓ 4.|Cy(6)-Ben(3)|=3✓ 5.|Ben(3)-Fay(5)|=2✓ 6.Cy=6,not 1 or 7✓ 7.|Ana(4)-Cy(6)|=2✓ 8.|Gus(1)-Ana(4)|=3✓ 9.Ana(4)<Eli(7)✓. All pass!

# H3:
# a = [f(10) for f in make()] -> all lambdas capture i=2, so [12,12,12]
# b = add(1) -> [1], c = add(2,[]) -> [2], d = add(3) -> [1,3], b is d -> True
# first = [0,1,4,9], second = []
# m = {"b":5,"a":2,"c":0}, list(m)=["b","a","c"], sum=7
# words sorted by len: "Fig"(3),"pear"(4),"kiwi"(4),"apple"(5) - stable sort: ["Fig","pear","kiwi","apple"]
# round: 0,2,2,0 (banker's rounding)
# "abcdef"[4:1:-2] -> indices 4,2 -> "ec", [3,2,1][1:] -> [2,1], 7//-2=-4, -7%3=2

# H4:
# Weighted = sum(input*1 + cache_write*2 + cache_read*0.1 + output*5)
# R1: 12 + 82400 + 0 + 1550 = 83962
# R2: 4 + 3700 + 4120 + 475 = 8299
# R3: 6 + 4480 + 4305 + 3600 = 12391
# R4: 3 + 1920 + 4529 + 300 = 6752
# R5: 9 + 30600 + 4625 + 7400 = 42634
# R6: 2 + 960 + 6155 + 175 = 7292
# R7: 5 + 6240 + 6203 + 4450 = 16898
# R8: 7 + 1540 + 6515 + 1200 = 9262
# Total: 83962+8299+12391+6752+42634+7292+16898+9262
# = 83962+8299=92261, +12391=104652, +6752=111404, +42634=154038, +7292=161330, +16898=178228, +9262=187490

ANSWERS = {
    "h1": 22,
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
