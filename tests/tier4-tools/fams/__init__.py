"""Family modules of the tier4tools suite (one per family, P1..P4). See build4t.py for the interface."""
import importlib

MODULES = ("p1_subset", "p2_pack", "p3_factor", "p4_latin")
REQUIRED = ("NAME", "DIR", "TITLE", "LEVELS", "generate", "verify", "wrong", "readme", "check_source")


def load(names=MODULES):
    """Import the family modules in order. Raises ImportError (missing module) or AttributeError (incomplete interface)."""
    out = []
    for n in names:
        m = importlib.import_module(__name__ + "." + n)
        for a in REQUIRED:
            if not hasattr(m, a):
                raise AttributeError("fams.%s has no %s" % (n, a))
        out.append(m)
    return out
