"""Reviewer's own answers for D1-D3, checked against the rules as DESIGN.md states them."""
import json, re
from collections import OrderedDict

d1 = """
Release v2.14.0: Faster Startup And Dry Run
- Added a --dry-run flag.
- Fixed a crash on CSV files with a BOM.
- Improved startup time by 31%.
- Removed Python 3.7 support.
Signed-off-by: release-bot
""".strip("\n")
L = d1.split("\n")
head = L[0][len("Release v2.14.0: "):].split()
print("D1", len(L) == 6, L[0].startswith("Release v2.14.0: ") and 2 <= len(head) <= 6 and all(w[0].isupper() for w in head),
      [l.split()[1] for l in L[1:5]] == ["Added", "Fixed", "Improved", "Removed"], all(len(l) <= 72 for l in L[1:5]),
      d1.count("v2.14.0") == 1, d1.count("31%") == 1, not re.search(r"\b(very|simply|just)\b", d1, re.I) and "*" not in d1 and "`" not in d1,
      L[5] == "Signed-off-by: release-bot")
# hazards for a checker that is not pinned down
for t in ("CSV Crash Fix And Dry Run", "Faster Startup and a Dry Run", "Dry-Run Flag, Faster Startup", "BOM Fix, --dry-run, Faster Startup"):
    w = t.split()
    print("   title %-38r istitle=%-5s every-word-upper=%-5s" % (t, t.istitle(), all(x[0].isupper() for x in w)))
print("   substring trap: 'just' in 'Adjusted':", "just" in "Adjusted".lower(), "| 'very' in 'every':", "very" in "every")

d2 = """[
 {"id": 101, "title": "Autumn Rain Falls", "slug": "autumn-rain-falls", "words": 3},
 {"id": 103, "title": "Bright Morning Sky", "slug": "bright-morning-sky", "words": 3},
 {"id": 107, "title": "Cold Wind Blows", "slug": "cold-wind-blows", "words": 3},
 {"id": 109, "title": "Dark Clouds Roll", "slug": "dark-clouds-roll", "words": 3},
 {"id": 113, "title": "Faint Stars Glow", "slug": "faint-stars-glow", "words": 3},
 {"id": 127, "title": "Old Ships Sail At Dawn", "slug": "old-ships-sail-at-dawn", "words": 5}
]"""
a = json.loads(d2, object_pairs_hook=OrderedDict)
prime = lambda n: n > 1 and all(n % k for k in range(2, int(n ** 0.5) + 1))
ids = [o["id"] for o in a]; ts = [o["title"] for o in a]
allw = [w.lower() for t in ts for w in set(x.lower() for x in t.split(" "))]
print("D2", len(a) == 6, all(list(o) == ["id", "title", "slug", "words"] for o in a), all(type(i) is int and 100 < i < 200 and prime(i) for i in ids) and ids == sorted(set(ids)),
      [len(t.split(" ")) for t in ts] == [3, 3, 3, 3, 3, 5] and all(re.fullmatch(r"[A-Za-z]+( [A-Za-z]+)*", t) for t in ts),
      all(o["slug"] == o["title"].lower().replace(" ", "-") for o in a), all(o["words"] == len(o["title"].split(" ")) for o in a),
      not any("e" in t.lower() for t in ts), len(allw) == len(set(allw)), [t.lower() for t in ts] == sorted(t.lower() for t in ts),
      sum(o["words"] for o in a) == 20)
print("   primes 100..200:", [n for n in range(100, 201) if prime(n)])
print("   design's false primes all composite:", [(n, not prime(n)) for n in (111, 119, 133, 143, 161, 187)])

d3 = """
Tokens measure every request.
Our team watches spending daily.
Keeping a strict budget prevents waste.
Each model answers with different thinking depth.
Nobody likes surprises, limits, delays, or sudden stops.
So plan carefully and leave some room for tomorrow.
""".strip("\n")
L = d3.split("\n")
words = [w for l in L for w in l.split(" ") if w]
norm = [re.sub(r"[^a-z]", "", w.lower()) for w in words]
letters = len(re.findall(r"[A-Za-z]", d3))
print("D3", len(L) == 6, "".join(l[0] for l in L) == "TOKENS", [len(l.split()) for l in L] == [4, 5, 6, 7, 8, 9], len(set(norm)) == 39,
      all(l.endswith(".") for l in L) and d3.count(".") == 6, d3.count(",") == 3 and L[4].count(",") == 3, 160 <= letters <= 180,
      norm.count("budget") == 1 and "budget" in [re.sub(r"[^a-z]", "", w.lower()) for w in L[2].split()],
      not re.search(r"[^A-Za-z ,.'\-\n]", d3), "| letters =", letters, "avg %.2f" % (letters / 39))

# A second try at D3 that was built by counting letters word by word (first try above: 214; an uncounted short-word draft: 145)
d3b = """
Tokens are not free.
Our plan sets a cap.
Keep one small budget in mind.
Every session should finish with room left.
Now we log cost, time, speed, and use.
Sensible teams always pause before their weekly limit arrives.
""".strip("\n")
L = d3b.split("\n"); words = [w for l in L for w in l.split(" ") if w]
norm = [re.sub(r"[^a-z]", "", w.lower()) for w in words]; letters = len(re.findall(r"[A-Za-z]", d3b))
print("D3 second try", len(L) == 6, "".join(l[0] for l in L) == "TOKENS", [len(l.split()) for l in L] == [4, 5, 6, 7, 8, 9], len(set(norm)) == 39,
      all(l.endswith(".") for l in L) and d3b.count(".") == 6, d3b.count(",") == 3 and L[4].count(",") == 3, 160 <= letters <= 180,
      norm.count("budget") == 1 and "budget" in L[2].lower(), "| letters =", letters)
