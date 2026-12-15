"""Read-only tools and checks for the Saracen and Fusion agents.

Every function here only reads data. Each returns plain JSON-able dicts, so the same
functions serve as Claude tools (agents.py) and as the offline playbook (evaluate.py).
"""

import csv
import statistics
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASETS = {"clean": HERE.parent / "finsight-synthetic-data" / "output", "faulted": HERE / "data" / "faulted"}
MONTHS = [f"2026-{m:02d}" for m in range(1, 11)]

# Mapping table (owned by the MR data lead in production): TM1 MR lines -> Saracen IFRS lines
NII_LINES = ("NII_RETAIL", "NII_PB", "NII_OTH")
NII_TO_FVTPL = 0.03
IFRS_FROM_TM1 = {
    "IFRS_NII": lambda t: sum(t[k] for k in NII_LINES) * (1 - NII_TO_FVTPL),
    "IFRS_FVTPL": lambda t: sum(t[k] for k in NII_LINES) * NII_TO_FVTPL,
    "IFRS_FEE": lambda t: t["FEE_RETAIL"] + t["WLT_INV"] + t["WLT_PB"],
    "IFRS_INS": lambda t: t["WLT_INS"],
    "IFRS_ECL": lambda t: t["ECL"],
    "IFRS_PBT": lambda t: sum(t.values()),
}
REVENUE_LINES = ("IFRS_NII", "IFRS_FVTPL", "IFRS_FEE", "IFRS_INS")
TOLERANCE_M = 0.05          # $m: differences below this are rounding
CHECKER_THRESHOLD_M = 0.5   # $m: unexplained differences at or above this go to a person [threshold to confirm]


PRODUCT_SOURCES = {"hmi": "hmi_product_pl", "bfa": "bfa_product_pl"}


class Data:
    """product_api: base URL of the HMI and BFA APIs (e.g. http://127.0.0.1:8800). When set, product tables
    are pulled through the connectors in ../finsight-connectors instead of read from files."""

    def __init__(self, dataset="clean", product_api=None):
        self.dir = DATASETS[dataset]
        self.dataset = dataset
        self.product_api = product_api

    @lru_cache(maxsize=None)
    def table(self, name):
        if self.product_api and name in PRODUCT_SOURCES.values():
            import sys
            sys.path.insert(0, str(HERE.parent / "finsight-connectors"))
            import connector
            src = next(k for k, v in PRODUCT_SOURCES.items() if v == name)
            return connector.SOURCES[src](base_url=f"{self.product_api.rstrip('/')}/{src}").pull()
        with (self.dir / f"{name}.csv").open(encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def products(self):
        return self.table("hmi_product_pl") + self.table("bfa_product_pl")

    def tm1(self, market, period, version="Actual"):
        return {r["mr_line"]: float(r["amount_usd_m"]) for r in self.table("tm1_reference")
                if r["market"] == market and r["period"] == period and r["version"] == version}

    def ifrs(self, market, period):
        return {r["line_code"]: float(r["amount_periodic"]) for r in self.table("saracen_ifrs")
                if r["market"] == market and r["period"] == period}

    def journals(self, **filters):
        return [r for r in self.table("fusion_cost_detail") if all(r[k] == v for k, v in filters.items())]


# ---------------------------------------------------------------------------
# Narrow read-only query tools
# ---------------------------------------------------------------------------
def saracen_lines(d, market, period, scenario="IFRS"):
    if scenario == "IFRS":
        return [{"line_code": r["line_code"], "line_name": r["line_name"], "periodic_usd_m": float(r["amount_periodic"]),
                 "ytd_usd_m": float(r["amount_ytd"])} for r in d.table("saracen_ifrs")
                if r["market"] == market and r["period"] == period]
    return [{"template": r["template"], "row_label": r["row_label"], "amount_usd_m": float(r["amount"])}
            for r in d.table("saracen_finrep") if r["market"] == market and r["reference_date"][:7] == period]


def tm1_lines(d, market, period, version="Actual"):
    return [{"mr_line": k, "usd_m": round(v, 4)} for k, v in d.tm1(market, period, version).items()]


def notable_register(d):
    return [{"market": r["market"], "period": r["period"], "item": r["description"],
             "usd_m": float(r["amount_usd_m"]), "ifrs_line": r["ifrs_line"]} for r in d.table("notable_items_register")]


def fusion_summary(d, market, period, by="cost_category"):
    tot, n = defaultdict(float), defaultdict(int)
    for r in d.journals(market=market, period=period):
        tot[r[by]] += float(r["amount_usd"])
        n[r[by]] += 1
    return sorted(({by: k, "usd_m": round(v / 1e6, 4), "lines": n[k]} for k, v in tot.items()), key=lambda x: -x["usd_m"])


def fusion_journals(d, market, period, cost_centre=None, account=None, limit=20):
    f = {"market": market, "period": period}
    if cost_centre:
        f["cost_centre"] = cost_centre
    if account:
        f["account"] = account
    rows = sorted(d.journals(**f), key=lambda r: -abs(float(r["amount_usd"])))[:limit]
    keep = ("journal_id", "line", "accounting_date", "cost_centre", "account", "account_name", "supplier",
            "journal_source", "description", "amount_usd")
    return [{k: r[k] for k in keep} for r in rows]


# ---------------------------------------------------------------------------
# Reconciliation agent: TM1 -> Saracen IFRS, classify every difference
# ---------------------------------------------------------------------------
def reconcile_mr_to_ifrs(d, markets=("HK", "SG", "UK"), periods=MONTHS):
    register = notable_register(d)
    findings = []
    for mk in markets:
        for p in periods:
            t, s = d.tm1(mk, p), d.ifrs(mk, p)
            diffs = {code: s.get(code, 0.0) - fn(t) for code, fn in IFRS_FROM_TM1.items()}
            notes = [n for n in register if n["market"] == mk and n["period"] == p]
            notable_total = sum(n["usd_m"] for n in notes)
            # Notable items explain the PBT difference (and the line they sit on)
            pbt_left = diffs["IFRS_PBT"] - notable_total
            if notes and abs(diffs["IFRS_PBT"] - notable_total) < TOLERANCE_M:
                findings.append({"market": mk, "period": p, "line": "IFRS_PBT", "difference_usd_m": round(diffs["IFRS_PBT"], 3),
                                 "class": "notable", "explanation": "; ".join(f"{n['item']} {n['usd_m']:+.1f}" for n in notes),
                                 "action": "explained"})
            # Revenue lines that move against each other with no total effect: reclassification / mapping
            rev = {c: diffs[c] for c in REVENUE_LINES if abs(diffs[c]) >= TOLERANCE_M}
            if len(rev) >= 2 and abs(sum(rev.values())) < TOLERANCE_M:
                findings.append({"market": mk, "period": p, "line": "+".join(sorted(rev)), "difference_usd_m": 0.0,
                                 "class": "mapping", "explanation": "Lines move in opposite directions with no effect on total income: "
                                 + ", ".join(f"{c} {v:+.2f}" for c, v in sorted(rev.items())) + ". Check the Saracen line mapping.",
                                 "action": "explained", "lines": {c: round(v, 3) for c, v in rev.items()}})
                rev = {}
            # Anything left on PBT that the register and mapping don't explain
            if abs(pbt_left) >= TOLERANCE_M:
                line = next((c for c in ("IFRS_ECL", *REVENUE_LINES) if abs(diffs[c]) >= TOLERANCE_M), "IFRS_PBT")
                nxt = MONTHS[MONTHS.index(p) + 1] if p != MONTHS[-1] else None
                reverses = False
                if nxt:
                    t2, s2 = d.tm1(mk, nxt), d.ifrs(mk, nxt)
                    reverses = abs((s2.get(line, 0) - IFRS_FROM_TM1[line](t2)) + diffs[line]) < TOLERANCE_M
                cls = "timing" if reverses else "unexplained"
                findings.append({"market": mk, "period": p, "line": line, "difference_usd_m": round(pbt_left, 3), "class": cls,
                                 "explanation": "Reverses next month" if reverses else "Not in the notable items register, no offsetting line, does not reverse",
                                 "action": "route_to_checker" if cls == "unexplained" and abs(pbt_left) >= CHECKER_THRESHOLD_M else "explained"})
    return findings


# ---------------------------------------------------------------------------
# FINREP agent: validation rules and FINREP-to-IFRS tie
# ---------------------------------------------------------------------------
def finrep_rules(v, ifrs_pbt_ytd, ifrs_loans):
    """FINREP validation rules for one entity and quarter end: (template, rule, left, right). v maps row label -> amount."""
    S = lambda *k: sum(v[x] for x in k)
    A = ["Cash, cash balances at central banks and other demand deposits", "Financial assets held for trading",
         "Financial assets at fair value through other comprehensive income", "Financial assets at amortised cost · Debt securities",
         "Financial assets at amortised cost · Loans and advances", "Tangible assets", "Intangible assets", "Tax assets", "Other assets"]
    L = ["Financial liabilities held for trading", "Financial liabilities at amortised cost · Deposits",
         "Financial liabilities at amortised cost · Debt securities issued", "Financial liabilities at amortised cost · Other financial liabilities",
         "Provisions", "Insurance contract liabilities", "Tax liabilities", "Other liabilities"]
    E = ["Capital", "Retained earnings", "Accumulated other comprehensive income", "Profit or loss attributable to owners of the parent"]
    pbt = "PROFIT OR (-) LOSS BEFORE TAX FROM CONTINUING OPERATIONS"
    return [
        ("F 01.01", "Total assets = sum of asset rows", v["TOTAL ASSETS"], S(*A)),
        ("F 01.02", "Total liabilities = sum of liability rows", v["TOTAL LIABILITIES"], S(*L)),
        ("F 01.03", "Total equity = sum of equity rows", v["TOTAL EQUITY"], S(*E)),
        ("F 01.03", "Total equity and liabilities = liabilities + equity", v["TOTAL EQUITY AND TOTAL LIABILITIES"], v["TOTAL LIABILITIES"] + v["TOTAL EQUITY"]),
        ("F 01.01", "Balance sheet balances: total assets = total equity and liabilities", v["TOTAL ASSETS"], v["TOTAL EQUITY AND TOTAL LIABILITIES"]),
        ("F 05.01", "Loans total = on demand + credit cards + other term loans", v["TOTAL LOANS AND ADVANCES (GROSS)"],
         S("On demand (call) and short notice (current account)", "Credit card debt", "Other term loans")),
        ("F 05.01", "Loans total = households + non-financial corporations", v["TOTAL LOANS AND ADVANCES (GROSS)"],
         S("of which: households", "of which: non-financial corporations")),
        ("F 18.00", "Performing = Stage 1 + Stage 2", v["Gross carrying amount · Performing"],
         S("Gross carrying amount · Performing · Stage 1", "Gross carrying amount · Performing · Stage 2")),
        ("F 18.00", "Gross total = performing + non-performing", v["Gross carrying amount · TOTAL"],
         S("Gross carrying amount · Performing", "Gross carrying amount · Non-performing (Stage 3)")),
        ("F 18.00", "Impairment total = performing + non-performing", v["Accumulated impairment · TOTAL"],
         S("Accumulated impairment · Performing", "Accumulated impairment · Non-performing")),
        ("F 18.00", "Gross loans in F 18.00 = F 05.01", v["Gross carrying amount · TOTAL"], v["TOTAL LOANS AND ADVANCES (GROSS)"]),
        ("F 01.01", "Net loans = F 18.00 gross - accumulated impairment", v["Financial assets at amortised cost · Loans and advances"],
         v["Gross carrying amount · TOTAL"] - v["Accumulated impairment · TOTAL"]),
        ("F 08.01", "Deposits by counterparty = F 01.02 deposits", v["TOTAL DEPOSITS · by counterparty"],
         S("Households", "Non-financial corporations", "Other financial corporations")),
        ("F 08.01", "Deposits by product = deposits by counterparty", v["TOTAL DEPOSITS · by product"],
         S("Current accounts / overnight deposits", "Deposits with agreed maturity", "Deposits redeemable at notice")),
        ("F 08.01", "F 08.01 deposits = F 01.02 deposits", v["TOTAL DEPOSITS · by counterparty"], v["Financial liabilities at amortised cost · Deposits"]),
        ("F 01.01", "FINREP net loans = Saracen IFRS loans balance", v["Financial assets at amortised cost · Loans and advances"], ifrs_loans),
        ("F 02.00", "Total operating income = sum of income rows", v["TOTAL OPERATING INCOME, NET"],
         S("Interest income", "(Interest expenses)", "Fee and commission income", "(Fee and commission expenses)",
           "Gains or losses on financial assets and liabilities held for trading, net", "Insurance service result", "Other operating income")),
        ("F 02.00", "PBT = income + expenses + provisions + impairment", v[pbt],
         v["TOTAL OPERATING INCOME, NET"] + S("(Administrative expenses) · (Staff expenses)", "(Administrative expenses) · (Other administrative expenses)",
                                              "(Depreciation)", "(Provisions or (-) reversal of provisions)",
                                              "(Impairment or (-) reversal of impairment on financial assets not measured at FVTPL)")),
        ("F 02.00", "FINREP PBT = IFRS PBT (YTD)", v[pbt], ifrs_pbt_ytd),
    ]


def finrep_validate(d):
    """Runs every FINREP rule (balance sheet, loans, asset quality, deposits, profit or loss) for every entity and quarter end."""
    by = defaultdict(dict)
    for r in d.table("saracen_finrep"):
        by[(r["market"], r["reference_date"])][r["row_label"]] = float(r["amount"])
    out = []
    for (mk, ref), v in sorted(by.items()):
        ytd_ifrs = sum(d.ifrs(mk, p).get("IFRS_PBT", 0) for p in MONTHS if p <= ref[:7])
        loans = d.ifrs(mk, ref[:7]).get("IFRS_LOANS", 0) * 1000
        for tmpl, name, left, right in finrep_rules(v, ytd_ifrs, loans):
            diff = left - right
            out.append({"market": mk, "reference_date": ref, "template": tmpl, "rule": name, "difference_usd_m": round(diff, 3),
                        "status": "pass" if abs(diff) < TOLERANCE_M else "break"})
    return out


def finrep_qoq(d, market):
    """Quarter-on-quarter movement of every FINREP row for one entity. Balance sheet rows compare quarter-end balances;
    F 02.00 rows (reported YTD) compare each quarter's own amount."""
    q, tmpl = defaultdict(dict), {}
    for r in d.table("saracen_finrep"):
        if r["market"] == market:
            q[r["reference_date"]][r["row_label"]] = float(r["amount"])
            tmpl[r["row_label"]] = r["template"]
    refs = sorted(q)
    out = []
    for i in range(1, len(refs)):
        for k in q[refs[i]]:
            if tmpl[k] == "F 02.00":
                prev = q[refs[i - 1]][k] - (q[refs[i - 2]][k] if i >= 2 else 0)
                this = q[refs[i]][k] - q[refs[i - 1]][k]
            else:
                prev, this = q[refs[i - 1]][k], q[refs[i]][k]
            mv = this - prev
            out.append({"template": tmpl[k], "from": refs[i - 1], "to": refs[i], "row": k, "previous": round(prev, 2),
                        "current": round(this, 2), "movement": round(mv, 2),
                        "movement_pct": round(mv / abs(prev) * 100, 1) if prev else None})
    return out


# ---------------------------------------------------------------------------
# Cost anomaly agent
# ---------------------------------------------------------------------------
OUTSIZE_FACTOR = 5.0       # a journal line this many times the median line for its cost centre and account
RECHARGE_SPIKE = 0.25      # a monthly recharge this far above its trailing three-month average


def scan_anomalies(d, markets=("HK", "SG", "UK")):
    J = [r for r in d.table("fusion_cost_detail") if r["market"] in markets]
    out = []
    # 1 Duplicates: same supplier, account, cost centre, amount and date under different journal ids
    seen = defaultdict(list)
    for r in J:
        if r["supplier"]:
            seen[(r["market"], r["supplier"], r["account"], r["cost_centre"], r["amount_usd"], r["accounting_date"])].append(r)
    for k, rs in seen.items():
        if len({r["journal_id"] for r in rs}) > 1:
            first = min(rs, key=lambda r: r["journal_id"])
            for r in rs:
                if r is not first:
                    out.append({"type": "duplicate_journal", "market": r["market"], "period": r["period"], "journal_id": r["journal_id"],
                                "duplicate_of": first["journal_id"], "usd": float(r["amount_usd"]),
                                "detail": f"Same supplier, account, cost centre, amount and date as {first['journal_id']}"})
    # 2 Miscoded cost centre: an account never otherwise used by that cost centre
    usage = defaultdict(set)
    for r in J:
        usage[(r["market"], r["cost_centre"])].add(r["account"])
    pair_count = defaultdict(int)
    for r in J:
        pair_count[(r["market"], r["cost_centre"], r["account"])] += 1
    for r in J:
        if r["journal_source"] == "Accrual" or r["notable_item"]:
            continue
        if pair_count[(r["market"], r["cost_centre"], r["account"])] == 1 and float(r["amount_usd"]) > 50000:
            home = [cc for (mk, cc), accts in usage.items() if mk == r["market"] and r["account"] in accts and cc != r["cost_centre"]]
            out.append({"type": "miscoded_cost_centre", "market": r["market"], "period": r["period"], "journal_id": r["journal_id"],
                        "line": r["line"], "usd": float(r["amount_usd"]),
                        "detail": f"{r['account_name']} has never been posted to {r['cost_centre']} {r['cost_centre_name']}; usually goes to {', '.join(sorted(home)) or 'another cost centre'}"})
    # 3 Unreversed accruals: an accrual with no reversal in the following month
    accruals = [r for r in J if r["journal_source"] == "Accrual" and float(r["amount_usd"]) > 0]
    reversals = {r["description"].replace("Reversal of ", "") for r in J if r["journal_source"] == "Accrual" and float(r["amount_usd"]) < 0}
    for r in accruals:
        if r["journal_id"] not in reversals and r["period"] != MONTHS[-1]:
            out.append({"type": "unreversed_accrual", "market": r["market"], "period": r["period"], "journal_id": r["journal_id"],
                        "usd": float(r["amount_usd"]), "detail": "Accrual with no reversal in the following month"})
    # 4 Outsize journals: far above the typical line for that account in that market
    lines = defaultdict(list)
    for r in J:
        if r["journal_source"] == "Payables":
            lines[(r["market"], r["cost_centre"], r["account"])].append(float(r["amount_usd"]))
    for r in J:
        if r["journal_source"] != "Payables":
            continue
        vals = lines[(r["market"], r["cost_centre"], r["account"])]
        if len(vals) >= 10:
            med = statistics.median(vals)
            if float(r["amount_usd"]) > OUTSIZE_FACTOR * med:
                out.append({"type": "outsize_journal", "market": r["market"], "period": r["period"], "journal_id": r["journal_id"],
                            "usd": float(r["amount_usd"]),
                            "detail": f"{float(r['amount_usd']) / med:.1f}x the median {r['account_name']} line for {r['cost_centre']}"})
    # 5 Recharge spikes: monthly recharge well above its trailing three-month average
    rc = defaultdict(float)
    for r in J:
        if r["account"].startswith("68"):
            rc[(r["market"], r["account"], r["period"])] += float(r["amount_usd"])
    for (mk, acct, p), v in sorted(rc.items()):
        i = MONTHS.index(p)
        if i >= 3:
            trail = [rc[(mk, acct, MONTHS[j])] for j in range(i - 3, i)]
            avg = sum(trail) / 3
            if avg and v > avg * (1 + RECHARGE_SPIKE):
                out.append({"type": "recharge_spike", "market": mk, "period": p, "account": acct, "usd": round(v, 2),
                            "detail": f"Recharge {v / 1e6:.2f}m vs trailing average {avg / 1e6:.2f}m (+{(v / avg - 1) * 100:.0f}%)"})
    return out


# ---------------------------------------------------------------------------
# Cost driver agent
# ---------------------------------------------------------------------------
def cost_drivers(d, market, from_period, to_period, top=5):
    def agg(p, key):
        t = defaultdict(float)
        for r in d.journals(market=market, period=p):
            t[key(r)] += float(r["amount_usd"])
        return t
    tot = {p: sum(float(r["amount_usd"]) for r in d.journals(market=market, period=p)) for p in (from_period, to_period)}
    cat = (agg(from_period, lambda r: r["cost_category"]), agg(to_period, lambda r: r["cost_category"]))
    cc = (agg(from_period, lambda r: (r["cost_centre"], r["cost_centre_name"])), agg(to_period, lambda r: (r["cost_centre"], r["cost_centre_name"])))
    mv = lambda a, b: sorted(((k, b.get(k, 0) - a.get(k, 0)) for k in set(a) | set(b)), key=lambda x: -abs(x[1]))
    # Planned phasing: how much TM1 Target expects each MR line to move between the two months
    t_from, t_to = d.tm1(market, from_period, "Target"), d.tm1(market, to_period, "Target")
    phasing = {k: (t_to[k] / t_from[k]) if t_from.get(k) else 1.0 for k in t_to}
    # Cost centre x account: movement beyond the planned phasing, and the largest journal behind it
    cells = defaultdict(lambda: {"from": 0.0, "to": 0.0, "mr_line": None, "name": "", "journals": []})
    for p_, side in ((from_period, "from"), (to_period, "to")):
        for r in d.journals(market=market, period=p_):
            c = cells[(r["cost_centre"], r["account"])]
            c[side] += float(r["amount_usd"])
            c["mr_line"], c["name"] = r["mr_line"], f"{r['cost_centre']} {r['cost_centre_name']} · {r['account_name']}"
            if side == "to":
                c["journals"].append(r)
    drivers = []
    for c in cells.values():
        expected = c["from"] * phasing.get(c["mr_line"], 1.0)
        big = max(c["journals"], key=lambda r: float(r["amount_usd"]), default=None)
        drivers.append({"cost_centre_and_account": c["name"], "from_usd_m": round(c["from"] / 1e6, 3), "to_usd_m": round(c["to"] / 1e6, 3),
                        "expected_after_phasing_usd_m": round(expected / 1e6, 3),
                        "unexplained_movement_usd_m": round((c["to"] - expected) / 1e6, 3),
                        "largest_journal": None if not big else {"journal_id": big["journal_id"], "description": big["description"],
                                                                 "supplier": big["supplier"], "usd_m": round(float(big["amount_usd"]) / 1e6, 3)}})
    drivers.sort(key=lambda x: -abs(x["unexplained_movement_usd_m"]))
    return {
        "market": market, "from": from_period, "to": to_period,
        "total_from_usd_m": round(tot[from_period] / 1e6, 3), "total_to_usd_m": round(tot[to_period] / 1e6, 3),
        "movement_usd_m": round((tot[to_period] - tot[from_period]) / 1e6, 3),
        "planned_phasing": {k: round(v, 3) for k, v in phasing.items() if k.startswith("OPX")},
        "by_category": [{"category": k, "movement_usd_m": round(v / 1e6, 3)} for k, v in mv(*cat)[:top]],
        "by_cost_centre": [{"cost_centre": f"{k[0]} {k[1]}", "movement_usd_m": round(v / 1e6, 3)} for k, v in mv(*cc)[:top]],
        "drivers_beyond_plan": drivers[:top],
    }


# ---------------------------------------------------------------------------
# Product agent: HMI and BFA product P&L tied to TM1, and product performance
# ---------------------------------------------------------------------------
REV_MR = ("NII_RETAIL", "NII_PB", "NII_OTH", "FEE_RETAIL", "WLT_INV", "WLT_PB", "WLT_INS")
OPEX_MR = ("OPX_DC", "OPX_VP", "OPX_IC")


def product_tieout(d, markets=("HK", "SG", "UK"), periods=MONTHS):
    """For every market, month and MR line, the products in HMI or BFA must sum to TM1."""
    got, src = defaultdict(float), {}
    for r in d.products():
        if r["version"] == "Actual":
            got[(r["market"], r["period"], r["mr_line"])] += float(r["amount_usd_m"])
            src[r["market"]] = r["source"]
    out = []
    for mk in markets:
        for p in periods:
            for line, tm in d.tm1(mk, p).items():
                diff = tm - got.get((mk, p, line), 0.0)
                if abs(diff) < TOLERANCE_M:
                    continue
                gap = "unallocated" if diff > 0 else "over_allocated"
                out.append({"market": mk, "period": p, "source": src.get(mk, "?"), "mr_line": line,
                            "tm1_usd_m": round(tm, 3), "products_usd_m": round(got.get((mk, p, line), 0.0), 3),
                            "difference_usd_m": round(diff, 3), "class": gap,
                            "explanation": f"{src.get(mk, '?')} products sum to {got.get((mk, p, line), 0.0):.2f}m against TM1 {tm:.2f}m on {line}: "
                                           f"{abs(diff):.2f}m {'not allocated to any product' if diff > 0 else 'more than TM1'}",
                            "action": "route_to_checker" if abs(diff) >= CHECKER_THRESHOLD_M else "for_review"})
    return out


def product_pl(d, market, from_period=MONTHS[0], to_period=MONTHS[-1]):
    """Product P&L for one market over a range of months, against Target."""
    agg = defaultdict(lambda: defaultdict(float))
    names = {}
    for r in d.products():
        if r["market"] != market or not (from_period <= r["period"] <= to_period):
            continue
        k = "revenue" if r["mr_line"] in REV_MR else "ecl" if r["mr_line"] == "ECL" else "opex"
        agg[r["product_code"]][(r["version"], k)] += float(r["amount_usd_m"])
        names[r["product_code"]] = r["product_name"]
    out = []
    for p, a in agg.items():
        pbt = {v: a[(v, "revenue")] + a[(v, "ecl")] + a[(v, "opex")] for v in ("Actual", "Target")}
        out.append({"product": p, "name": names[p], "revenue_usd_m": round(a[("Actual", "revenue")], 2),
                    "ecl_usd_m": round(a[("Actual", "ecl")], 2), "opex_usd_m": round(a[("Actual", "opex")], 2),
                    "pbt_usd_m": round(pbt["Actual"], 2), "pbt_vs_target_usd_m": round(pbt["Actual"] - pbt["Target"], 2),
                    "cost_income_ratio": round(-a[("Actual", "opex")] / a[("Actual", "revenue")], 3) if a[("Actual", "revenue")] else None})
    return sorted(out, key=lambda x: -x["pbt_usd_m"])
