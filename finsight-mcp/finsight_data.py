"""Read-only access to the FinSight pilot data (TM1, Saracen IFRS and FINREP, Fusion, HMI and BFA).

All figures are synthetic and in USD millions unless a field says otherwise. The data is the same data.json the
FinSight app reads, so the server, the goal runner and the app always agree.

Scopes follow management reporting: an operating segment (IWPB, CIB, UK, HK, CC), one of its markets
(SG, MY, CIB_HK, CIB_SG, CIB_UK, UK, HK, CC) or GROUP (the five segments added up). IFRS and FINREP are by legal entity
(HKB, SGB, MYB, UKRB, UKNB, GHC) or consolidation level (GROUP, ASIA, UKH).
"""
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("FINSIGHT_DATA", HERE.parent / "finsight-app" / "data.json"))
D = json.loads(DATA.read_text())

MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct"]
SEGM = {s["id"]: s["m"] for s in D["segments"]}
SEG_NAME = {s["id"]: s["n"] for s in D["segments"]}
NAMES = {"GROUP": "Group", **D["unitNames"], **SEG_NAME}
GROUPS = {
    "nii": ["NII_RETAIL", "NII_PB", "NII_OTH", "CIB_NII", "CC_TRS"], "fees": ["FEE_RETAIL", "CIB_FEE", "CIB_MKT"],
    "wealth": ["WLT_INV", "WLT_PB", "WLT_INS"], "ecl": ["ECL"], "opex": ["OPX_DC", "OPX_VP", "OPX_IC"],
}
GROUPS["revenue"] = GROUPS["nii"] + GROUPS["fees"] + GROUPS["wealth"]
GROUPS["pbt"] = GROUPS["revenue"] + GROUPS["ecl"] + GROUPS["opex"]
ENT_LEVELS = {l["id"]: l for l in D["org"]["levels"]}
ENTITIES = {e["id"]: e for e in D["org"]["entities"]}


class ScopeError(ValueError):
    pass


def r1(x):
    return round(float(x), 1)


def month_index(month):
    """'2026-10', 'Oct', 'October 2026' or 10 -> 0-based index (Jan = 0)."""
    m = str(month).strip()
    if m.isdigit():
        i = int(m) - 1
    elif m[:4] == "2026" and len(m) >= 7:
        i = int(m[5:7]) - 1
    else:
        i = next((j for j, n in enumerate(MON) if m.lower().startswith(n.lower())), -1)
    if not 0 <= i <= 9:
        raise ScopeError("The pilot data runs from 2026-01 to 2026-10.")
    return i


def period(i):
    return f"2026-{i + 1:02d}"


def units(scope):
    s = str(scope or "GROUP").upper().replace(" ", "_")
    s = {"ALL": "GROUP", "GLOBAL_IWPB": "IWPB", "GLOBAL_CIB": "CIB", "CORPORATE_CENTRE": "CC", "MALAYSIA": "MY", "SINGAPORE": "SG", "HONG_KONG": "HK"}.get(s, s)
    if s == "GROUP":
        return s, list(D["markets"])
    if s in SEGM:
        return s, list(SEGM[s])
    if s in D["markets"]:
        return s, [s]
    raise ScopeError(f"Unknown scope {scope}. Use GROUP, a segment ({', '.join(SEGM)}) or a market ({', '.join(D['markets'])}).")


def segment_of(unit):
    return next((g for g, ms in SEGM.items() if unit in ms), unit)


def tm1(line, ver, upto, ms, ytd=True):
    return sum(sum(D["tm1"][k][ver][line][: upto + 1]) if ytd else D["tm1"][k][ver][line][upto] for k in ms)


def tm1_group(g, ver, upto, ms, ytd=True):
    return sum(tm1(l, ver, upto, ms, ytd) for l in GROUPS[g])


def lines_in(ms):
    return [l for l in D["tm1Names"] if any(any(D["tm1"][k][v][l]) for k in ms for v in ("Actual", "Target", "PY"))]


def ifrs_line(code, upto, ms):
    return sum(sum(D["ifrs"][k][code][: upto + 1]) for k in ms)


# TM1 -> Saracen IFRS mapping table (the same owned table the app shows)
def _nii(u, ms):
    return sum(tm1(l, "Actual", u, ms) for l in ("NII_RETAIL", "NII_PB", "NII_OTH"))


MAP = [
    ("Net interest income", "IFRS_NII", lambda u, m: _nii(u, m) * .97 + tm1("CIB_NII", "Actual", u, m) + tm1("CC_TRS", "Actual", u, m) * .68),
    ("Net fee income", "IFRS_FEE", lambda u, m: sum(tm1(l, "Actual", u, m) for l in ("FEE_RETAIL", "WLT_INV", "WLT_PB", "CIB_FEE"))),
    ("Insurance service result", "IFRS_INS", lambda u, m: tm1("WLT_INS", "Actual", u, m)),
    ("Trading income (FVTPL)", "IFRS_FVTPL", lambda u, m: _nii(u, m) * .03 + tm1("CIB_MKT", "Actual", u, m) + tm1("CC_TRS", "Actual", u, m) * .24),
    ("Other operating income", "IFRS_OOI", lambda u, m: tm1("CC_TRS", "Actual", u, m) * .08),
    ("Total operating income", "IFRS_TOI", lambda u, m: tm1_group("revenue", "Actual", u, m)),
    ("Expected credit losses", "IFRS_ECL", lambda u, m: tm1_group("ecl", "Actual", u, m)),
    ("Operating expenses", "IFRS_OPEX", lambda u, m: tm1_group("opex", "Actual", u, m)),
    ("Profit before tax", "IFRS_PBT", lambda u, m: tm1_group("pbt", "Actual", u, m)),
]


def entity_members(entity):
    e = str(entity).upper()
    if e in ENT_LEVELS:
        return e, ENT_LEVELS[e]["of"], [ENT_LEVELS[e]["elim"]]
    if e in ENTITIES and ENTITIES[e].get("live"):
        return e, [e], []
    raise ScopeError(f"Unknown legal entity {entity}. Use one of {', '.join(list(ENT_LEVELS) + [k for k, x in ENTITIES.items() if x.get('live')])}.")


def entity_name(e):
    return ENT_LEVELS[e]["n"] if e in ENT_LEVELS else ENTITIES[e]["n"]


def ip_sum(keys, stmt, code, u, ytd=True):
    t = 0.0
    for k in keys:
        row = D["ifrsPrimary"][k][stmt].get(code)
        if row is None:
            continue
        t += (row[1][u] if ytd else row[0][u]) if stmt == "is" else row[u]
    return t


def ic_income(k, code, u):
    """Intragroup income or expense in entity k's own statements for an IFRS line, YTD."""
    t = 0.0
    for x in D["org"]["ic"]:
        v = sum(x["income"][: u + 1])
        loan = x["kind"] == "loan"
        hit = (["IS_NII", "IS_TOI", "IS_PBT"] if loan else ["IS_TOI", "IS_PBT"]) if x["from"] == k else \
              (["IS_NII", "IS_TOI", "IS_PBT"] if loan else ["IS_OPEX", "IS_PBT"]) if x["to"] == k else []
        if code in hit:
            t += v if x["from"] == k else -v
    return t


def quarter_refs(upto=9):
    return sorted(q for q in D["finrep"]["HKB"] if int(q[5:7]) - 1 <= upto)


def finrep_cells(keys, ref, template):
    M = D["finrepMeta"].get(template)
    if not M:
        raise ScopeError(f"Unknown FINREP template {template}. Templates: {', '.join(sorted(D['finrepMeta']))}.")
    out = {}
    for k in keys:
        for ri, ci, a in D["finrep"].get(k, {}).get(ref, {}).get(template, []):
            key = (M["rows"][ri][1], M["cols"][ci][1])
            out[key] = out.get(key, 0.0) + a
    return M, out


# ---------------------------------------------------------------------------------------------------------------------
# IFRS to FINREP lineage: each IFRS line and the FINREP template cells it is built from (same map as the app)
# ---------------------------------------------------------------------------------------------------------------------
_CASH, _AC = "Cash, cash balances at central banks and other demand deposits", "Financial liabilities measured at amortised cost"
_CI = [c for s in ("Stage 1", "Stage 2", "Stage 3") for c in (("F 04.04.1", "Loans and advances · Credit institutions", "Gross carrying amount · " + s, 1),
                                                              ("F 04.04.1", "Loans and advances · Credit institutions", "Accumulated impairment · " + s, -1))]
_DB = ("F 08.01", "Deposits · Credit institutions", "Amortised cost", 1)
_c = lambda t: (lambda r, s=1: (t, r, None, s))
_l1, _l2, _l3, _p2 = _c("F 01.01"), _c("F 01.02"), _c("F 01.03"), _c("F 02.00")
_OPX = ["(Administrative expenses) · (Staff expenses)", "(Administrative expenses) · (Other administrative expenses)", "(Depreciation)", "(Provisions or (-) reversal of provisions)"]
LINEAGE = {
    "bs": [
        (["BS_CASH"], [_l1(_CASH + " · Cash on hand"), _l1(_CASH + " · Cash balances at central banks")], None),
        (["BS_TRADA"], [_l1("Financial assets held for trading")], None),
        (["BS_FVTPLA"], [_l1("Non-trading financial assets mandatorily at fair value through profit or loss")], "ins"),
        (["BS_DERA"], [_l1("Derivatives – Hedge accounting")], None),
        (["BS_LOANB"], _CI + [_l1(_CASH + " · Other demand deposits")], None),
        (["BS_LOANC"], [_l1("Financial assets at amortised cost · Loans and advances")] + [(t, r, c, -x) for t, r, c, x in _CI], None),
        (["BS_FININV"], [_l1("Financial assets at fair value through other comprehensive income"), _l1("Financial assets at amortised cost · Debt securities")], "ins"),
        (["BS_INTANG"], [_l1("Intangible assets")], None),
        (["BS_PPE"], [_l1("Tangible assets")], None),
        (["BS_TAXA"], [_l1("Tax assets")], None),
        (["BS_OTHA"], [_l1("Other assets"), _l1("Investments in subsidiaries, joint ventures and associates")], "inv"),
        (["BS_TA"], [_l1("TOTAL ASSETS")], "tot"),
        (["BS_DEPB"], [_DB], None),
        (["BS_CUSTAC"], [_l2(_AC + " · Deposits"), _DB[:3] + (-1,)], None),
        (["BS_TRADL"], [_l2("Financial liabilities held for trading")], None),
        (["BS_FVL"], [_l2("Financial liabilities designated at fair value through profit or loss")], None),
        (["BS_DERL"], [_l2("Derivatives – Hedge accounting")], None),
        (["BS_DEBT"], [_l2(_AC + " · Debt securities issued")], None),
        (["BS_INSL"], [], "insl"),
        (["BS_TAXL"], [_l2("Tax liabilities")], None),
        (["BS_PROV"], [_l2("Provisions")], None),
        (["BS_OTHL"], [_l2(_AC + " · Other financial liabilities"), _l2("Other liabilities")], None),
        (["BS_TL"], [_l2("TOTAL LIABILITIES")], "tot"),
        (["BS_CAP"], [_l3("Capital")], None),
        (["BS_SHP"], [_l3("Share premium")], None),
        (["BS_OTHR"], [_l3("Accumulated other comprehensive income"), _l3("Other reserves")], None),
        (["BS_RE"], [_l3("Retained earnings"), _l3("Profit or loss attributable to owners of the parent")], None),
        (["BS_TE"], [_l3("TOTAL EQUITY")], "tot"),
        (["BS_TLE"], [_l3("TOTAL EQUITY AND TOTAL LIABILITIES")], "tot")],
    "is": [
        (["IS_INT_INC"], [_p2("Interest income")], None),
        (["IS_INT_EXP"], [_p2("(Interest expenses)")], None),
        (["IS_NII"], [_p2("Interest income"), _p2("(Interest expenses)")], "sub"),
        (["IS_FEE_INC"], [_p2("Fee and commission income")], None),
        (["IS_FEE_EXP"], [_p2("(Fee and commission expenses)")], None),
        (["IS_FEE"], [_p2("Fee and commission income"), _p2("(Fee and commission expenses)")], "sub"),
        (["IS_FVTPL"], [_p2("Gains or losses on financial assets and liabilities held for trading, net")], None),
        (["IS_INS"], [_p2("Insurance service result")], None),
        (["IS_OOI"], [_p2("Other operating income")], None),
        (["IS_TOI"], [_p2("TOTAL OPERATING INCOME, NET")], "sub"),
        (["IS_ECL"], [_p2("(Impairment or (-) reversal of impairment on financial assets not measured at FVTPL)")], None),
        (["IS_STAFF"], [_p2(_OPX[0])], None),
        (["IS_GA"], [_p2(_OPX[1])], None),
        (["IS_DEP", "IS_AMORT"], [_p2(_OPX[2])], None),
        (["IS_OTHX"], [_p2(_OPX[3])], None),
        (["IS_OPEX"], [_p2(r) for r in _OPX], "sub"),
        (["IS_PBT"], [_p2("PROFIT OR (-) LOSS BEFORE TAX FROM CONTINUING OPERATIONS")], "sub"),
        (["IS_PAT_OWN"], [_l3("Profit or loss attributable to owners of the parent")], "sub")]}


def lineage(keys, ref):
    """Trace every IFRS line to its FINREP cells at a quarter end. Unrounded; each row has ifrs, finrep, scope, unexplained, status."""
    qi = int(ref[5:7]) - 1
    names = {x[0]: x[1] for x in D["ifrsPrimaryMeta"]["bs"] + D["ifrsPrimaryMeta"]["is"]}
    cache = {}

    def cell(t, r, c):
        if t not in cache:
            cache[t] = finrep_cells(keys, ref, t)
        M, v = cache[t]
        return v.get((r, c or M["cols"][0][1]), 0.0), (c or M["cols"][0][1])

    def rref(t, r):
        x = next((z for z in D["finrepMeta"][t]["rows"] if z[1] == r), None)
        return ("r" + x[0].replace(" (to confirm)", "")) if x and x[0] else ""
    out = {}
    for st in ("bs", "is"):
        rows = []
        for codes, comps, kind in LINEAGE[st]:
            cells = []
            for t, r, c, s in comps:
                v, col = cell(t, r, c)
                cells.append({"template": t, "row_ref": rref(t, r), "row": r, "column": col, "sign": s, "amount": v * s})
            a = sum(ip_sum(keys, st, c, qi) for c in codes)
            rows.append({"id": codes[0], "line": "Depreciation and amortisation" if codes == ["IS_DEP", "IS_AMORT"] else names[codes[0]], "kind": kind,
                         "ifrs": a, "finrep": sum(x["amount"] for x in cells), "scope": 0.0, "unexplained": 0.0, "cells": cells})
        if st == "bs":
            R = {x["id"]: x for x in rows}
            for x in rows:
                if x["kind"] in ("ins", "inv", "insl"):
                    x["scope"] = x["ifrs"] - x["finrep"]
            r260 = cell("F 01.01", "Investments in subsidiaries, joint ventures and associates", None)[0]
            O = R["BS_OTHA"]
            if O["scope"] > 0:
                O["unexplained"], O["scope"] = O["scope"], 0.0
            elif O["scope"] < -r260:
                O["unexplained"], O["scope"] = O["scope"] + r260, -r260
            add = R["BS_FVTPLA"]["scope"] + R["BS_FININV"]["scope"] + O["scope"]
            L = R["BS_INSL"]
            L["unexplained"], L["scope"] = L["scope"] - add, add
            for k in ("BS_TA", "BS_TL", "BS_TLE"):
                R[k]["scope"] = add
            for x in rows:
                if x["kind"] not in ("ins", "inv", "insl"):
                    x["unexplained"] = x["ifrs"] - x["finrep"] - x["scope"]
        else:
            for x in rows:
                x["unexplained"] = x["ifrs"] - x["finrep"]
        for x in rows:
            x["status"] = "break" if abs(x["unexplained"]) >= .05 else "scope" if abs(x["scope"]) >= .05 else "tie"
        out[st] = rows
    return out
