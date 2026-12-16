"""Legal-entity layer for the FinSight pilot.

Management reporting (TM1) is by business line and market. IFRS and FINREP are by legal entity. This module turns the
pilot's market-level Saracen data (the IWPB contribution in each market) into legal-entity statements:

  HKB   Hong Kong bank            = Hong Kong
  SGB   Singapore bank            = Singapore
  UKNB  UK non-ring-fenced bank   = the UK private bank share, taken from the clean dataset so it carries no planted fault
  UKRB  UK ring-fenced bank       = UK minus UKNB, so it keeps the UK planted faults exactly

It then books three synthetic intragroup transactions on the entities and builds the eliminations that remove them at
each consolidation level (Asia sub-group, UK holding, Group). Entity and elimination keys are added next to the market keys
in ifrsPrimary and finrep, so any code that sums keys gets consolidated figures. Generic entity names only.
"""
from collections import defaultdict

UKNB_SHARE = 0.33  # UK private banking share of UK IWPB revenue, Jan to Oct 2026 TM1 Actual
ENTITIES = [
    {"id": "HKB", "n": "Hong Kong bank", "geo": "HK", "reg": "HKMA", "fw": "HKMA returns; FINREP-format view for group reporting", "biz": ["IWPB", "CIB"], "live": True},
    {"id": "SGB", "n": "Singapore bank", "geo": "SG", "reg": "MAS", "fw": "MAS Notice 610; FINREP-format view for group reporting", "biz": ["IWPB", "CIB"], "live": True},
    {"id": "UKRB", "n": "UK ring-fenced bank", "geo": "UK", "reg": "PRA", "fw": "UK FINREP (PRA)", "biz": ["IWPB"], "live": True},
    {"id": "UKNB", "n": "UK non-ring-fenced bank", "geo": "UK", "reg": "PRA", "fw": "UK FINREP (PRA)", "biz": ["IWPB private bank", "CIB"], "live": True},
    {"id": "USB", "n": "US bank", "geo": "US", "reg": "Federal Reserve, OCC", "fw": "FR Y-9C and call reports", "biz": ["CIB"], "live": False},
]
LEVELS = [
    {"id": "GROUP", "n": "Group consolidated", "of": ["HKB", "SGB", "UKRB", "UKNB"], "elim": "E_GRP"},
    {"id": "ASIA", "n": "Asia sub-group", "of": ["HKB", "SGB"], "elim": "E_ASIA"},
    {"id": "UKH", "n": "UK holding", "of": ["UKRB", "UKNB"], "elim": "E_UKH"},
]
BOOKING = [  # business line, market, management lines, legal entity
    ["IWPB", "HK", "All lines", "HKB"], ["IWPB", "SG", "All lines", "SGB"],
    ["IWPB", "UK", "Retail banking, wealth and insurance (NII_RETAIL, NII_OTH, FEE_RETAIL, WLT_INV, WLT_INS)", "UKRB"],
    ["IWPB", "UK", "Private bank (NII_PB, WLT_PB)", "UKNB"],
    ["CIB", "HK", "All lines", "HKB"], ["CIB", "SG", "All lines", "SGB"], ["CIB", "UK", "All lines", "UKNB"], ["CIB", "US", "All lines", "USB"],
]
# Intragroup: from, to, kind, balance $m, annual rate or monthly fee
IC = [
    {"id": "IC1", "from": "HKB", "to": "SGB", "kind": "loan", "n": "Term funding from the Hong Kong bank to the Singapore bank", "bal": 400.0, "rate": 0.04},
    {"id": "IC2", "from": "UKNB", "to": "UKRB", "kind": "loan", "n": "Deposit placed by the UK non-ring-fenced bank with the ring-fenced bank", "bal": 150.0, "rate": 0.035},
    {"id": "IC3", "from": "HKB", "to": "SGB", "kind": "fee", "n": "Technology services recharged by the Hong Kong bank to the Singapore bank", "fee": 0.6},
    {"id": "IC4", "from": "HKB", "to": "UKNB", "kind": "fee", "n": "Technology services recharged by the Hong Kong bank to the UK non-ring-fenced bank", "fee": 0.4},
]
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
            flows.append({**t, "lv": lv, "income": m, "lines": ["Loans and advances to banks", "Deposits by banks", "Interest income", "Interest expense"]})
        else:
            m = [t["fee"]] * 10
            cum = [round(sum(m[:i + 1]), 3) for i in range(10)]
            _add_is(ent[a], "IS_OOI", m); _add_is(ent[b], "IS_GA", [-x for x in m])
            _add_bs(ent[a], "BS_CASH", cum); _add_bs(ent[a], "BS_RE", cum)
            _add_bs(ent[b], "BS_CASH", [-c for c in cum]); _add_bs(ent[b], "BS_RE", [-c for c in cum])
            for e in lv:
                _add_is(elim[e], "IS_OOI", [-x for x in m]); _add_is(elim[e], "IS_GA", m)
            flows.append({**t, "lv": lv, "income": m, "lines": ["Other operating income", "General and administrative expenses"]})
    for k, x in {**ent, **elim}.items():
        IP[k] = {"is": {c: v for c, v in x["is"].items()}, "bs": {c: v for c, v in x["bs"].items()}}
        for c in IP["HK"]["is"]:
            IP[k]["is"].setdefault(c, [[0.0] * 10, [0.0] * 10])
        for c in IP["HK"]["bs"]:
            IP[k]["bs"].setdefault(c, [0.0] * 10)
    # 3. FINREP by entity: the pilot returns carry no intragroup balances, so consolidation levels are plain sums
    FR["HKB"], FR["SGB"] = FR["HK"], FR["SG"]
    FR["UKNB"], FR["UKRB"] = {}, {}
    for ref, tpls in FR["UK"].items():
        FR["UKNB"][ref], FR["UKRB"][ref] = {}, {}
        for t, cells in tpls.items():
            clean = {(r, c): v for r, c, v in clean_fr["UK"][ref][t]}
            FR["UKNB"][ref][t] = [[r, c, round(clean.get((r, c), 0.0) * s, 2)] for r, c, _ in cells]
            FR["UKRB"][ref][t] = [[r, c, round(v - clean.get((r, c), 0.0) * s, 2)] for r, c, v in cells]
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
        return res
    out["ifrsChecks"] = out["ifrsChecks"] + by_entity(out["ifrsChecks"])
    out["finrepChecks"] = out["finrepChecks"] + by_entity(out["finrepChecks"])
    out["org"] = {"entities": ENTITIES, "levels": LEVELS, "booking": BOOKING, "ic": flows, "uknbShare": UKNB_SHARE,
                  "businesses": [{"id": "IWPB", "n": "International Wealth and Premier Banking", "live": True}, {"id": "CIB", "n": "Corporate and Institutional Banking", "live": False}]}
