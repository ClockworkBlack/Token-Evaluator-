"""Plain-text report."""
from .rank import rank_earners


def format_report(result):
    """One line per worker in rank order (see README)."""
    lines = []
    for name in rank_earners(result):
        row = result[name]
        lines.append("{:<20}{:>8}{:>10}".format(name, row["hours"], row["pay"]))
    return "\n".join(lines)
