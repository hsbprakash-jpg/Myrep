"""Operating segments for the FinSight pilot: management (TM1), Fusion and Saracen data for the markets the pilot did not hold.

Management reporting is by operating segment, and each segment rolls up from its markets:

  Global IWPB       Singapore (pilot data), Malaysia (new here)        international wealth and premier banking
  Global CIB        CIB Hong Kong, CIB Singapore, CIB UK (new here)    corporate and institutional banking
  Hong Kong         Hong Kong (pilot data)                             retail banking and wealth in Hong Kong
  UK                UK (pilot data)                                    retail banking and wealth in the UK
  Corporate Centre  Corporate Centre (new here)                        central treasury, central costs, holding company
  Group             = the sum of the five segments

For each new market this module builds, from one annual profile:
  * TM1 monthly lines for Actual, Target and PY;
  * Fusion cost cells (cost centre x account by month), whose totals by MR line are the TM1 cost lines;
  * the Saracen IFRS summary lines, whose costs by IFRS line are the Fusion totals, so TM1, Fusion and Saracen tie.
CIB's Saracen lines equal cib.monthly, so they tie to the CIB contribution already booked in the legal entities.
Malaysia and Corporate Centre also get legal entities (Malaysia bank, Group holding company), with IFRS primary
statements and FINREP built by the same Saracen builders, so the Group IFRS consolidation equals the sum of the
segments less intragroup eliminations. All figures are made up; annual $m, balances $bn at Dec 2025 and Oct 2026.
"""
from collections import defaultdict

import cib as CIB
import finrep_templates as FT
import generate as G
import ifrs_statements as IS

FT.PARAMS.setdefault("MY", {"npe": .018, "s2": .085, "tax": .24})
FT.PARAMS.setdefault("CC", {"npe": .0, "s2": .02, "tax": .25})
FT.TREND.setdefault("MY", {"npe": .03, "s2": .02})
FT.TREND.setdefault("CC", {"npe": 0, "s2": 0})

SEGMENTS = [
    {"id": "IWPB", "n": "Global IWPB", "full": "International Wealth and Premier Banking", "m": ["SG", "MY"]},
    {"id": "CIB", "n": "Global CIB", "full": "Corporate and Institutional Banking", "m": ["CIB_HK", "CIB_SG", "CIB_UK"]},
    {"id": "UK", "n": "UK", "full": "UK retail banking and wealth", "m": ["UK"]},
    {"id": "HK", "n": "Hong Kong", "full": "Hong Kong retail banking and wealth", "m": ["HK"]},
    {"id": "CC", "n": "Corporate Centre", "full": "Central treasury, central costs and the holding company", "m": ["CC"]},
]
UNIT_NAMES = {"HK": "Hong Kong", "UK": "UK", "SG": "Singapore", "MY": "Malaysia", "CIB_HK": "CIB Hong Kong",
              "CIB_SG": "CIB Singapore", "CIB_UK": "CIB UK", "CC": "Corporate Centre"}
NEW_LINES = [("CIB_NII", "CIB · Net interest income"), ("CIB_FEE", "CIB · Fees and transaction banking"),
             ("CIB_MKT", "CIB · Markets and securities services"), ("CC_TRS", "Corporate Centre · Central treasury and other income")]

# Annual profiles, IFRS sign ($m); staff, ga and da are the IFRS cost lines; loans and deposits $bn (Dec 2025, Oct 2026)
# tgt and py: multipliers on Actual by group (inc = income, ecl, opx)
MY = {"nii": 97, "fee": 30, "ins": 18, "fvtpl": 3, "ooi": 0, "ecl": -6, "staff": -46, "ga": -36, "da": -8,
      "loans": (3.0, 3.3), "dep": (7.1, 7.5), "tgt": {"inc": 1.04, "ecl": .9, "opx": 1.02}, "py": {"inc": .93, "ecl": .85, "opx": .96}}
CC = {"nii": 68, "fee": 0, "ins": 0, "fvtpl": 24, "ooi": 8, "ecl": 0, "staff": -55, "ga": -95, "da": -18,
      "loans": (0.4, 0.4), "dep": (1.2, 1.3), "tgt": {"inc": 1.08, "ecl": 1, "opx": .97}, "py": {"inc": .86, "ecl": 1, "opx": 1.05}}
CIB_TP = {"CIB_HK": ({"inc": 1.03, "ecl": 1.2, "opx": 1.02}, {"inc": .95, "ecl": .8, "opx": .97}),
          "CIB_SG": ({"inc": 1.05, "ecl": 1.1, "opx": 1.01}, {"inc": .92, "ecl": .9, "opx": .96}),
          "CIB_UK": ({"inc": .98, "ecl": 1.15, "opx": 1.03}, {"inc": .97, "ecl": .7, "opx": .98})}
UNIT_ENT = {"MY": "MYB", "CC": "GHC", "CIB_HK": "HKB", "CIB_SG": "SGB", "CIB_UK": "UKNB"}

# Cost centres: (suffix, name, MR line, {account: weight}); accounts map to IFRS lines in generate.ACCOUNTS
CC_IWPB = [c for c in G.COST_CENTRES]
CC_CIB = [
    ("GTS-01", "Global payments and trade", "OPX_DC", {"61010": 30, "61020": 4, "61030": 3, "61040": 2, "63030": 6, "62010": 6}),
    ("CB-01", "Commercial banking relationship teams", "OPX_DC", {"61010": 34, "61020": 4, "61030": 3, "66010": 4, "62010": 5}),
    ("MSS-01", "Markets and securities services", "OPX_DC", {"61010": 36, "61020": 4, "61030": 3, "61050": 6, "63010": 8, "64020": 2}),
    ("GTS-01", "Global payments and trade", "OPX_VP", {"61100": 30}),
    ("CB-01", "Commercial banking relationship teams", "OPX_VP", {"61100": 30}),
    ("MSS-01", "Markets and securities services", "OPX_VP", {"61100": 40}),
    ("TECH-04", "Technology services", "OPX_IC", {"68010": 30, "63010": 6, "63020": 10, "69020": 9}),
    ("OPS-02", "Operations", "OPX_IC", {"68020": 22, "61010": 6}),
    ("GRP-03", "Group functions", "OPX_IC", {"68030": 18, "64030": 2, "64010": 4}),
    ("PROP-01", "Property and facilities", "OPX_IC", {"62010": 6, "62030": 2, "69010": 7}),
]
CC_CC = [
    ("TRS-01", "Group treasury", "OPX_DC", {"61010": 20, "61020": 3, "61030": 2, "63010": 4}),
    ("HOL-01", "Holding company and board", "OPX_DC", {"61010": 12, "64020": 8, "64030": 6, "64010": 10}),
    ("TRS-01", "Group treasury", "OPX_VP", {"61100": 20}),
    ("HOL-01", "Holding company and board", "OPX_VP", {"61100": 10}),
    ("TECH-90", "Central technology and change", "OPX_IC", {"63010": 14, "63020": 16, "63030": 10, "61050": 8, "69020": 12}),
    ("GRP-90", "Unallocated group functions", "OPX_IC", {"61010": 14, "64010": 8, "62010": 6, "69010": 5}),
]
BUCKET = {"Employee compensation and benefits": "staff", "General and administrative expenses": "ga", "Depreciation and amortisation": "da"}


def _cells(unit, templates, p):
    """Fusion cells for one market: each month's IFRS cost line (staff, ga, da) spread over its accounts by weight, with a
    small fixed pattern so months differ. Returns rows like the app's cells: mk, cc, ccn, acct, an, cat, mr, m."""
    flat = [(cc, acct, wt) for cc in templates for acct, wt in cc[3].items()]
    out = {}
    for b in ("staff", "ga", "da"):
        sel = [(cc, acct, wt) for cc, acct, wt in flat if BUCKET[G.ACCOUNTS[acct][2]] == b]
        tw = sum(wt for _, _, wt in sel)
        for j, (cc, acct, wt) in enumerate(sel):
            an, cat, _, _ = G.ACCOUNTS[acct]
            k = (cc[0], acct, cc[2])
            row = out.setdefault(k, {"mk": unit, "cc": f"{unit.replace('_', '-')}-{cc[0]}", "ccn": cc[1], "acct": acct, "an": an,
                                     "cat": cat, "mr": cc[2], "m": [0.0] * 10})
            for i, month in enumerate(G.MONTHS):
                wig = 1 + .06 * ((i * 7 + j * 3) % 5 - 2) / 2
                row["m"][i] += -p[b] * G.W[month] * wt / tw * wig
    rows = list(out.values())
    # rescale so each bucket-month total is exact
    for b in ("staff", "ga", "da"):
        sel = [r for r in rows if BUCKET[G.ACCOUNTS[r["acct"]][2]] == b]
        for i, month in enumerate(G.MONTHS):
            s = sum(r["m"][i] for r in sel)
            f = -p[b] * G.W[month] / s if s else 0
            for r in sel:
                r["m"][i] *= f
    for r in rows:
        r["m"] = [round(x, 4) for x in r["m"]]
    return rows


def _ifrs(p, month):
    w = G.W[month]
    v = {"IFRS_NII": p["nii"] * w, "IFRS_FEE": p["fee"] * w, "IFRS_INS": p.get("ins", 0) * w, "IFRS_FVTPL": p["fvtpl"] * w,
         "IFRS_OOI": p["ooi"] * w, "IFRS_ECL": p["ecl"] * w, "IFRS_STAFF": p["staff"] * w, "IFRS_GA": p["ga"] * w,
         "IFRS_DA": p["da"] * w, "IFRS_OTHX": 0.0}
    v["IFRS_TOI"] = sum(v[k] for k in ("IFRS_NII", "IFRS_FEE", "IFRS_INS", "IFRS_FVTPL", "IFRS_OOI"))
    v["IFRS_OPEX"] = sum(v[k] for k in ("IFRS_STAFF", "IFRS_GA", "IFRS_DA", "IFRS_OTHX"))
    v["IFRS_PBT"] = v["IFRS_TOI"] + v["IFRS_ECL"] + v["IFRS_OPEX"]
    return v


def _bal(p, measure, i):
    py, a = p[measure]
    return py + (a - py) * (i + 1) / len(G.MONTHS)


def _income_lines(kind, v):
    """TM1 income lines for one month of IFRS summary values."""
    if kind == "iwpb":  # same mapping as the pilot markets, reversed: MR NII includes the FVTPL share
        nii = v["IFRS_NII"] + v["IFRS_FVTPL"]
        return {"NII_RETAIL": nii * .74, "NII_PB": nii * .12, "NII_OTH": nii * .14, "FEE_RETAIL": v["IFRS_FEE"] * .15,
                "WLT_INV": v["IFRS_FEE"] * .53, "WLT_PB": v["IFRS_FEE"] * .32, "WLT_INS": v["IFRS_INS"]}
    if kind == "cib":
        return {"CIB_NII": v["IFRS_NII"], "CIB_FEE": v["IFRS_FEE"], "CIB_MKT": v["IFRS_FVTPL"] + v["IFRS_OOI"]}
    return {"CC_TRS": v["IFRS_NII"] + v["IFRS_FVTPL"] + v["IFRS_OOI"] + v["IFRS_FEE"]}


def _unit(unit, kind, p, templates, tp):
    cells = _cells(unit, templates, p)
    tm1 = {ver: defaultdict(lambda: [0.0] * 10) for ver in ("Actual", "Target", "PY")}
    ifrs = defaultdict(lambda: [0.0] * 10)
    for i, month in enumerate(G.MONTHS):
        v = _ifrs(p, month)
        for k, x in v.items():
            ifrs[k][i] = round(x, 4)
        ifrs["IFRS_LOANS"][i] = round(_bal(p, "loans", i), 4)
        ifrs["IFRS_DEPS"][i] = round(_bal(p, "dep", i), 4)
        act = _income_lines(kind, v)
        act["ECL"] = v["IFRS_ECL"]
        for mr in ("OPX_DC", "OPX_VP", "OPX_IC"):
            act[mr] = -sum(c["m"][i] for c in cells if c["mr"] == mr)
        for ver, f in (("Actual", None), ("Target", tp[0]), ("PY", tp[1])):
            for line, x in act.items():
                g = "ecl" if line == "ECL" else "opx" if line.startswith("OPX") else "inc"
                tm1[ver][line][i] = round(x * (f[g] if f else 1), 4)
    return {"tm1": {ver: dict(x) for ver, x in tm1.items()}, "ifrs": dict(ifrs), "cells": cells}


def _entity(mk, p):
    """IFRS primary statements and FINREP rows for a stand-alone entity, as cib.build does."""
    tax = FT.PARAMS[mk]["tax"]
    is_, bs = defaultdict(lambda: [[0.0] * 10, [0.0] * 10]), defaultdict(lambda: [0.0] * 10)
    y, fr, prev = defaultdict(float), {}, None
    for i, month in enumerate(G.MONTHS):
        v = _ifrs(p, month)
        for k, x in v.items():
            y[k] += x
        st = IS.income_statement(v, tax)
        for code, _, _ in IS.IS_LINES:
            is_[code][0][i] = st[code]
            is_[code][1][i] = (is_[code][1][i - 1] if i else 0.0) + st[code]
        loans, deps = _bal(p, "loans", i) * 1000, _bal(p, "dep", i) * 1000
        b = IS.balance_sheet(mk, loans, deps, dict(y), (i + 1) / 3 - 1)
        if IS.INSURER_ASSETS == 0:
            inv = -b["BS_INSL"]
            b["BS_INSL"], b["BS_OTHA"], b["BS_TL"], b["BS_TA"] = 0.0, b["BS_OTHA"] + inv, b["BS_TL"] + inv, b["BS_TA"] + inv
            b["BS_TLE"] = b["BS_TL"] + b["BS_TE"]
        for code, _, _, _ in IS.BS_LINES:
            bs[code][i] = b[code]
        if month in G.QUARTER_ENDS:
            rows = [("F 02.00", label, "Current period", amt) for label, amt in G.finrep_pl(y)]
            disc, prev = FT.disclosures(mk, loans, deps, y, prev, list(G.QUARTER_ENDS).index(month))
            rows += [(t, rl, cl, amt) for t, _, rl, _, cl, amt in disc]
            fr[G.month_end(month).isoformat()] = rows
    return {"is": dict(is_), "bs": dict(bs), "fr": fr}


def build():
    """{"units": {unit: {tm1, ifrs, cells}}, "entities": {MYB, GHC: {is, bs, fr}}}"""
    units = {"MY": _unit("MY", "iwpb", MY, CC_IWPB, (MY["tgt"], MY["py"])), "CC": _unit("CC", "cc", CC, CC_CC, (CC["tgt"], CC["py"]))}
    for ent, prof in CIB.PROFILE.items():
        u = "CIB_" + prof["mk"]
        units[u] = _unit(u, "cib", {**prof, "ins": 0, "ooi": 0}, CC_CIB, CIB_TP[u])
    ents = {"MYB": _entity("MY", MY)}
    with CIB._cib_mix():  # the holding company has no insurance or retail book
        ents["GHC"] = _entity("CC", CC)
    return {"units": units, "entities": ents}


if __name__ == "__main__":
    b = build()
    for u, x in b["units"].items():
        pbt = sum(sum(v) for k, v in x["tm1"]["Actual"].items())
        print(u, "TM1 PBT", round(pbt, 1), "IFRS PBT", round(sum(x["ifrs"]["IFRS_PBT"]), 1),
              "cells", round(sum(sum(c["m"]) for c in x["cells"]), 1), "opex", round(-sum(x["ifrs"]["IFRS_OPEX"]), 1))
    for e, x in b["entities"].items():
        print(e, "PBT", round(x["is"]["IS_PBT"][1][9], 1), "TA", round(x["bs"]["BS_TA"][9], 1), "TA-TLE", round(x["bs"]["BS_TA"][9] - x["bs"]["BS_TLE"][9], 6))
