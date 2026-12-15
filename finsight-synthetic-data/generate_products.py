"""Synthetic product-level P&L for HMI and BFA, tied exactly to TM1.

HMI and BFA hold the product granularity that TM1 does not: each TM1 MR line is split
across products. In this pilot data HMI covers Hong Kong and BFA covers Singapore and the UK
(edit SOURCE_FOR_MARKET if the real split differs).

Reads   output/tm1_reference.csv   (written by generate.py; run that first)
Writes  output/product_master.csv
        output/hmi_product_pl.csv      HK      product x MR line x month, Actual and Target
        output/bfa_product_pl.csv      SG, UK  same layout
        and adds three sheets to output/finsight_synthetic_data.xlsx

For every market, month, version and MR line, the products sum to the TM1 figure to 4 dp.
"""

import csv
import random
from collections import defaultdict
from pathlib import Path

SEED = 20261016
OUT = Path(__file__).resolve().parent / "output"
SOURCE_FOR_MARKET = {"HK": "HMI", "SG": "BFA", "UK": "BFA"}
ENTITY = {"HK": "IWPB_HK", "SG": "IWPB_SG", "UK": "IWPB_UK"}

PRODUCTS = [  # code, name, group
    ("MTG", "Mortgages", "Retail banking"),
    ("CRD", "Credit cards", "Retail banking"),
    ("PLN", "Personal loans", "Retail banking"),
    ("CASA", "Current and savings accounts", "Retail banking"),
    ("TD", "Term deposits", "Retail banking"),
    ("PBL", "Private bank lending", "Private banking"),
    ("PBD", "Private bank deposits", "Private banking"),
    ("PBA", "Advisory and discretionary", "Private banking"),
    ("INV", "Investments", "Wealth"),
    ("INS", "Life insurance", "Wealth"),
    ("TRS", "Treasury and other", "Other"),
]
NAME = {c: n for c, n, _ in PRODUCTS}
GROUP = {c: g for c, _, g in PRODUCTS}

OPEX_SPLIT = {"MTG": .12, "CRD": .10, "PLN": .05, "CASA": .13, "TD": .04, "PBL": .09, "PBD": .04,
              "PBA": .13, "INV": .10, "INS": .08, "TRS": .03}
SPLIT = {  # how each TM1 MR line is shared across products (before market and month noise)
    "NII_RETAIL": {"MTG": .30, "CRD": .18, "PLN": .10, "CASA": .30, "TD": .12},
    "NII_PB": {"PBL": .55, "PBD": .45},
    "NII_OTH": {"TRS": 1.0},
    "FEE_RETAIL": {"CRD": .45, "CASA": .30, "MTG": .10, "PLN": .15},
    "WLT_INV": {"INV": .85, "PBA": .15},
    "WLT_PB": {"PBA": .75, "PBL": .25},
    "WLT_INS": {"INS": 1.0},
    "ECL": {"MTG": .15, "CRD": .50, "PLN": .30, "PBL": .05},
    "OPX_DC": OPEX_SPLIT, "OPX_VP": OPEX_SPLIT, "OPX_IC": OPEX_SPLIT,
}


def split(rng, total, weights, market_tilt, noise):
    """Split total (in $m, 4 dp) across products; the largest share takes the rounding residual."""
    w = {p: s * market_tilt[p] * (1 + rng.uniform(-noise, noise)) for p, s in weights.items()}
    tw = sum(w.values())
    parts = {p: round(total * v / tw, 4) for p, v in w.items()}
    big = max(parts, key=lambda p: abs(parts[p]))
    parts[big] = round(parts[big] + round(total - sum(parts.values()), 4), 4)
    return parts


def main():
    rng = random.Random(SEED)
    with (OUT / "tm1_reference.csv").open(encoding="utf-8") as f:
        tm1 = [r for r in csv.DictReader(f) if r["version"] in ("Actual", "Target")]
    tilt = {mk: {p: rng.uniform(.8, 1.2) for p in NAME} for mk in ENTITY}
    rows = defaultdict(list)
    for r in tm1:
        mk, line = r["market"], r["mr_line"]
        if line not in SPLIT:
            continue
        noise = .06 if r["version"] == "Actual" else 0.0
        for p, amt in split(rng, float(r["amount_usd_m"]), SPLIT[line], tilt[mk], noise).items():
            rows[SOURCE_FOR_MARKET[mk]].append({
                "source": SOURCE_FOR_MARKET[mk], "market": mk, "entity": ENTITY[mk], "period": r["period"],
                "version": r["version"], "product_code": p, "product_name": NAME[p], "product_group": GROUP[p],
                "mr_line": line, "mr_line_name": r["mr_line_name"], "amount_usd_m": f"{amt:.4f}"})
    master = [{"product_code": c, "product_name": n, "product_group": g,
               "mr_lines": ";".join(l for l, s in SPLIT.items() if c in s)} for c, n, g in PRODUCTS]
    tables = [("product_master", master), ("hmi_product_pl", rows["HMI"]), ("bfa_product_pl", rows["BFA"])]
    for name, data in tables:
        with (OUT / f"{name}.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0].keys()))
            w.writeheader()
            w.writerows(data)
        print(f"{name}.csv  {len(data):,} rows")
    check(rows, tm1)
    add_sheets(tables)


def check(rows, tm1):
    got = defaultdict(float)
    for src in rows.values():
        for r in src:
            got[(r["market"], r["period"], r["version"], r["mr_line"])] += float(r["amount_usd_m"])
    bad = [k for k in got if abs(got[k] - next(float(t["amount_usd_m"]) for t in tm1 if (t["market"], t["period"], t["version"], t["mr_line"]) == k)) > 5e-5]
    print(f"Tie to TM1: {len(got) - len(bad)} of {len(got)} market x month x version x MR line checks tie")
    if bad:
        raise SystemExit(f"Not tied: {bad[:5]}")


def add_sheets(tables):
    try:
        from openpyxl import load_workbook
        from openpyxl.styles import Font, PatternFill
    except ImportError:
        return
    path = OUT / "finsight_synthetic_data.xlsx"
    if not path.exists():
        return
    wb = load_workbook(path)
    head = PatternFill("solid", fgColor="262626")
    for name, data in tables:
        title = {"product_master": "Product master", "hmi_product_pl": "HMI product PL", "bfa_product_pl": "BFA product PL"}[name]
        if title in wb.sheetnames:
            del wb[title]
        s = wb.create_sheet(title)
        cols = list(data[0].keys())
        s.append(cols)
        for c in s[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), head
        for r in data:
            s.append([float(r[c]) if c == "amount_usd_m" else r[c] for c in cols])
        s.freeze_panes = "A2"
        s.auto_filter.ref = s.dimensions
    wb.save(path)


if __name__ == "__main__":
    main()
