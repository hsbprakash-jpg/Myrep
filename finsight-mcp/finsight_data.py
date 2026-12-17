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
