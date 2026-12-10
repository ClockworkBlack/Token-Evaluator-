import json, sys, time

def solve_mitm(nums, target):
    n = len(nums)
    h = n // 2
    A = nums[:h]
    B = nums[h:]
    sa = [(0, 0)]
    for i, a in enumerate(A):
        sa += [(s + a, m | (1 << i)) for s, m in sa]
    D = {}
    for s, m in sa:
        D[s] = m
    del sa
    sb = [(0, 0)]
    for j, b in enumerate(B):
        sb += [(s + b, m | (1 << j)) for s, m in sb]
    for s, m in sb:
        need = target - s
        if need in D:
            mA = D[need]
            res = [i for i in range(h) if mA >> i & 1] + [h + j for j in range(len(B)) if m >> j & 1]
            return res
    return None

def run(k, limit):
    inst = json.load(open("p1/level%d.json" % k))
    t0 = time.time()
    res = solve_mitm(inst["numbers"], inst["target"])
    if res is None:
        print("level", k, "no solution (mitm)")
        return
    if not res:
        print("level", k, "empty only")
        return
    json.dump({"indices": res}, open("p1/solution_level%d.json" % k, "w"))
    print("level", k, "solved in", round(time.time() - t0, 1), "s")

if __name__ == "__main__":
    for k in map(int, sys.argv[1:]):
        run(k, 0)
