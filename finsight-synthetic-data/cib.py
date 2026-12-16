"""Synthetic CIB (Corporate and Institutional Banking) contribution to each legal entity, Jan to Oct 2026.

The pilot's TM1 cube holds IWPB only, so CIB has no management (TM1) data yet. This module generates the CIB
contribution to the Saracen IFRS and FINREP returns of the entities that book CIB: the Hong Kong bank, the
Singapore bank and the UK non-ring-fenced bank. It uses the same builders as the IWPB returns (generate.py,
ifrs_statements.py, finrep_templates.py), so the CIB IFRS statements and FINREP templates tie to each other by
construction. Differences from IWPB:
  * income is weighted to net interest income, transaction-banking fees and markets (FVTPL) income, with no
    insurance;
  * lending and deposits are mainly with corporates and financial institutions rather than households;
  * no insurance subsidiary, so IFRS and FINREP total assets are the same.
All figures are made up. Annual figures are $m (Actual); balances are $bn at Dec 2025 and Oct 2026.
"""
from collections import defaultdict
from contextlib import contextmanager

import finrep_templates as FT
import generate as G
import ifrs_statements as IS

PROFILE = {  # entity: booking market, annual P&L $m (costs negative), loans and deposits $bn (Dec 2025, Oct 2026)
    "HKB": {"mk": "HK", "nii": 300, "fee": 160, "fvtpl": 140, "ooi": 4, "ecl": -28, "staff": -150, "ga": -105, "da": -25,
            "loans": (10.6, 11.5), "dep": (24.2, 26.0)},
    "SGB": {"mk": "SG", "nii": 150, "fee": 85, "fvtpl": 65, "ooi": 2, "ecl": -15, "staff": -80, "ga": -55, "da": -12,
            "loans": (5.2, 5.6), "dep": (11.6, 12.5)},
    "UKNB": {"mk": "UK", "nii": 140, "fee": 120, "fvtpl": 170, "ooi": 3, "ecl": -22, "staff": -150, "ga": -95, "da": -20,
             "loans": (6.8, 7.2), "dep": (15.2, 16.0)},
}
# Corporate-weighted counterparty mix for loans and deposits (IWPB uses the household-weighted defaults in finrep_templates)
LOAN_SHARE = {"Central banks": 0, "General governments": .03, "Credit institutions": .08, "Other financial corporations": .17,
              "Non-financial corporations": .72, "Households": 0}
DEP_SHARE = {"Central banks": 0, "General governments": .08, "Credit institutions": .07, "Other financial corporations": .25,
             "Non-financial corporations": .60, "Households": 0}
FEE_ACTIVITY = [("Payment services and transaction banking", .45), ("Loan commitments and guarantees", .25),
                ("Custody and securities services", .15), ("Corporate finance and capital markets", .15)]


@contextmanager
def _cib_mix():
    saved = FT.LOAN_SHARE, FT.DEP_SHARE, IS.INSURER_ASSETS
    FT.LOAN_SHARE, FT.DEP_SHARE, IS.INSURER_ASSETS = LOAN_SHARE, DEP_SHARE, 0.0
    try:
        yield
    finally:
        FT.LOAN_SHARE, FT.DEP_SHARE, IS.INSURER_ASSETS = saved


def _balance(p, measure, i):
    py, a = p[measure]
    return (py + (a - py) * (i + 1) / len(G.MONTHS)) * 1000


def monthly(p, month):
    """Saracen IFRS summary lines for one month."""
    w = G.W[month]
    v = {"IFRS_NII": p["nii"] * w, "IFRS_FEE": p["fee"] * w, "IFRS_INS": 0.0, "IFRS_FVTPL": p["fvtpl"] * w, "IFRS_OOI": p["ooi"] * w,
         "IFRS_ECL": p["ecl"] * w, "IFRS_STAFF": p["staff"] * w, "IFRS_GA": p["ga"] * w, "IFRS_DA": p["da"] * w, "IFRS_OTHX": 0.0}
    v["IFRS_TOI"] = sum(v[k] for k in ("IFRS_NII", "IFRS_FEE", "IFRS_INS", "IFRS_FVTPL", "IFRS_OOI"))
    v["IFRS_OPEX"] = sum(v[k] for k in ("IFRS_STAFF", "IFRS_GA", "IFRS_DA", "IFRS_OTHX"))
    v["IFRS_PBT"] = v["IFRS_TOI"] + v["IFRS_ECL"] + v["IFRS_OPEX"]
    return v


def build():
    """{entity: {"is": {code: [[month x10], [ytd x10]]}, "bs": {code: [x10]}, "fr": {ref_date: [(template, row, col, amt)]}}}"""
    out = {}
    with _cib_mix():
        for ent, p in PROFILE.items():
            mk, tax = p["mk"], FT.PARAMS[p["mk"]]["tax"]
            is_, bs = defaultdict(lambda: [[0.0] * 10, [0.0] * 10]), defaultdict(lambda: [0.0] * 10)
            y, fr, prev = defaultdict(float), {}, None
            for i, month in enumerate(G.MONTHS):
                v = monthly(p, month)
                for k, x in v.items():
                    y[k] += x
                st = IS.income_statement(v, tax)
                for code, _, _ in IS.IS_LINES:
                    is_[code][0][i] = st[code]
                    is_[code][1][i] = (is_[code][1][i - 1] if i else 0.0) + st[code]
                loans, deps = _balance(p, "loans", i), _balance(p, "dep", i)
                b = IS.balance_sheet(mk, loans, deps, dict(y), (i + 1) / 3 - 1)
                # No insurance subsidiary: keep the FINREP investment line as an asset instead of an insurance gross-up
                inv = -b["BS_INSL"]
                b["BS_INSL"], b["BS_OTHA"], b["BS_TL"] = 0.0, b["BS_OTHA"] + inv, b["BS_TL"] + inv
                b["BS_TA"] += inv
                b["BS_TLE"] = b["BS_TL"] + b["BS_TE"]
                for code, _, _, _ in IS.BS_LINES:
                    bs[code][i] = b[code]
                if month in G.QUARTER_ENDS:
                    ref = G.month_end(month).isoformat()
                    rows = [("F 02.00", label, "Current period", amt) for label, amt in G.finrep_pl(y)]
                    disc, prev = FT.disclosures(mk, loans, deps, y, prev, list(G.QUARTER_ENDS).index(month))
                    rows += [(t, rl, cl, amt) for t, _, rl, _, cl, amt in disc]
                    fr[ref] = rows
            out[ent] = {"is": dict(is_), "bs": dict(bs), "fr": fr}
    return out


if __name__ == "__main__":
    for ent, x in build().items():
        print(ent, "PBT YTD Oct", round(x["is"]["IS_PBT"][1][9], 1), "TA Oct", round(x["bs"]["BS_TA"][9], 1),
              "TA-TLE", round(x["bs"]["BS_TA"][9] - x["bs"]["BS_TLE"][9], 6))
