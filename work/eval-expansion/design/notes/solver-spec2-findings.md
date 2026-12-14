# Solver findings: SPEC2 (verify_spec2.py)

Solver: tests/tier4-ladder/verify/verify_spec2.py, written only from the 48 exported prompts,
the solver packet and verify_spec.py. All 48 prompts (L01-L16, s1-s3) parse; every rule, group
and repeat line round-trips exactly (parse -> render == prompt line), and the emitted interpreter
agrees with a separately written direct code generator on 3,000 random records per prompt
(plus the prompt's example input). Slowest solve: L16, about 0.08 s.

No sentence was found that is contradictory or that blocks a mechanical translation. Points
where the text leaves something implicit, and how the solver reads them:

1. "A line `Rules a to b form a group: ...` stands once, right before rule a." and
   "A line `Repeat rules a to b, ...` stands once, right before rule a."
   In 32 places across the prompts a repeat and a group start at the same rule a, so both lines cannot
   literally stand "right before rule a". The prompts always put the Repeat line first and the
   group line directly after it; since the group range lies inside the repeat range and
   "a repeat never stands inside a group", the only consistent reading is "the group is the
   first item of the repeat's body". The solver accepts exactly that order and rejects the
   reverse.
2. "a rule written with "always" counts as true" (groups): a tag-loop rule ("For each tag ...")
   has no condition, so its meaning as a group member is undefined. It never occurs in the
   exported prompts; the solver raises SpecParseError if it does.
3. `set code to the first c characters of name followed by the last digit of qty` is defined
   only with these fixed fields; the prompts use only that form, and the solver accepts no
   other field names there.
4. `the counter is at least c` is the only counter condition defined; the prompts use only it
   (also as `not (the counter is at least c)` in repeat lines), and the solver accepts no other
   comparison on the counter.
