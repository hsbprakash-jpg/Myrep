"""Export the pilot data (synthetic, with planted faults) and agent results to data.json for the FinSight app."""
import json, sys
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "finsight-agents"))
import tools as T, agents as A

d = T.Data("faulted")
M = T.MONTHS
MK = ["HK", "SG", "UK"]
out = {"months": M, "markets": MK}
# TM1 monthly by line and version
tm1 = {mk: {v: defaultdict(lambda: [0.0] * 10) for v in ("Actual", "Target", "PY")} for mk in MK}
names = {}
for r in d.table("tm1_reference"):
    tm1[r["market"]][r["version"]][r["mr_line"]][M.index(r["period"])] = round(float(r["amount_usd_m"]), 4)
    names[r["mr_line"]] = r["mr_line_name"]
out["tm1"] = {mk: {v: dict(x) for v, x in vs.items()} for mk, vs in tm1.items()}
out["tm1Names"] = names
# Saracen IFRS (periodic) and FINREP
ifrs, inames = {mk: defaultdict(lambda: [0.0] * 10) for mk in MK}, {}
for r in d.table("saracen_ifrs"):
    ifrs[r["market"]][r["line_code"]][M.index(r["period"])] = round(float(r["amount_periodic"]), 4)
    inames[r["line_code"]] = r["line_name"]
out["ifrs"] = {mk: dict(x) for mk, x in ifrs.items()}
out["ifrsNames"] = inames
# IFRS primary statements: {mk: {"is": {code: [[month..],[ytd..]]}, "bs": {code: [balance..]}}} plus line meta
ip = {mk: {"is": defaultdict(lambda: [[0.0] * 10, [0.0] * 10]), "bs": defaultdict(lambda: [0.0] * 10)} for mk in MK}
imeta = {"is": [], "bs": []}
for r in d.table("saracen_ifrs_primary"):
    i, mk = M.index(r["period"]), r["market"]
    key = "is" if r["statement"] == "Income statement" else "bs"
    if key == "is":
        ip[mk]["is"][r["line_code"]][0][i] = round(float(r["amount_periodic"]), 3)
        ip[mk]["is"][r["line_code"]][1][i] = round(float(r["amount_ytd"]), 3)
    else:
        ip[mk]["bs"][r["line_code"]][i] = round(float(r["amount_ytd"]), 2)
    if mk == "HK" and i == 0:
        imeta[key].append([r["line_code"], r["line_name"], int(r["line_level"]), r["section"]])
out["ifrsPrimary"] = {mk: {k: dict(v) for k, v in x.items()} for mk, x in ip.items()}
out["ifrsPrimaryMeta"] = imeta
out["ifrsChecks"] = T.ifrs_statement_checks(d)
# FINREP: compact cells {mk: {ref_date: {template: [[row_i, col_i, amt]]}}} plus row and column labels per template
meta, fr = {}, defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
for r in d.table("saracen_finrep"):
    m = meta.setdefault(r["template"], {"name": r["template_name"], "rows": [], "cols": [], "_r": {}, "_c": {}})
    if r["row_label"] not in m["_r"]:
        m["_r"][r["row_label"]] = len(m["rows"]); m["rows"].append([r["row_ref"], r["row_label"]])
    if r["column_label"] not in m["_c"]:
        m["_c"][r["column_label"]] = len(m["cols"]); m["cols"].append([r["column_ref"], r["column_label"]])
    fr[r["market"]][r["reference_date"]][r["template"]].append([m["_r"][r["row_label"]], m["_c"][r["column_label"]], round(float(r["amount"]), 2)])
for m in meta.values():
    del m["_r"], m["_c"]
out["finrep"] = {mk: {ref: dict(t) for ref, t in v.items()} for mk, v in fr.items()}
out["finrepMeta"] = meta
out["finrepChecks"] = T.finrep_validate(d)
# Legal entities: rebuild the IFRS primary statements and FINREP cells from the clean dataset, then split, book intragroup and eliminate
import entities as EN
dc = T.Data("clean")
cip = {mk: {"is": defaultdict(lambda: [[0.0] * 10, [0.0] * 10]), "bs": defaultdict(lambda: [0.0] * 10)} for mk in MK}
for r in dc.table("saracen_ifrs_primary"):
    i, mk = M.index(r["period"]), r["market"]
    if r["statement"] == "Income statement":
        cip[mk]["is"][r["line_code"]][0][i] = float(r["amount_periodic"]); cip[mk]["is"][r["line_code"]][1][i] = float(r["amount_ytd"])
    else:
        cip[mk]["bs"][r["line_code"]][i] = float(r["amount_ytd"])
cfr = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
for r in dc.table("saracen_finrep"):
    t = meta[r["template"]]
    ri = next(j for j, x in enumerate(t["rows"]) if x[1] == r["row_label"]); ci = next(j for j, x in enumerate(t["cols"]) if x[1] == r["column_label"])
    cfr[r["market"]][r["reference_date"]][r["template"]].append([ri, ci, float(r["amount"])])
EN.build(out, cip, cfr)
out["notables"] = T.notable_register(d)
# Fusion: cost centre x account cells by month, plus journals
cells = {}
jr = defaultdict(list)
for r in d.table("fusion_cost_detail"):
    k = f"{r['market']}|{r['cost_centre']}|{r['account']}"
    c = cells.setdefault(k, {"mk": r["market"], "cc": r["cost_centre"], "ccn": r["cost_centre_name"], "acct": r["account"],
                             "an": r["account_name"], "cat": r["cost_category"], "mr": r["mr_line"], "m": [0.0] * 10})
    c["m"][M.index(r["period"])] += float(r["amount_usd"]) / 1e6
    jr[(r["market"], r["period"], r["cost_centre"])].append(r)
for c in cells.values():
    c["m"] = [round(x, 4) for x in c["m"]]
out["cells"] = list(cells.values())
an = T.scan_anomalies(d)
flag = {x.get("journal_id") for x in an}
J = []
for (mk, p, cc), rs in jr.items():
    rs.sort(key=lambda r: -abs(float(r["amount_usd"])))
    keep = rs[:5] + [r for r in rs[5:] if r["journal_id"] in flag]
    for r in keep:
        J.append([mk, p, cc, r["journal_id"], r["account_name"], r["supplier"], r["journal_source"], r["accounting_date"], round(float(r["amount_usd"]) / 1e6, 4)])
out["journals"] = J
# Agent findings (offline playbook on the same data) and scores
out["findings"] = {n: A.run_offline(n, "faulted")["findings"] for n in A.AGENTS}
out["drivers"] = {mk: T.cost_drivers(d, mk, "2026-09", "2026-10") for mk in MK}
import evaluate as E
out["scores"] = [E.score(n, False) for n in A.AGENTS]
# HMI and BFA product P&L: {mk: {product: {mr_line: {Actual: [10], Target: [10]}}}}
prod, pnames = {}, {}
for r in d.products():
    x = prod.setdefault(r["market"], {}).setdefault(r["product_code"], {}).setdefault(r["mr_line"], {"Actual": [0.0] * 10, "Target": [0.0] * 10})
    x[r["version"]][M.index(r["period"])] = round(float(r["amount_usd_m"]), 4)
    pnames[r["product_code"]] = [r["product_name"], r["product_group"]]
out["products"] = prod
out["productNames"] = pnames
out["productSource"] = {"HK": "HMI", "SG": "BFA", "UK": "BFA"}
out["productTie"] = T.product_tieout(d)
# Operating segments: add the new markets (Malaysia, CIB by market, Corporate Centre) to TM1, Saracen IFRS lines and Fusion
import segments as SEGM
for u, x in out.pop("segUnits").items():
    out["tm1"][u], out["ifrs"][u] = x["tm1"], x["ifrs"]
    out["cells"] += x["cells"]
out["tm1Names"].update(dict(SEGM.NEW_LINES))
for u, vs in out["tm1"].items():
    for v in ("Actual", "Target", "PY"):
        vs[v] = {l: vs[v].get(l, [0.0] * 10) for l in out["tm1Names"]}
out["markets"] = [m for s in SEGM.SEGMENTS for m in s["m"]]
out["segments"] = SEGM.SEGMENTS
out["unitNames"] = SEGM.UNIT_NAMES
# MICA account dimension (mi_mica): [code, name, type, parent, MR line, share, IFRS line, Fusion accounts]
import mica as MICA
out["mica"] = {"dim": MICA.DIM, "els": MICA.build()}
MICA.write_export(HERE.parent / "finsight-synthetic-data" / "output" / "mi_mica_export.csv")
out["counts"] = {"journals": len(d.table("fusion_cost_detail")), "ifrsLines": len(d.table("saracen_ifrs")), "finrepRows": len(d.table("saracen_finrep")), "ifrsPrimaryRows": len(d.table("saracen_ifrs_primary")), "hmiRows": len(d.table("hmi_product_pl")), "bfaRows": len(d.table("bfa_product_pl"))}
# Mock 2025 prior year: IFRS statements and FINREP factors for the comparatives
import prior_year as PYR
PYR.build(out)
# Mock TM1 Forecast version: the latest outlook, close to Actual
import forecast as FC
FC.build(out)
(HERE / "data.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
print("data.json", (HERE / "data.json").stat().st_size, "bytes;", len(J), "journals;", len(cells), "cells")
