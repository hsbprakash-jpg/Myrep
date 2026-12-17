"""Legal-entity layer for the FinSight pilot.

Management reporting (TM1) is by business line and market. IFRS and FINREP are by legal entity. This module turns the
pilot's market-level Saracen data (the IWPB contribution in each market) into legal-entity statements:

  HKB   Hong Kong bank            = Hong Kong
  SGB   Singapore bank            = Singapore
  UKNB  UK non-ring-fenced bank   = the UK private bank share, taken from the clean dataset so it carries no planted fault
  UKRB  UK ring-fenced bank       = UK minus UKNB, so it keeps the UK planted faults exactly

CIB has no TM1 data in the pilot, so its contribution comes from finsight-synthetic-data/cib.py (IFRS and FINREP built
with the same Saracen builders) and is added to the Hong Kong, Singapore and UK non-ring-fenced banks.

It then books four synthetic intragroup transactions on the entities and builds the eliminations that remove them at
each consolidation level (Asia sub-group, UK holding, Group). Entity and elimination keys are added next to the market keys
in ifrsPrimary and finrep, so any code that sums keys gets consolidated figures. Generic entity names only.
"""
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "finsight-synthetic-data"))
import cib as CIB  # noqa: E402
import segments as SEG  # noqa: E402

UKNB_SHARE = 0.33  # UK private banking share of UK IWPB revenue, Jan to Oct 2026 TM1 Actual
ENTITIES = [
    {"id": "HKB", "n": "Hong Kong bank", "geo": "HK", "reg": "HKMA", "fw": "HKMA returns; FINREP-format view for group reporting", "biz": ["Hong Kong", "CIB"], "seg": "HK", "live": True},
    {"id": "SGB", "n": "Singapore bank", "geo": "SG", "reg": "MAS", "fw": "MAS Notice 610; FINREP-format view for group reporting", "biz": ["IWPB", "CIB"], "seg": "IWPB", "live": True},
    {"id": "MYB", "n": "Malaysia bank", "geo": "MY", "reg": "BNM", "fw": "BNM returns; FINREP-format view for group reporting", "biz": ["IWPB"], "seg": "IWPB", "live": True},
    {"id": "UKRB", "n": "UK ring-fenced bank", "geo": "UK", "reg": "PRA", "fw": "UK FINREP (PRA)", "biz": ["UK"], "seg": "UK", "live": True},
    {"id": "UKNB", "n": "UK non-ring-fenced bank", "geo": "UK", "reg": "PRA", "fw": "UK FINREP (PRA)", "biz": ["UK private bank", "CIB"], "seg": "UK", "live": True},
    {"id": "GHC", "n": "Group holding company", "geo": "CC", "reg": "PRA", "fw": "UK FINREP (PRA), holding company", "biz": ["Corporate Centre"], "seg": "CC", "live": True},
    {"id": "USB", "n": "US bank", "geo": "US", "reg": "Federal Reserve, OCC", "fw": "FR Y-9C and call reports", "biz": ["CIB"], "seg": "CIB", "live": False},
]
LEVELS = [
    {"id": "GROUP", "n": "Group consolidated", "of": ["HKB", "SGB", "MYB", "UKRB", "UKNB", "GHC"], "elim": "E_GRP"},
    {"id": "ASIA", "n": "Asia sub-group", "of": ["HKB", "SGB", "MYB"], "elim": "E_ASIA"},
    {"id": "UKH", "n": "UK holding", "of": ["UKRB", "UKNB"], "elim": "E_UKH"},
]
BOOKING = [  # operating segment, market, management lines, legal entity
    ["HK", "HK", "All lines", "HKB"], ["IWPB", "SG", "All lines", "SGB"], ["IWPB", "MY", "All lines", "MYB"],
    ["UK", "UK", "Retail banking, wealth and insurance (NII_RETAIL, NII_OTH, FEE_RETAIL, WLT_INV, WLT_INS)", "UKRB"],
    ["UK", "UK", "Private bank (NII_PB, WLT_PB)", "UKNB"],
    ["CIB", "CIB_HK", "All lines", "HKB"], ["CIB", "CIB_SG", "All lines", "SGB"], ["CIB", "CIB_UK", "All lines", "UKNB"], ["CIB", "CIB_US", "All lines", "USB"],
    ["CC", "CC", "All lines", "GHC"],
]
# Intragroup: from, to, kind, balance $m, annual rate or monthly fee
IC = [
    {"id": "IC1", "from": "HKB", "to": "SGB", "kind": "loan", "n": "Term funding from the Hong Kong bank to the Singapore bank", "bal": 400.0, "rate": 0.04},
    {"id": "IC2", "from": "UKNB", "to": "UKRB", "kind": "loan", "n": "Deposit placed by the UK non-ring-fenced bank with the ring-fenced bank", "bal": 150.0, "rate": 0.035},
    {"id": "IC3", "from": "HKB", "to": "SGB", "kind": "fee", "n": "Technology services recharged by the Hong Kong bank to the Singapore bank", "fee": 0.6},
    {"id": "IC4", "from": "HKB", "to": "UKNB", "kind": "fee", "n": "Technology services recharged by the Hong Kong bank to the UK non-ring-fenced bank", "fee": 0.4},
]
CASH = "Cash, cash balances at central banks and other demand deposits"
# FINREP cells moved by intragroup items (template, row, column); columns default to the first
FR_IC = {
    "loan_asset": [("F 01.01", "TOTAL ASSETS", None), ("F 01.01", "Financial assets at amortised cost", None), ("F 01.01", "Financial assets at amortised cost · Loans and advances", None),
                   ("F 04.04.1", "Loans and advances", "Gross carrying amount · Stage 1"), ("F 04.04.1", "Loans and advances · Credit institutions", "Gross carrying amount · Stage 1"),
                   ("F 05.01", "Other term loans", "Credit institutions"), ("F 05.01", "LOANS AND ADVANCES", "Credit institutions"),
                   ("F 18.00", "Loans and advances", "Gross carrying amount"), ("F 18.00", "Loans and advances", "Performing"),
                   ("F 18.00", "Loans and advances · Credit institutions", "Gross carrying amount"), ("F 18.00", "Loans and advances · Credit institutions", "Performing"),
                   ("F 18.00", "Loans and advances", "Performing · not past due or past due <= 30 days"),
                   ("F 18.00", "Loans and advances · Credit institutions", "Performing · not past due or past due <= 30 days")],
    "deposit": [("F 01.02", "Financial liabilities measured at amortised cost", None), ("F 01.02", "Financial liabilities measured at amortised cost · Deposits", None),
                ("F 01.02", "TOTAL LIABILITIES", None), ("F 01.03", "TOTAL EQUITY AND TOTAL LIABILITIES", None),
                ("F 08.01", "Deposits · Credit institutions", None), ("F 08.01", "Deposits · Credit institutions · Deposits with agreed maturity", None),
                ("F 08.01", "DEPOSITS", None), ("F 08.01", "FINANCIAL LIABILITIES AT AMORTISED COST", None)],
    "cash": [("F 01.01", CASH, None), ("F 01.01", CASH + " · Cash balances at central banks", None), ("F 01.01", "TOTAL ASSETS", None)],
    "equity": [("F 01.03", "Profit or loss attributable to owners of the parent", None), ("F 01.03", "TOTAL EQUITY", None),
               ("F 01.03", "TOTAL EQUITY AND TOTAL LIABILITIES", None)],
    "int_inc": [("F 02.00", "Interest income", None)], "int_exp": [("F 02.00", "(Interest expenses)", None)],
    "ooi": [("F 02.00", "Other operating income", None)], "ga": [("F 02.00", "(Administrative expenses) · (Other administrative expenses)", None)],
    "pbt": [("F 02.00", "PROFIT OR (-) LOSS BEFORE TAX FROM CONTINUING OPERATIONS", None)],
    "toi": [("F 02.00", "TOTAL OPERATING INCOME, NET", None)],
}
QM = {"2026-03-31": 2, "2026-06-30": 5, "2026-09-30": 8}
IS_PARENT = {"IS_INT_INC": "IS_NII", "IS_INT_EXP": "IS_NII", "IS_NII": "IS_TOI", "IS_OOI": "IS_TOI", "IS_TOI": "IS_NOI", "IS_NOI": "IS_OP",
             "IS_GA": "IS_OPEX", "IS_OPEX": "IS_OP", "IS_OP": "IS_PBT", "IS_PBT": "IS_PAT", "IS_PAT": "IS_PAT_OWN"}
BS_PARENT = {"BS_CASH": "BS_TA", "BS_LOANB": "BS_TA", "BS_DEPB": "BS_TL", "BS_TL": "BS_TLE", "BS_RE": "BS_TSE", "BS_TSE": "BS_TE", "BS_TE": "BS_TLE"}


def _blank_ip():
    return {"is": defaultdict(lambda: [[0.0] * 10, [0.0] * 10]), "bs": defaultdict(lambda: [0.0] * 10)}


def _chain(parent, code):
    out = [code]
    while out[-1] in parent:
        out.append(parent[out[-1]])
    return out


def _add_is(ip, code, month_deltas):
    for c in _chain(IS_PARENT, code):
        row = ip["is"][c]
        run = 0.0
        for i, v in enumerate(month_deltas):
            run += v
            row[0][i] = round(row[0][i] + v, 3)
            row[1][i] = round(row[1][i] + run, 3)


def _add_bs(ip, code, deltas):
    for c in _chain(BS_PARENT, code):
        row = ip["bs"][c]
        for i, v in enumerate(deltas):
            row[i] = round(row[i] + v, 2)


class _Cells:
    """Editable FINREP cells for one key: {ref: {template: {(row_i, col_i): amount}}}, indexed by finrepMeta labels."""
    def __init__(self, meta, src=None):
        self.meta, self.c = meta, defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
        for ref, tpls in (src or {}).items():
            for t, cells in tpls.items():
                for r, c, v in cells:
                    self.c[ref][t][(r, c)] += v

    def idx(self, t, row, col):
        m = self.meta[t]
        ri = next(i for i, x in enumerate(m["rows"]) if x[1] == row)
        ci = 0 if col is None else next(i for i, x in enumerate(m["cols"]) if x[1] == col)
        return ri, ci

    def add(self, ref, t, row, col, v):
        self.c[ref][t][self.idx(t, row, col)] += v

    def put(self, group, ref, v):
        for t, row, col in FR_IC[group]:
            self.add(ref, t, row, col, v)

    def out(self):
        return {ref: {t: [[r, c, round(v, 2)] for (r, c), v in sorted(cells.items())] for t, cells in tpls.items()} for ref, tpls in self.c.items()}


def build(out, clean_ip, clean_fr):
    """Add entity and elimination keys to out['ifrsPrimary'] and out['finrep'], and entity checks and org metadata."""
    IP, FR = out["ifrsPrimary"], out["finrep"]
    s = UKNB_SHARE
    # 1. Entity IFRS primary statements before intragroup
    ent = {"HKB": IP["HK"], "SGB": IP["SG"]}
    nb, rb = _blank_ip(), _blank_ip()
    for code, (mon, ytd) in IP["UK"]["is"].items():
        cm, cy = clean_ip["UK"]["is"][code]
        nb["is"][code] = [[round(x * s, 3) for x in cm], [round(x * s, 3) for x in cy]]
        rb["is"][code] = [[round(a - b, 3) for a, b in zip(mon, nb["is"][code][0])], [round(a - b, 3) for a, b in zip(ytd, nb["is"][code][1])]]
    for code, bal in IP["UK"]["bs"].items():
        nb["bs"][code] = [round(x * s, 2) for x in clean_ip["UK"]["bs"][code]]
        rb["bs"][code] = [round(a - b, 2) for a, b in zip(bal, nb["bs"][code])]
    ent["UKNB"], ent["UKRB"] = nb, rb
    ent = {k: {"is": defaultdict(lambda: [[0.0] * 10, [0.0] * 10], {c: [list(v[0]), list(v[1])] for c, v in x["is"].items()}),
               "bs": defaultdict(lambda: [0.0] * 10, {c: list(v) for c, v in x["bs"].items()})} for k, x in ent.items()}
    # 1b. CIB contribution (no TM1 data yet; Saracen returns from the CIB generator)
    cib = CIB.build()
    for k, x in cib.items():
        for code, (mon, ytd) in x["is"].items():
            row = ent[k]["is"][code]
            row[0] = [round(a + b, 3) for a, b in zip(row[0], mon)]
            row[1] = [round(a + b, 3) for a, b in zip(row[1], ytd)]
        for code, bal in x["bs"].items():
            ent[k]["bs"][code] = [round(a + b, 2) for a, b in zip(ent[k]["bs"][code], bal)]
    # 1c. New markets with their own entities: Malaysia bank (Global IWPB) and the Group holding company (Corporate Centre)
    sg = SEG.build()
    for k, x in sg["entities"].items():
        ent[k] = {"is": defaultdict(lambda: [[0.0] * 10, [0.0] * 10], {c: [[round(v, 3) for v in a[0]], [round(v, 3) for v in a[1]]] for c, a in x["is"].items()}),
                  "bs": defaultdict(lambda: [0.0] * 10, {c: [round(v, 2) for v in a] for c, a in x["bs"].items()})}
    # FINREP by entity before intragroup: IWPB (pilot returns, UK split) plus CIB
    meta = out["finrepMeta"]
    fre = {"HKB": _Cells(meta, FR["HK"]), "SGB": _Cells(meta, FR["SG"]), "UKRB": _Cells(meta), "UKNB": _Cells(meta)}
    for ref, tpls in FR["UK"].items():
        for t, cells in tpls.items():
            clean = {(r, c): v for r, c, v in clean_fr["UK"][ref][t]}
            for r, c, v in cells:
                fre["UKNB"].c[ref][t][(r, c)] += clean.get((r, c), 0.0) * s
                fre["UKRB"].c[ref][t][(r, c)] += v - clean.get((r, c), 0.0) * s
    for k, x in sg["entities"].items():
        fre[k] = _Cells(meta)
        for ref, rows in x["fr"].items():
            for t, row, col, v in rows:
                fre[k].add(ref, t, row, col, v)
    for k, x in cib.items():
        for ref, rows in x["fr"].items():
            for t, row, col, v in rows:
                fre[k].add(ref, t, row, col, v)
    fre.update({e["elim"]: _Cells(meta) for e in LEVELS})
    elim = {e["elim"]: _blank_ip() for e in LEVELS}
    # 2. Intragroup: book on both entities, eliminate at every level that holds both
    flows = []
    for t in IC:
        a, b = t["from"], t["to"]
        lv = [e["elim"] for e in LEVELS if a in e["of"] and b in e["of"]]
        if t["kind"] == "loan":
            m = [round(t["bal"] * t["rate"] / 12, 4)] * 10
            cum = [round(sum(m[:i + 1]), 3) for i in range(10)]
            _add_is(ent[a], "IS_INT_INC", m); _add_is(ent[b], "IS_INT_EXP", [-x for x in m])
            _add_bs(ent[a], "BS_LOANB", [t["bal"]] * 10); _add_bs(ent[a], "BS_CASH", [-t["bal"] + c for c in cum]); _add_bs(ent[a], "BS_RE", cum)
            _add_bs(ent[b], "BS_DEPB", [t["bal"]] * 10); _add_bs(ent[b], "BS_CASH", [t["bal"] - c for c in cum]); _add_bs(ent[b], "BS_RE", [-c for c in cum])
            for e in lv:
                _add_is(elim[e], "IS_INT_INC", [-x for x in m]); _add_is(elim[e], "IS_INT_EXP", m)
                _add_bs(elim[e], "BS_LOANB", [-t["bal"]] * 10); _add_bs(elim[e], "BS_CASH", [0.0] * 10); _add_bs(elim[e], "BS_DEPB", [-t["bal"]] * 10)
            for ref, qi in QM.items():
                c = cum[qi]
                fre[a].put("loan_asset", ref, t["bal"]); fre[a].put("cash", ref, -t["bal"] + c); fre[a].put("equity", ref, c)
                fre[a].put("int_inc", ref, c); fre[a].put("toi", ref, c); fre[a].put("pbt", ref, c)
                fre[b].put("deposit", ref, t["bal"]); fre[b].put("cash", ref, t["bal"] - c); fre[b].put("equity", ref, -c)
                fre[b].put("int_exp", ref, -c); fre[b].put("toi", ref, -c); fre[b].put("pbt", ref, -c)
                for e in lv:
                    fre[e].put("loan_asset", ref, -t["bal"]); fre[e].put("deposit", ref, -t["bal"])
                    fre[e].put("int_inc", ref, -c); fre[e].put("int_exp", ref, c)
            flows.append({**t, "lv": lv, "income": m, "lines": ["Loans and advances to banks", "Deposits by banks", "Interest income", "Interest expense"]})
        else:
            m = [t["fee"]] * 10
            cum = [round(sum(m[:i + 1]), 3) for i in range(10)]
            _add_is(ent[a], "IS_OOI", m); _add_is(ent[b], "IS_GA", [-x for x in m])
            _add_bs(ent[a], "BS_CASH", cum); _add_bs(ent[a], "BS_RE", cum)
            _add_bs(ent[b], "BS_CASH", [-c for c in cum]); _add_bs(ent[b], "BS_RE", [-c for c in cum])
            for e in lv:
                _add_is(elim[e], "IS_OOI", [-x for x in m]); _add_is(elim[e], "IS_GA", m)
            for ref, qi in QM.items():
                c = cum[qi]
                fre[a].put("cash", ref, c); fre[a].put("equity", ref, c); fre[a].put("ooi", ref, c); fre[a].put("toi", ref, c); fre[a].put("pbt", ref, c)
                fre[b].put("cash", ref, -c); fre[b].put("equity", ref, -c); fre[b].put("ga", ref, -c); fre[b].put("pbt", ref, -c)
                for e in lv:
                    fre[e].put("ooi", ref, -c); fre[e].put("toi", ref, -c); fre[e].put("ga", ref, c)
            flows.append({**t, "lv": lv, "income": m, "lines": ["Other operating income", "General and administrative expenses"]})
    for k, x in {**ent, **elim}.items():
        IP[k] = {"is": {c: v for c, v in x["is"].items()}, "bs": {c: v for c, v in x["bs"].items()}}
        for c in IP["HK"]["is"]:
            IP[k]["is"].setdefault(c, [[0.0] * 10, [0.0] * 10])
        for c in IP["HK"]["bs"]:
            IP[k]["bs"].setdefault(c, [0.0] * 10)
    # 2b. Market-level statements for the new management markets (as the pilot holds HK, SG and UK): CIB by market from the
    # CIB contribution, Malaysia and Corporate Centre from their entities (no intragroup), so market views can read them too
    unit_src = {"CIB_" + CIB.PROFILE[k]["mk"]: x for k, x in cib.items()}
    unit_src.update({"MY": sg["entities"]["MYB"], "CC": sg["entities"]["GHC"]})
    for u, x in unit_src.items():
        IP[u] = {"is": {c: [[round(v, 3) for v in a[0]], [round(v, 3) for v in a[1]]] for c, a in x["is"].items()},
                 "bs": {c: [round(v, 2) for v in a] for c, a in x["bs"].items()}}
        cl = _Cells(meta)
        for ref, rows in x["fr"].items():
            for t, row, col, v in rows:
                cl.add(ref, t, row, col, v)
        FR[u] = cl.out()
    # 3. FINREP by entity and eliminations at each consolidation level
    for k, x in fre.items():
        FR[k] = x.out()
    # 4. Checks by entity: the UK faults sit in the ring-fenced bank; the non-ring-fenced bank passes the same rules
    def by_entity(checks):
        res = []
        for x in checks:
            mk = x["market"]
            if mk in ("HK", "SG"):
                res.append({**x, "market": {"HK": "HKB", "SG": "SGB"}[mk]})
            else:
                res.append({**x, "market": "UKRB"})
                res.append({**x, "market": "UKNB", "difference_usd_m": 0.0, "status": "pass"})
            if mk == "HK":  # the new entities pass the same rules
                res += [{**x, "market": e, "difference_usd_m": 0.0, "status": "pass"} for e in ("MYB", "GHC")]
        return res
    out["ifrsChecks"] = out["ifrsChecks"] + by_entity(out["ifrsChecks"])
    out["finrepChecks"] = out["finrepChecks"] + by_entity(out["finrepChecks"])
    out["org"] = {"entities": ENTITIES, "levels": LEVELS, "booking": BOOKING, "ic": flows, "uknbShare": UKNB_SHARE,
                  "businesses": [{"id": s["id"], "n": s["n"], "full": s["full"], "m": s["m"], "live": True} for s in SEG.SEGMENTS]}
    out["segUnits"] = sg["units"]
    out["cib"] = {k: {"is": {c: [[round(v, 3) for v in x["is"][c][0]], [round(v, 3) for v in x["is"][c][1]]] for c in x["is"]},
                      "bs": {c: [round(v, 2) for v in x["bs"][c]] for c in ("BS_LOANC", "BS_CUSTAC", "BS_TA")},
                      "mk": CIB.PROFILE[k]["mk"]} for k, x in cib.items()}
    out["cibFee"] = CIB.FEE_ACTIVITY
