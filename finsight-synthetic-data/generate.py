"""Synthetic Saracen (IFRS, FINREP) and Fusion (granular cost) data for FinSight.

Everything is generated from the same sample TM1 cube the FinSight prototype uses
(IWPB Hong Kong, Singapore and UK, Jan-Oct 2026, USD), so the three sources tie:

  * Fusion operating expenses, excluding notable items, equal TM1 Operating expenses
    for every market and month, split into the same MR lines (Direct cost ex VP,
    Variable pay, Indirect costs).
  * Saracen IFRS profit before tax equals TM1 PBT ex notables plus notable items.
  * Saracen IFRS operating expenses equal Fusion operating expenses, notables included.
  * Saracen FINREP profit before tax equals Saracen IFRS profit before tax (same
    accounting basis, regulatory presentation).

All figures are made up. Run:  python3 generate.py   (writes ./output)
"""

import csv
import random
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

SEED = 20261015
OUT = Path(__file__).resolve().parent / "output"
YEAR = 2026
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct"]
QUARTER_ENDS = {"Mar": "Q1", "Jun": "Q2", "Sep": "Q3"}

# ---------------------------------------------------------------------------
# Sample TM1 cube (copied from the FinSight prototype): annual $m, [Actual, Target, PY]
# ---------------------------------------------------------------------------
W = {"Jan": .094, "Feb": .092, "Mar": .101, "Apr": .097, "May": .1, "Jun": .102,
     "Jul": .1, "Aug": .103, "Sep": .1, "Oct": .111, "Nov": .095, "Dec": .115}
BASE = {
    "HK": {"nii": [168, 171, 177], "wf": [231, 217, 193], "of": [13, 12, 11], "ecl": [-6, -7, -7],
           "opex": [-247, -243, -228], "dep": [24.1, 24.8, 23.9], "loans": [9.8, 9.1, 7.6]},
    "SG": {"nii": [142, 150, 149], "wf": [176, 168, 150], "of": [9, 9, 8], "ecl": [-4, -6, -5],
           "opex": [-168, -170, -160], "dep": [16.8, 17.2, 16.5], "loans": [7.6, 7.0, 5.9]},
    "UK": {"nii": [186, 189, 215], "wf": [245, 245, 211], "of": [10, 8, 6], "ecl": [-7, -13, -11],
           "opex": [-200, -218, -201], "dep": [22.5, 23.0, 22.4], "loans": [9.2, 8.3, 7.3]},
}
# MR leaf lines and their share of the cube measure (as in the prototype appendix)
MR_LINES = [
    ("NII_RETAIL", "Banking NII o/w Retail", "nii", .65),
    ("NII_PB", "Banking NII o/w Private Bank", "nii", .26),
    ("NII_OTH", "Banking NII o/w Others", "nii", .09),
    ("FEE_RETAIL", "Retail Banking fees", "of", 1.0),
    ("WLT_INV", "Wealth · Investment Distribution", "wf", .26),
    ("WLT_PB", "Wealth · Private Bank", "wf", .40),
    ("WLT_INS", "Wealth · Insurance", "wf", .34),
    ("ECL", "ECLs", "ecl", 1.0),
    ("OPX_DC", "Direct cost ex VP, CC, GT", "opex", .36),
    ("OPX_VP", "Variable pay", "opex", .10),
    ("OPX_IC", "Indirect costs", "opex", .54),
]
VERSIONS = {"Actual": 0, "Target": 1, "PY": 2}

MARKETS = {
    "HK": {"entity": "LE_HK01", "entity_name": "IWPB Hong Kong (synthetic entity)", "ccy": "HKD", "fx": 7.80},
    "SG": {"entity": "LE_SG01", "entity_name": "IWPB Singapore (synthetic entity)", "ccy": "SGD", "fx": 1.34},
    "UK": {"entity": "LE_UK01", "entity_name": "IWPB UK (synthetic entity)", "ccy": "GBP", "fx": 0.79},
}


def tm1(market, line_measure, share, version, month):
    """TM1 monthly value in $m (unrounded), sign as in TM1 (costs negative)."""
    return BASE[market][line_measure][VERSIONS[version]] * share * W[month]


def tm1_balance(market, measure, month):
    """Month-end balance in $bn: moves evenly from PY (Dec 2025) to Actual (Oct 2026)."""
    a, _, py = BASE[market][measure]
    i = MONTHS.index(month) + 1
    return py + (a - py) * i / len(MONTHS)


# ---------------------------------------------------------------------------
# Notable items: in IFRS and Fusion, excluded from TM1 "ex notables"
# ---------------------------------------------------------------------------
NOTABLES = [
    # market, month, code, name, $m (IFRS sign), kind
    ("SG", "Mar", "NOT_DISPOSAL", "Gain on disposal of branch property", 6.0, "income"),
    ("UK", "Jun", "NOT_REDRESS", "Customer redress provision", -12.0, "opex"),
    ("HK", "Sep", "NOT_RESTRUCT", "Restructuring costs", -8.5, "opex"),
]

# ---------------------------------------------------------------------------
# Fusion chart of accounts and cost centres
# ---------------------------------------------------------------------------
ACCOUNTS = {
    "61010": ("Salaries", "Staff", "Employee compensation and benefits", "Staff expenses"),
    "61020": ("Employer social security", "Staff", "Employee compensation and benefits", "Staff expenses"),
    "61030": ("Pension contributions", "Staff", "Employee compensation and benefits", "Staff expenses"),
    "61040": ("Staff benefits", "Staff", "Employee compensation and benefits", "Staff expenses"),
    "61050": ("Contractors", "Staff", "Employee compensation and benefits", "Staff expenses"),
    "61100": ("Variable pay accrual", "Staff", "Employee compensation and benefits", "Staff expenses"),
    "62010": ("Rent", "Premises", "General and administrative expenses", "Other administrative expenses"),
    "62020": ("Utilities", "Premises", "General and administrative expenses", "Other administrative expenses"),
    "62030": ("Repairs and maintenance", "Premises", "General and administrative expenses", "Other administrative expenses"),
    "63010": ("Software licences", "Technology", "General and administrative expenses", "Other administrative expenses"),
    "63020": ("Cloud hosting", "Technology", "General and administrative expenses", "Other administrative expenses"),
    "63030": ("IT services", "Technology", "General and administrative expenses", "Other administrative expenses"),
    "64010": ("Consultancy", "Professional fees", "General and administrative expenses", "Other administrative expenses"),
    "64020": ("Legal fees", "Professional fees", "General and administrative expenses", "Other administrative expenses"),
    "64030": ("Audit fees", "Professional fees", "General and administrative expenses", "Other administrative expenses"),
    "65010": ("Advertising", "Marketing", "General and administrative expenses", "Other administrative expenses"),
    "65020": ("Sponsorship and events", "Marketing", "General and administrative expenses", "Other administrative expenses"),
    "66010": ("Travel and expenses", "Travel", "General and administrative expenses", "Other administrative expenses"),
    "67010": ("Telecoms", "Other", "General and administrative expenses", "Other administrative expenses"),
    "67020": ("Postage and printing", "Other", "General and administrative expenses", "Other administrative expenses"),
    "68010": ("Intra-group recharge · Technology", "Recharges", "General and administrative expenses", "Other administrative expenses"),
    "68020": ("Intra-group recharge · Operations", "Recharges", "General and administrative expenses", "Other administrative expenses"),
    "68030": ("Intra-group recharge · Group functions", "Recharges", "General and administrative expenses", "Other administrative expenses"),
    "69010": ("Depreciation of property and equipment", "Depreciation and amortisation", "Depreciation and amortisation", "Depreciation"),
    "69020": ("Amortisation of software", "Depreciation and amortisation", "Depreciation and amortisation", "Depreciation"),
    "67910": ("Restructuring costs", "Notable items", "Other operating expenses (notable)", "Provisions or (-) reversal of provisions"),
    "67920": ("Customer redress", "Notable items", "Other operating expenses (notable)", "Provisions or (-) reversal of provisions"),
}
# Cost centre templates: (suffix, name, MR line, {account: weight})
COST_CENTRES = [
    ("RET-01", "Retail branch network", "OPX_DC", {"61010": 40, "61020": 5, "61030": 4, "61040": 3, "62010": 18, "62020": 4, "62030": 3, "67010": 2, "67020": 2}),
    ("RET-02", "Contact centre", "OPX_DC", {"61010": 30, "61020": 4, "61030": 3, "61050": 8, "63030": 5, "67010": 4}),
    ("WLT-01", "Wealth sales", "OPX_DC", {"61010": 28, "61020": 3, "61030": 3, "61040": 2, "66010": 3, "65020": 2}),
    ("PB-01", "Private Bank front office", "OPX_DC", {"61010": 26, "61020": 3, "61030": 3, "61040": 3, "66010": 4, "64020": 2}),
    ("MKT-01", "Marketing", "OPX_DC", {"61010": 6, "65010": 16, "65020": 6, "64010": 3}),
    ("CHG-01", "Change and projects", "OPX_DC", {"61050": 10, "64010": 12, "63010": 4}),
    ("RET-01", "Retail branch network", "OPX_VP", {"61100": 30}),
    ("WLT-01", "Wealth sales", "OPX_VP", {"61100": 35}),
    ("PB-01", "Private Bank front office", "OPX_VP", {"61100": 35}),
    ("TECH-04", "Technology services", "OPX_IC", {"68010": 30, "63010": 8, "63020": 10, "69020": 7}),
    ("OPS-02", "Operations", "OPX_IC", {"68020": 22, "61010": 6}),
    ("GRP-03", "Group functions", "OPX_IC", {"68030": 18, "64030": 2}),
    ("PROP-01", "Property and facilities", "OPX_IC", {"62010": 6, "62030": 2, "69010": 7}),
]
SUPPLIER_TYPES = {
    "Premises": ["Property Co", "Facilities Services", "Utility Co"],
    "Technology": ["Cloud Provider", "Software Vendor", "IT Services Co"],
    "Professional fees": ["Consulting Firm", "Law Firm", "Audit Firm"],
    "Marketing": ["Media Agency", "Events Co"],
    "Travel": ["Travel Agency", "Card Programme"],
    "Other": ["Telecom Co", "Print and Post Co"],
}
STAFF_ACCOUNTS = {"61010", "61020", "61030", "61040", "61100"}
RECHARGE_PREFIX = "68"


def suppliers_for(rng, market, category):
    names = SUPPLIER_TYPES.get(category)
    if not names:
        return None
    n = rng.randint(1, len(names))
    return f"{market}-SUP-{n:03d} · {names[n - 1]}"


def month_end(month):
    m = MONTHS.index(month) + 1
    nxt = date(YEAR + (m == 12), (m % 12) + 1, 1)
    return nxt - timedelta(days=1)


def split_exact(rng, total_cents, weights, jitter=0.0):
    """Split an integer amount over weights (with optional noise) so the parts sum exactly."""
    w = [max(1e-6, x * (1 + rng.uniform(-jitter, jitter))) for x in weights]
    s = sum(w)
    parts = [int(total_cents * x / s) for x in w]
    parts[-1] += total_cents - sum(parts)
    return parts


# ---------------------------------------------------------------------------
# Fusion: journal lines
# ---------------------------------------------------------------------------
def build_fusion(rng):
    rows = []
    jn = 0
    for mk, meta in MARKETS.items():
        for month in MONTHS:
            for mr_code in ("OPX_DC", "OPX_VP", "OPX_IC"):
                share = next(s for c, _, _, s in MR_LINES if c == mr_code)
                total_cents = round(-tm1(mk, "opex", share, "Actual", month) * 1e6 * 100)
                ccs = [cc for cc in COST_CENTRES if cc[2] == mr_code]
                cells = [(cc, acct, wt) for cc in ccs for acct, wt in cc[3].items()]
                cell_cents = split_exact(rng, total_cents, [c[2] for c in cells], jitter=0.12)
                for (cc, acct, _), cents in zip(cells, cell_cents):
                    jn += 1
                    rows += journal_lines(rng, mk, meta, month, cc[0], cc[1], mr_code, acct, cents, jn, notable="")
    for mk, month, code, name, amt, kind in NOTABLES:
        if kind != "opex":
            continue
        meta = MARKETS[mk]
        acct = "67910" if code == "NOT_RESTRUCT" else "67920"
        jn += 1
        rows += journal_lines(rng, mk, meta, month, "CORP-99", "Corporate · notable items", "NOTABLE",
                              acct, round(-amt * 1e6 * 100), jn, notable=code)
    return rows


def journal_lines(rng, mk, meta, month, cc_sfx, cc_name, mr_code, acct, cents, jn, notable):
    acct_name, category, ifrs_line, finrep_line = ACCOUNTS[acct]
    if acct in STAFF_ACCOUNTS or acct.startswith(RECHARGE_PREFIX) or acct.startswith("69") or notable:
        n = rng.randint(1, 3)
    else:
        n = rng.randint(3, 9)
    parts = split_exact(rng, cents, [rng.uniform(0.3, 1.0) for _ in range(n)])
    me = month_end(month)
    source = ("Payroll" if acct in STAFF_ACCOUNTS else "Intercompany" if acct.startswith(RECHARGE_PREFIX)
              else "Fixed assets" if acct.startswith("69") else "Provisions" if notable else "Payables")
    out = []
    for i, p in enumerate(parts, 1):
        supplier = suppliers_for(rng, mk, category) if source == "Payables" else ""
        day = me if source != "Payables" else me - timedelta(days=rng.randint(0, me.day - 1))
        usd = p / 100
        out.append({
            "journal_id": f"JE-{mk}-{YEAR}{MONTHS.index(month) + 1:02d}-{jn:05d}",
            "line": i,
            "accounting_date": day.isoformat(),
            "period": f"{YEAR}-{MONTHS.index(month) + 1:02d}",
            "market": mk,
            "legal_entity": meta["entity"],
            "cost_centre": f"{mk}-{cc_sfx}",
            "cost_centre_name": cc_name,
            "account": acct,
            "account_name": acct_name,
            "cost_category": category,
            "supplier": supplier or "",
            "journal_source": source,
            "description": f"{acct_name} · {cc_name} · {month} {YEAR}" + (f" · {supplier.split(' · ')[1]}" if supplier else ""),
            "currency": meta["ccy"],
            "amount_local": round(usd * meta["fx"], 2),
            "amount_usd": round(usd, 2),
            "mr_line": mr_code,
            "ifrs_line": ifrs_line,
            "finrep_line": finrep_line,
            "notable_item": notable,
        })
    return out


# ---------------------------------------------------------------------------
# Saracen: IFRS (monthly) and FINREP (quarterly, YTD)
# ---------------------------------------------------------------------------
IFRS_LINES = [
    ("IFRS_NII", "Net interest income"),
    ("IFRS_FEE", "Net fee income"),
    ("IFRS_INS", "Insurance service result"),
    ("IFRS_FVTPL", "Net income from financial instruments at FVTPL"),
    ("IFRS_OOI", "Other operating income"),
    ("IFRS_TOI", "Total operating income"),
    ("IFRS_ECL", "Change in expected credit losses"),
    ("IFRS_STAFF", "Employee compensation and benefits"),
    ("IFRS_GA", "General and administrative expenses"),
    ("IFRS_DA", "Depreciation and amortisation"),
    ("IFRS_OTHX", "Other operating expenses (notable)"),
    ("IFRS_OPEX", "Total operating expenses"),
    ("IFRS_PBT", "Profit before tax"),
    ("IFRS_LOANS", "Loans and advances to customers ($bn)"),
    ("IFRS_DEPS", "Customer accounts ($bn)"),
]
NII_TO_FVTPL = 0.03   # share of MR NII presented as trading income under IFRS


def build_saracen(fusion):
    fus = defaultdict(float)  # (mk, month, ifrs_line) -> $m, costs positive
    for r in fusion:
        fus[(r["market"], MONTHS[int(r["period"][5:]) - 1], r["ifrs_line"])] += r["amount_usd"] / 1e6
    ifrs, ifrs_monthly = [], {}
    for mk, meta in MARKETS.items():
        ytd = defaultdict(float)
        for month in MONTHS:
            v = {c: tm1(mk, m, s, "Actual", month) for c, _, m, s in MR_LINES}
            nii = v["NII_RETAIL"] + v["NII_PB"] + v["NII_OTH"]
            notable_inc = sum(a for m2, mo, _, _, a, k in NOTABLES if m2 == mk and mo == month and k == "income")
            val = {
                "IFRS_NII": nii * (1 - NII_TO_FVTPL),
                "IFRS_FEE": v["FEE_RETAIL"] + v["WLT_INV"] + v["WLT_PB"],
                "IFRS_INS": v["WLT_INS"],
                "IFRS_FVTPL": nii * NII_TO_FVTPL,
                "IFRS_OOI": notable_inc,
                "IFRS_ECL": v["ECL"],
                "IFRS_STAFF": -fus[(mk, month, "Employee compensation and benefits")],
                "IFRS_GA": -fus[(mk, month, "General and administrative expenses")],
                "IFRS_DA": -fus[(mk, month, "Depreciation and amortisation")],
                "IFRS_OTHX": -fus[(mk, month, "Other operating expenses (notable)")],
            }
            val["IFRS_TOI"] = sum(val[k] for k in ("IFRS_NII", "IFRS_FEE", "IFRS_INS", "IFRS_FVTPL", "IFRS_OOI"))
            val["IFRS_OPEX"] = sum(val[k] for k in ("IFRS_STAFF", "IFRS_GA", "IFRS_DA", "IFRS_OTHX"))
            val["IFRS_PBT"] = val["IFRS_TOI"] + val["IFRS_ECL"] + val["IFRS_OPEX"]
            ifrs_monthly[(mk, month)] = dict(val)
            for code, name in IFRS_LINES:
                if code in ("IFRS_LOANS", "IFRS_DEPS"):
                    amt = tm1_balance(mk, "loans" if code == "IFRS_LOANS" else "dep", month)
                    ifrs.append(ifrs_row(mk, meta, month, code, name, amt, amt, "balance"))
                    continue
                ytd[code] += val[code]
                ifrs.append(ifrs_row(mk, meta, month, code, name, val[code], ytd[code], "flow"))
    finrep = build_finrep(ifrs_monthly)
    return ifrs, finrep, ifrs_monthly


def ifrs_row(mk, meta, month, code, name, periodic, ytd, kind):
    unit = "USD bn" if kind == "balance" else "USD m"
    return {"scenario": "IFRS", "version": "Actual", "period": f"{YEAR}-{MONTHS.index(month) + 1:02d}",
            "market": mk, "legal_entity": meta["entity"], "line_code": code, "line_name": name,
            "measure": "Month-end balance" if kind == "balance" else "Periodic and YTD",
            "amount_periodic": round(periodic, 4), "amount_ytd": round(ytd, 4), "unit": unit}


def build_finrep(ifrs_monthly):
    rows = []
    for mk, meta in MARKETS.items():
        for qm, q in QUARTER_ENDS.items():
            months = MONTHS[: MONTHS.index(qm) + 1]
            y = defaultdict(float)
            for m in months:
                for k, x in ifrs_monthly[(mk, m)].items():
                    y[k] += x
            nii = y["IFRS_NII"]
            fees = y["IFRS_FEE"]
            notable_x = y["IFRS_OTHX"]
            p_and_l = [
                ("Interest income", nii * 1.85),
                ("(Interest expenses)", -nii * 0.85),
                ("Fee and commission income", fees * 1.15),
                ("(Fee and commission expenses)", -fees * 0.15),
                ("Gains or losses on financial assets and liabilities held for trading, net", y["IFRS_FVTPL"]),
                ("Insurance service result", y["IFRS_INS"]),
                ("Other operating income", y["IFRS_OOI"]),
                ("TOTAL OPERATING INCOME, NET", y["IFRS_TOI"]),
                ("(Administrative expenses) · (Staff expenses)", y["IFRS_STAFF"]),
                ("(Administrative expenses) · (Other administrative expenses)", y["IFRS_GA"]),
                ("(Depreciation)", y["IFRS_DA"]),
                ("(Provisions or (-) reversal of provisions)", notable_x),
                ("(Impairment or (-) reversal of impairment on financial assets not measured at FVTPL)", y["IFRS_ECL"]),
                ("PROFIT OR (-) LOSS BEFORE TAX FROM CONTINUING OPERATIONS", y["IFRS_PBT"]),
            ]
            for i, (label, amt) in enumerate(p_and_l, 1):
                rows.append(finrep_row(mk, meta, qm, q, "F 02.00", "Statement of profit or loss", i, label, amt, "USD m", "YTD"))
            for i, (t, tn, label, amt) in enumerate(balance_sheet(mk, qm, y), len(p_and_l) + 1):
                rows.append(finrep_row(mk, meta, qm, q, t, tn, i, label, amt, "USD m", "Point in time"))
    return rows


# Balance sheet disclosures. Ratios are illustrative; loans (net) and deposits come from the Saracen IFRS balances.
BS_RATIOS = {  # ECL allowance / net loans, non-performing share, Stage 2 share, tax rate
    "HK": {"allow": .0055, "npe": .011, "s2": .070, "tax": .165},
    "SG": {"allow": .0060, "npe": .012, "s2": .080, "tax": .17},
    "UK": {"allow": .0075, "npe": .016, "s2": .090, "tax": .25},
}
T_ASSETS, T_LIAB, T_EQ = ("F 01.01", "Balance sheet · assets"), ("F 01.02", "Balance sheet · liabilities"), ("F 01.03", "Balance sheet · equity")
T_LOANS, T_QUAL, T_DEPS = ("F 05.01", "Loans and advances by product"), ("F 18.00", "Performing and non-performing exposures"), ("F 08.01", "Deposits by counterparty and product")


def balance_sheet(mk, qm, y):
    """FINREP balance sheet templates at a quarter end ($m). y holds YTD IFRS flows to that quarter."""
    r = BS_RATIOS[mk]
    net = tm1_balance(mk, "loans", qm) * 1000
    deps = tm1_balance(mk, "dep", qm) * 1000
    allow = net * r["allow"]
    gross = net + allow
    npe, s2 = gross * r["npe"], gross * r["s2"]
    s1 = gross - npe - s2
    a_npe, a_perf = allow * .55, allow * .45
    out = []
    # Liabilities
    liab = [("Financial liabilities held for trading", deps * .015),
            ("Financial liabilities at amortised cost · Deposits", deps),
            ("Financial liabilities at amortised cost · Debt securities issued", deps * .04),
            ("Financial liabilities at amortised cost · Other financial liabilities", deps * .025),
            ("Provisions", deps * .003 - y["IFRS_OTHX"]),
            ("Insurance contract liabilities", deps * .09),
            ("Tax liabilities", deps * .004),
            ("Other liabilities", deps * .012)]
    tl = sum(v for _, v in liab)
    eq = [("Capital", tl * .045), ("Retained earnings", tl * .025), ("Accumulated other comprehensive income", tl * .002),
          ("Profit or loss attributable to owners of the parent", y["IFRS_PBT"] * (1 - r["tax"]))]
    te = sum(v for _, v in eq)
    assets = [("Cash, cash balances at central banks and other demand deposits", deps * .14),
              ("Financial assets held for trading", deps * .02),
              ("Financial assets at fair value through other comprehensive income", deps * .40),
              ("Financial assets at amortised cost · Debt securities", deps * .20),
              ("Financial assets at amortised cost · Loans and advances", net),
              ("Tangible assets", net * .006), ("Intangible assets", net * .002), ("Tax assets", deps * .002)]
    other = tl + te - sum(v for _, v in assets)
    assert other > 0, (mk, qm, other)
    assets.append(("Other assets", other))
    out += [(*T_ASSETS, k, v) for k, v in assets] + [(*T_ASSETS, "TOTAL ASSETS", tl + te)]
    out += [(*T_LIAB, k, v) for k, v in liab] + [(*T_LIAB, "TOTAL LIABILITIES", tl)]
    out += [(*T_EQ, k, v) for k, v in eq] + [(*T_EQ, "TOTAL EQUITY", te), (*T_EQ, "TOTAL EQUITY AND TOTAL LIABILITIES", tl + te)]
    out += [(*T_LOANS, k, v) for k, v in (
        ("On demand (call) and short notice (current account)", gross * .02), ("Credit card debt", gross * .05),
        ("Other term loans", gross * .93), ("TOTAL LOANS AND ADVANCES (GROSS)", gross),
        ("of which: lending for house purchase", gross * .58), ("of which: consumer credit", gross * .12),
        ("of which: households", gross * .90), ("of which: non-financial corporations", gross * .10))]
    out += [(*T_QUAL, k, v) for k, v in (
        ("Gross carrying amount · Performing", s1 + s2), ("Gross carrying amount · Performing · Stage 1", s1),
        ("Gross carrying amount · Performing · Stage 2", s2), ("Gross carrying amount · Non-performing (Stage 3)", npe),
        ("Gross carrying amount · TOTAL", gross), ("Accumulated impairment · Performing", a_perf),
        ("Accumulated impairment · Non-performing", a_npe), ("Accumulated impairment · TOTAL", allow))]
    out += [(*T_DEPS, k, v) for k, v in (
        ("Households", deps * .78), ("Non-financial corporations", deps * .15), ("Other financial corporations", deps * .07),
        ("TOTAL DEPOSITS · by counterparty", deps), ("Current accounts / overnight deposits", deps * .55),
        ("Deposits with agreed maturity", deps * .35), ("Deposits redeemable at notice", deps * .10),
        ("TOTAL DEPOSITS · by product", deps))]
    return out


def finrep_row(mk, meta, qm, q, template, tname, seq, label, amt, unit, measure):
    return {"scenario": "FINREP", "version": "Actual", "reference_date": month_end(qm).isoformat(),
            "quarter": f"{q} {YEAR}", "market": mk, "legal_entity": meta["entity"], "template": template,
            "template_name": tname, "row_seq": seq, "row_label": label, "measure": measure,
            "amount": round(amt, 4), "unit": unit, "row_ref": "[EBA row reference to confirm]"}


# ---------------------------------------------------------------------------
# TM1 reference and reconciliation
# ---------------------------------------------------------------------------
def build_tm1():
    rows = []
    for mk, meta in MARKETS.items():
        for month in MONTHS:
            for ver in VERSIONS:
                for code, name, m, s in MR_LINES:
                    rows.append({"cube": "Sample TM1 cube", "version": ver, "period": f"{YEAR}-{MONTHS.index(month) + 1:02d}",
                                 "market": mk, "entity": "IWPB_" + mk, "mr_line": code, "mr_line_name": name,
                                 "amount_usd_m": round(tm1(mk, m, s, ver, month), 4)})
    return rows


def build_recon(fusion, ifrs_monthly, finrep):
    fus_mr = defaultdict(float)
    fus_all = defaultdict(float)
    for r in fusion:
        mo = MONTHS[int(r["period"][5:]) - 1]
        fus_all[(r["market"], mo)] += r["amount_usd"] / 1e6
        if not r["notable_item"]:
            fus_mr[(r["market"], mo)] += r["amount_usd"] / 1e6
    rows = []

    def add(mk, period, check, left_name, left, right_name, right, explained):
        diff = round(left - right, 4) + 0.0
        diff = 0.0 if abs(diff) < 0.0005 else diff
        rows.append({"market": mk, "period": period, "check": check, "left_source": left_name, "left_usd_m": round(left, 4),
                     "right_source": right_name, "right_usd_m": round(right, 4), "difference_usd_m": diff,
                     "status": "Tied" if abs(diff) < 0.001 else "Break", "explained_by": explained})

    for mk in MARKETS:
        for month in MONTHS:
            p = f"{YEAR}-{MONTHS.index(month) + 1:02d}"
            v = {c: tm1(mk, m, s, "Actual", month) for c, _, m, s in MR_LINES}
            tm1_opex = v["OPX_DC"] + v["OPX_VP"] + v["OPX_IC"]
            tm1_pbt = sum(v.values())
            notables = sum(a for m2, mo, _, _, a, _ in NOTABLES if m2 == mk and mo == month)
            i = ifrs_monthly[(mk, month)]
            add(mk, p, "Cost detail to MR", "TM1 Operating expenses", -tm1_opex, "Fusion opex ex notables", fus_mr[(mk, month)], "")
            add(mk, p, "External to ledger", "Saracen IFRS Total operating expenses", -i["IFRS_OPEX"], "Fusion opex incl. notables", fus_all[(mk, month)], "")
            add(mk, p, "MR to external", "TM1 PBT ex notables + notable items", tm1_pbt + notables, "Saracen IFRS Profit before tax", i["IFRS_PBT"],
                f"Notable items {notables:+.1f}" if notables else "")
    for r in finrep:
        if r["template"] == "F 02.00" and r["row_label"].startswith("PROFIT"):
            mk, qm = r["market"], month_end_to_month(r["reference_date"])
            ytd = sum(ifrs_monthly[(mk, m)]["IFRS_PBT"] for m in MONTHS[: MONTHS.index(qm) + 1])
            add(mk, r["reference_date"][:7], "FINREP to IFRS", "Saracen FINREP PBT (YTD)", r["amount"], "Saracen IFRS PBT (YTD)", ytd, "")
        if r["row_label"] == "Financial assets at amortised cost · Loans and advances":
            mk, qm = r["market"], month_end_to_month(r["reference_date"])
            add(mk, r["reference_date"][:7], "FINREP to IFRS (loans)", "Saracen FINREP F 01.01 loans and advances", r["amount"],
                "Saracen IFRS loans and advances to customers", tm1_balance(mk, "loans", qm) * 1000, "")
    return rows


def month_end_to_month(d):
    return MONTHS[int(d[5:7]) - 1]


def write_csv(name, rows):
    path = OUT / name
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return path


def write_xlsx(tables):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
    except ImportError:
        print("openpyxl not installed: skipped the Excel workbook")
        return
    wb = Workbook()
    ws = wb.active
    ws.title = "README"
    for line in __doc__.strip().splitlines():
        ws.append([line])
    ws.column_dimensions["A"].width = 110
    head = PatternFill("solid", fgColor="262626")
    for title, rows in tables:
        s = wb.create_sheet(title)
        cols = list(rows[0].keys())
        s.append(cols)
        for c in s[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = head
        for r in rows:
            s.append([r[c] for c in cols])
        s.freeze_panes = "A2"
        s.auto_filter.ref = s.dimensions
        for i, c in enumerate(cols, 1):
            s.column_dimensions[s.cell(1, i).column_letter].width = max(12, min(48, len(c) + 4))
    wb.save(OUT / "finsight_synthetic_data.xlsx")


def main():
    rng = random.Random(SEED)
    OUT.mkdir(exist_ok=True)
    fusion = build_fusion(rng)
    ifrs, finrep, ifrs_monthly = build_saracen(fusion)
    tm1_rows = build_tm1()
    recon = build_recon(fusion, ifrs_monthly, finrep)
    tables = [("TM1 reference", tm1_rows), ("Saracen IFRS", ifrs), ("Saracen FINREP", finrep),
              ("Fusion cost detail", fusion), ("Reconciliation", recon)]
    for title, rows in tables:
        write_csv(title.lower().replace(" ", "_") + ".csv", rows)
    write_csv("notable_items_register.csv", [
        {"market": mk, "period": f"{YEAR}-{MONTHS.index(mo) + 1:02d}", "item_code": code, "description": name,
         "amount_usd_m": amt, "ifrs_line": "IFRS_OOI" if kind == "income" else "IFRS_OTHX",
         "approved_by": "[Notable items committee]"} for mk, mo, code, name, amt, kind in NOTABLES])
    write_xlsx(tables)
    breaks = [r for r in recon if r["status"] != "Tied"]
    for title, rows in tables:
        print(f"{title:22s} {len(rows):6d} rows")
    print(f"Reconciliation: {len(recon) - len(breaks)} tied, {len(breaks)} breaks")
    if breaks:
        for b in breaks[:10]:
            print("  BREAK", b)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
