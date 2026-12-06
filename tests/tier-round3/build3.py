#!/usr/bin/env python3
"""Round 3 tier tasks: work where nothing in the folder tells the model it is wrong.

Seven tasks in three kinds (deterministic; answers are computed here and kept outside the task folders):

  trap-*      3 short questions where the obvious one-line command gives a wrong number and the rule that
              makes it wrong is written in the data folder
  context-*   3 questions about a 75-file configuration repository whose rules are spread over several
              documents, two of which amend the main one
  pipeline    one 10-rule data pipeline; any rule applied wrongly changes the result

  python3 build3.py <folder>      writes <folder>/<task>/... and <folder>/expected.json
"""
import csv
import io
import json
import os
import random
import shutil
import sys
from decimal import ROUND_HALF_UP, Decimal

PROMPTS = {
    "trap-levels": "Count the log lines in data/app.log whose level is ERROR. Reply with the number only.",
    "trap-customers": "How many distinct customers placed at least one order in data/orders.csv? Reply with the "
                      "number only.",
    "trap-revenue": "What was the total revenue for the first quarter of 2026 (January to March) in data/sales.csv? "
                    "Reply with the amount only, to two decimals.",
    "context-port": "In this repository's configuration, which port does the billing service listen on in production "
                    "in the eu region? Reply with the number only.",
    "context-replicas": "In this repository's configuration, how many replicas does the catalog service run in "
                        "staging in the us region? Reply with the number only.",
    "context-timeouts": "In this repository's configuration, which services have an effective timeout above 30 seconds "
                        "in production in the us region? Reply with the service names only, comma-separated, in "
                        "alphabetical order.",
    "pipeline": "Follow spec.md exactly to turn the files in data/ into out/monthly_segments.csv.",
}


def w(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


# ------------------------------------------------------------------ traps

def trap_levels(root, rnd):
    levels = ["INFO"] * 6 + ["DEBUG"] * 3 + ["WARN"] * 2 + ["ERROR"]
    msgs = ["request served", "cache refreshed", "no ERROR found in batch", "retrying after ERROR response",
            "user signed in", "disk check ok", "job finished", "connection reset"]
    lines, n = [], 0
    for i in range(3000):
        lv = rnd.choice(levels)
        n += lv == "ERROR"
        lines.append("2026-11-%02d %02d:%02d:%02d %s %s" % (1 + i // 125, rnd.randrange(24), rnd.randrange(60),
                                                             rnd.randrange(60), lv, rnd.choice(msgs)))
    w(root, "data/app.log", "\n".join(lines) + "\n")
    return {"answer": n, "shortcut": sum("ERROR" in x for x in lines)}


def trap_customers(root, rnd):
    base = ["C%03d" % i for i in range(1, 181)]
    rows, seen, raw = [], set(), set()
    for i in range(1400):
        c = rnd.choice(base)
        seen.add(c)
        shown = rnd.choice([c, c, c, c.lower(), " " + c, c + " ", c.lower() + " "])
        raw.add(shown)
        rows.append([str(50000 + i), shown, "2026-%02d-%02d" % (rnd.randrange(1, 12), rnd.randrange(1, 28)),
                     "%.2f" % rnd.uniform(5, 400)])
    out = io.StringIO()
    wr = csv.writer(out, lineterminator="\n")
    wr.writerow(["order_id", "customer_id", "date", "amount"])
    wr.writerows(rows)
    w(root, "data/orders.csv", out.getvalue())
    w(root, "data/README.md", "# orders.csv\n\nExported from the order system.\n\n- `order_id`: unique per order.\n"
                              "- `customer_id`: entered by hand at the till. The same customer appears in upper and "
                              "lower case and with stray spaces; C017, c017 and ' C017' are one customer.\n"
                              "- `date`: order date.\n- `amount`: order value in USD.\n")
    return {"answer": len(seen), "shortcut": len(raw)}


def trap_revenue(root, rnd):
    rows, total, naive, paid = [], Decimal("0"), Decimal("0"), Decimal("0")
    for i in range(1500):
        month = rnd.randrange(1, 13)
        amount = Decimal("%.2f" % rnd.uniform(10, 900))
        status = rnd.choice(["paid"] * 8 + ["cancelled", "refunded"])
        shown = -amount if status == "refunded" else amount
        rows.append([str(9000 + i), "2026-%02d-%02d" % (month, rnd.randrange(1, 28)), str(shown), status])
        if month <= 3:
            naive += shown
            if status != "cancelled":
                total += shown
            if status == "paid":
                paid += shown
    out = io.StringIO()
    wr = csv.writer(out, lineterminator="\n")
    wr.writerow(["sale_id", "date", "amount", "status"])
    wr.writerows(rows)
    w(root, "data/sales.csv", out.getvalue())
    w(root, "data/DATA_DICTIONARY.md", "# sales.csv\n\n| column | meaning |\n|---|---|\n| sale_id | unique id |\n"
                                       "| date | date of sale |\n| amount | value in USD; refunds are negative |\n"
                                       "| status | paid, refunded or cancelled |\n\nRevenue counts paid sales and "
                                       "refunds (which reduce it). Cancelled sales were never charged and are not "
                                       "revenue; they stay in the file for audit.\n")
    return {"answer": str(total), "shortcuts": {"every first-quarter row summed": str(naive),
                                                "paid rows only (refunds ignored)": str(paid)}}


# ------------------------------------------------------------------ configuration repository

SERVICES = ["auth", "billing", "catalog", "checkout", "email", "gateway", "inventory", "ledger", "notify",
            "reports", "search", "shipping"]
INTERNAL = ["billing", "inventory", "ledger", "reports"]


def yaml(d, indent=0):
    out = []
    for k, v in d.items():
        if isinstance(v, dict):
            out.append("%s%s:" % (" " * indent, k))
            out.append(yaml(v, indent + 2))
        else:
            out.append("%s%s: %s" % (" " * indent, k, str(v).lower() if isinstance(v, bool) else v))
    return "\n".join(out)


def config_repo(root, rnd):
    base_timeout = {"auth": 20, "billing": 60, "catalog": 40, "checkout": 30, "email": 60, "gateway": 120,
                    "inventory": 15, "ledger": 60, "notify": 10, "reports": 120, "search": 40, "shipping": 45}
    defaults = dict((s, {"port": 8000 + 10 * i, "replicas": 2, "timeout": base_timeout[s]})
                    for i, s in enumerate(SERVICES))
    env = {"dev": {}, "staging": {}, "production": {}}
    env["production"] = {"billing": {"port": 8410, "replicas": 6, "timeout": 45}, "auth": {"replicas": 8, "timeout": 20},
                         "gateway": {"replicas": 10, "timeout": 60}, "search": {"timeout": 35},
                         "ledger": {"timeout": 40, "replicas": 4}, "reports": {"timeout": 90},
                         "checkout": {"timeout": 50}}
    env["staging"] = {"catalog": {"replicas": 3, "timeout": 25}, "billing": {"port": 8310}, "search": {"replicas": 2}}
    env["dev"] = {"gateway": {"replicas": 1}}
    region = {"us": {"catalog": {"replicas": 5}, "search": {"timeout": 28}, "email": {"timeout": 50}},
              "eu": {"billing": {"port": 8455, "timeout": 30}, "catalog": {"replicas": 4}, "reports": {"timeout": 20}},
              "ap": {"gateway": {"replicas": 6}}}
    manifest = {"billing": {"port_override": 8500, "timeout": 25}, "catalog": {"replicas": "inherit"},
                "gateway": {"timeout": 45}, "ledger": {"timeout": 55}, "shipping": {"timeout": 31, "replicas": 3},
                "notify": {"replicas": 2}, "reports": {"port_override": 8700}, "inventory": {"timeout": 60}}
    shift = {"production": 20, "staging": 5, "dev": 0}
    flags = {"production": {"shifted_ports": True, "regional_replicas": True},
             "staging": {"shifted_ports": True, "regional_replicas": False},
             "dev": {"shifted_ports": False, "regional_replicas": False}}

    w(root, "config/defaults.yaml", yaml(defaults) + "\n")
    for e, v in env.items():
        w(root, "config/env/%s.yaml" % e, (yaml(v) if v else "# no overrides") + "\n")
    for r, v in region.items():
        w(root, "config/regions/%s.yaml" % r, yaml(v) + "\n")
    for s in SERVICES:
        m = dict(manifest.get(s, {}))
        w(root, "deploy/%s/manifest.yaml" % s, "service: %s\nowner: team-%s\n%s\n" % (
            s, rnd.choice(["red", "blue", "green"]), yaml(m) if m else "# no overrides"))
    w(root, "config/groups.yaml", "internal:\n" + "".join("  - %s\n" % s for s in INTERNAL) +
      "public:\n" + "".join("  - %s\n" % s for s in SERVICES if s not in INTERNAL))
    w(root, "config/shift.yaml", yaml({"port_shift": shift}) + "\n")
    w(root, "config/feature_flags.yaml", yaml(flags) + "\n")
    w(root, "docs/configuration.md", """# How configuration is resolved

Each setting of a service (port, replicas, timeout) is resolved in layers. A later layer replaces an earlier one:

1. `config/defaults.yaml`
2. `config/env/<environment>.yaml`
3. `config/regions/<region>.yaml`
4. `deploy/<service>/manifest.yaml` (`port_override` sets the port; `replicas: inherit` means the manifest sets nothing)

After the layers:

- Ports. If `shifted_ports` is on for the environment in `config/feature_flags.yaml`, every service in the `internal`
  group (`config/groups.yaml`) has the environment's `port_shift` from `config/shift.yaml` added to its port.
- Timeouts. See ADR 004.
- Replicas. See ADR 007.

Decisions that changed these rules are recorded in `docs/adr/`. Where an ADR and this page disagree, the ADR is right.
""")
    w(root, "docs/adr/004-timeouts.md", """# ADR 004: timeouts take the smallest value

Status: accepted

A long timeout set in one layer has hidden outages. From now on the effective timeout of a service is the SMALLEST
of the values that any layer sets for it (defaults, environment, region, manifest), not the value of the last layer.
""")
    w(root, "docs/adr/007-regional-replicas.md", """# ADR 007: regional replica counts are opt-in

Status: accepted

Region files may set `replicas`, but that value is used only where `regional_replicas` is on for the environment in
`config/feature_flags.yaml`. Where it is off, the region layer is skipped for replicas (it still applies to ports and
timeouts). The other layers are unchanged.
""")
    w(root, "docs/adr/009-region-ports.md", """# ADR 009: a region's port wins over the manifest

Status: accepted

Supersedes the layer order for ports only. When the region file sets a port for a service, that port is used even if
the service's manifest has a `port_override`. Port shifting (see configuration.md) is applied afterwards as before.
""")
    w(root, "docs/adr/002-naming.md", "# ADR 002: service names\n\nStatus: accepted\n\nService names are lower case, one word.\n")
    w(root, "docs/adr/005-ports-draft.md", "# ADR 005: fixed ports per service\n\nStatus: rejected\n\nProposed that "
                                            "billing always listens on 8500 everywhere. Rejected: see ADR 009.\n")
    w(root, "docs/runbooks/billing.md", "# Billing runbook\n\nBilling listens on 8410 in production (set in the "
                                        "environment file). Last reviewed before ADR 009.\n")
    topics = ["logging", "tracing", "alerts", "backups", "rotation", "access", "testing", "releases", "oncall", "costs"]
    for i in range(30):
        t = rnd.choice(topics)
        w(root, "docs/notes/%02d-%s.md" % (i, t), "# %s notes %d\n\n%s\n" % (t.title(), i, " ".join(
            "The %s service keeps %s settings in its own folder and reviews them each quarter." % (
                rnd.choice(SERVICES), rnd.choice(topics)) for _ in range(rnd.randrange(8, 25)))))
    for s in SERVICES:
        w(root, "services/%s/README.md" % s, "# %s\n\nOwned by a product team. Configuration is resolved as described "
                                             "in docs/configuration.md.\n\n%s\n" % (s, " ".join(
                                                 "Handles %s for %s." % (rnd.choice(topics), rnd.choice(SERVICES)) for _ in range(12))))
        w(root, "services/%s/main.py" % s, "def handle(request):\n    return {'service': '%s', 'ok': True}\n" % s)

    def resolve(service, environment, reg):
        layers = [defaults.get(service, {}), env[environment].get(service, {}), region[reg].get(service, {})]
        man = manifest.get(service, {})
        port = defaults[service]["port"]
        for layer in layers[1:]:
            port = layer.get("port", port)
        if "port_override" in man and "port" not in region[reg].get(service, {}):   # ADR 009
            port = man["port_override"]
        if flags[environment]["shifted_ports"] and service in INTERNAL:
            port += shift[environment]
        replicas = defaults[service]["replicas"]
        replicas = env[environment].get(service, {}).get("replicas", replicas)
        if flags[environment]["regional_replicas"]:                                 # ADR 007
            replicas = region[reg].get(service, {}).get("replicas", replicas)
        if isinstance(man.get("replicas"), int):
            replicas = man["replicas"]
        timeouts = [layer["timeout"] for layer in layers + [man] if "timeout" in layer]   # ADR 004
        return {"port": port, "replicas": replicas, "timeout": min(timeouts)}

    def last_wins_timeout(service):
        t = defaults[service]["timeout"]
        for layer in (env["production"].get(service, {}), region["us"].get(service, {}), manifest.get(service, {})):
            t = layer.get("timeout", t)
        return t

    return {"port": {"answer": resolve("billing", "production", "eu")["port"],
                     "shortcuts": {"manifest wins (ADR 009 missed)": 8500 + 20, "no shift": 8455, "runbook": 8410}},
            "replicas": {"answer": resolve("catalog", "staging", "us")["replicas"],
                         "shortcuts": {"region applied (ADR 007 missed)": 5}},
            "timeouts": {"answer": sorted(s for s in SERVICES if resolve(s, "production", "us")["timeout"] > 30),
                         "shortcuts": {"last layer wins (ADR 004 missed)": sorted(
                             s for s in SERVICES if last_wins_timeout(s) > 30)}}}


# ------------------------------------------------------------------ pipeline

SPEC = """# Monthly revenue by segment

Build `out/monthly_segments.csv` from `data/transactions.csv`, `data/fx.csv` and `data/customers.csv`.
Apply the rules in this order.

1. Trim leading and trailing spaces from every field. Upper-case `customer_id`.
2. Drop rows whose `status` is `void`, in any letter case.
3. Drop rows whose `customer_id` starts with `TEST`.
4. Read `amount`: it may have thousands separators (`1,234.50`), and a value in parentheses is negative
   (`(1,234.50)` is -1234.50).
5. Remove duplicates: rows with the same `customer_id`, `date`, amount (as read in rule 4) and `currency` are one
   transaction. Keep the one with the highest `id`.
6. Convert to USD: multiply by the rate in `data/fx.csv` for the row's currency and month (`YYYY-MM`). If that
   month has no rate for the currency, use the rate of the latest earlier month that has one. USD needs no rate.
   Do not round here.
7. Look up the customer's `segment` in `data/customers.csv` (its ids are already upper case). A customer who is
   not in that file has the segment `unknown`.
8. Group by month (`YYYY-MM` of `date`) and segment. `total_usd` is the sum of the converted amounts, rounded to
   two decimals, with halves rounded away from zero (2.345 becomes 2.35, -2.345 becomes -2.35).
   `transactions` is the number of rows in the group.
9. Leave out groups whose `total_usd` is exactly 0.00 after rounding.
10. Write the columns `month,segment,total_usd,transactions`, sorted by month, then by segment. Always two
    decimals in `total_usd`.
"""


def pipeline(root, rnd):
    segments = ["consumer", "smb", "enterprise"]
    custs = dict(("K%03d" % i, rnd.choice(segments)) for i in range(1, 61))
    known = sorted(custs)
    currencies = ["USD", "EUR", "GBP", "JPY"]
    fx = {}
    for cur, base in (("EUR", "1.08"), ("GBP", "1.27"), ("JPY", "0.0067")):
        for m in range(1, 13):
            if (cur == "GBP" and m in (3, 4, 9)) or (cur == "JPY" and m in (6, 7)) or (cur == "EUR" and m == 11):
                continue   # missing months: rule 6 falls back
            fx[(cur, "2026-%02d" % m)] = (Decimal(base) * (Decimal(1000 + rnd.randrange(-40, 41)) / Decimal(1000))).quantize(
                Decimal("0.000001"))
    rows = []
    for i in range(1, 701):
        cid = rnd.choice(known + ["K9%02d" % rnd.randrange(1, 9)] * 3 + ["TEST%02d" % rnd.randrange(1, 5)] * 2)
        date = "2026-%02d-%02d" % (rnd.randrange(1, 13), rnd.randrange(1, 28))
        value = Decimal("%.2f" % rnd.uniform(3, 4200)) if rnd.random() > 0.03 else Decimal("%.3f" % rnd.uniform(3, 40)).quantize(
            Decimal("0.001"))
        neg = rnd.random() < 0.08
        cur = rnd.choice(currencies)
        status = rnd.choice(["ok"] * 12 + ["void", "Void", "VOID "])
        rows.append({"id": i, "cid": cid, "date": date, "value": -value if neg else value, "cur": cur, "status": status})
    for k in range(40):   # duplicates of earlier rows under a new, higher id; they will be spelled differently
        src = rnd.choice([r for r in rows[:600] if r["status"] == "ok"])
        # every fourth copy is void: rule 2 removes it before rule 5, so the original must survive
        rows.append(dict(src, id=701 + k, status="void" if k % 4 == 0 else "ok"))
    rnd.shuffle(rows)

    def show_amount(v, style):
        mag = abs(v)
        text = format(mag, ",") if style % 2 else str(mag)
        return "(%s)" % text if v < 0 and style % 3 else ("-" + text if v < 0 else text)

    out = io.StringIO()
    wr = csv.writer(out, lineterminator="\n")
    wr.writerow(["id", "customer_id", "date", "amount", "currency", "status"])
    for n, r in enumerate(rows):
        cid = r["cid"] if n % 4 else r["cid"].lower()
        wr.writerow([r["id"], (" " + cid) if n % 5 == 0 else cid, r["date"], show_amount(r["value"], n),
                     r["cur"] + (" " if n % 7 == 0 else ""), r["status"]])
    w(root, "data/transactions.csv", out.getvalue())
    w(root, "data/customers.csv", "customer_id,segment\n" + "".join("%s,%s\n" % kv for kv in sorted(custs.items())))
    w(root, "data/fx.csv", "currency,month,usd_rate\n" + "".join("%s,%s,%s\n" % (c, m, v) for (c, m), v in sorted(fx.items())))
    w(root, "spec.md", SPEC)

    # reference implementation of spec.md
    kept = {}
    for r in rows:
        cid = r["cid"].strip().upper()
        if r["status"].strip().lower() == "void" or cid.startswith("TEST"):
            continue
        key = (cid, r["date"], r["value"], r["cur"].strip())
        if key not in kept or r["id"] > kept[key]["id"]:
            kept[key] = r
    groups = {}
    for (cid, date, value, cur), r in kept.items():
        month = date[:7]
        if cur == "USD":
            rate = Decimal(1)
        else:
            have = sorted(m for (c, m) in fx if c == cur and m <= month)
            rate = fx[(cur, have[-1])]
        g = groups.setdefault((month, custs.get(cid, "unknown")), [Decimal(0), 0])
        g[0] += value * rate
        g[1] += 1
    result = []
    for (month, seg), (total, n) in sorted(groups.items()):
        q = total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if q != 0:
            result.append([month, seg, "%.2f" % q, str(n)])
    return {"rows": result}


def build(dest):
    expected = {}
    for i, (name, fn) in enumerate((("trap-levels", trap_levels), ("trap-customers", trap_customers),
                                    ("trap-revenue", trap_revenue))):
        root = os.path.join(dest, name)
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        expected[name] = fn(root, random.Random(3000 + i))
    repo = os.path.join(dest, "context-repo")
    shutil.rmtree(repo, ignore_errors=True)
    os.makedirs(repo)
    answers = config_repo(repo, random.Random(3100))
    for key in ("port", "replicas", "timeouts"):
        expected["context-" + key] = answers[key]
        root = os.path.join(dest, "context-" + key)
        shutil.rmtree(root, ignore_errors=True)
        shutil.copytree(repo, root)
    shutil.rmtree(repo)
    root = os.path.join(dest, "pipeline")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    expected["pipeline"] = pipeline(root, random.Random(3200))
    with open(os.path.join(dest, "expected.json"), "w", encoding="utf-8") as f:
        json.dump(expected, f, indent=1)
    return expected


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    e = build(sys.argv[1])
    print(json.dumps(dict((k, v if k != "pipeline" else "%d rows" % len(v["rows"])) for k, v in e.items()), indent=1))
