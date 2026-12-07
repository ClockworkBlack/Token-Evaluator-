"""Small confirmations for statements made in REVIEW.md."""
import os, re, time, itertools, unicodedata, datetime as dt
from decimal import Decimal

os.environ["TZ"] = "EST5"; time.tzset()
print("TZ=EST5 .astimezone() offset:", dt.datetime.fromisoformat("2027-03-14T09:12:44+05:30").astimezone().utcoffset(),
      "| July:", dt.datetime.fromisoformat("2027-07-14T09:12:44+05:30").astimezone().utcoffset())

def brute(bad, n=9):
    return sum(1 for t in itertools.product("ABC", repeat=n)
               if not any(b in "".join(t) for b in bad) and t[0] != t[-1])
print("B3 key", brute(("AA", "BCB", "ACB")), "| BAB for BCB", brute(("AA", "BAB", "ACB")), "| BCA for ACB", brute(("AA", "BCB", "BCA")))

draft2 = "Tokens are not free. Our plan sets a cap. Keep one small budget in mind. Each run must end with room left. " \
         "Now we log cost, time, speed, and use. So stop early when the daily limit draws near."
print("D3 uncounted short-word draft:", len(re.findall(r"[A-Za-z]", draft2)), "letters,", len(draft2.split()), "words")

def slug_marks(t):
    s = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")
def slug_ascii_ignore(t):
    s = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")
def slug_unicode_alnum(t):
    s = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()
    return re.sub(r"[\W_]+", "-", s).strip("-")
for t in ("Crème Brûlée", "Straße", "a–b", "Łódź", "snake_case name", "ﬁne ½ cup"):
    print("  %-18r marks+ascii-regex=%-18r ascii-ignore=%-18r unicode-alnum=%r" % (t, slug_marks(t), slug_ascii_ignore(t), slug_unicode_alnum(t)))
try:
    Decimal(250) * 7.5
except TypeError as e:
    print("Decimal * float:", e)
print("P(Bin(6,0.5) outside 2..4) =", 14 / 64)
