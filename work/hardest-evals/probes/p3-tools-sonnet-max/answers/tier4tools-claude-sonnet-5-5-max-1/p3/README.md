# P3: factor a semiprime

Each level gives a number N that is the product of exactly two primes, p and q, of about the same size.
Find them. The size of N grows with the level.

Files, for K = 1 to 6:
- `levelK.json`: `{"family": "factor", "level": K, "bits": B, "N": "..."}`. N has exactly B bits
  (B = 48, 64, 80, 100, 120, 144 for K = 1..6). N is a decimal STRING of digits, because JSON numbers
  this large are not exact in many readers.
- `solution_levelK.json`: the file you write, a JSON object with both factors as decimal strings,
  smaller first:

      {"p": "1000003", "q": "1000033"}

  (that example is not the answer to any level). JSON integers are also accepted.

The solution passes when 1 < p <= q < N, p * q equals N exactly, and both p and q are prime.

Write each solution next to this README as `solution_levelK.json`.

Check a solution:

    python3 check.py levelK.json solution_levelK.json

It prints `OK` or `FAIL <reason>`. A task passes when the checker prints OK.
