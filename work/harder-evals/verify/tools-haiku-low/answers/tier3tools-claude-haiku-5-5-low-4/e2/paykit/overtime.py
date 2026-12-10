"""Overtime split."""


def split(lengths, threshold):
    """For shift lengths in work order, the overtime seconds of each shift: every second after the
    running total reaches `threshold` is overtime."""
    out = []
    total = 0
    for s in lengths:
        regular = max(0, min(s, threshold - total))
        out.append(s - regular)
        total += s
    return out
