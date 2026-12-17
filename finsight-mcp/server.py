"""FinSight MCP server: TM1, Saracen, Fusion, HMI and BFA as tools an AI agent can plan with.

Run it over stdio and point any MCP-compatible agent or assistant at it:

    python server.py                     # stdio
    python server.py --http 8800         # streamable HTTP on localhost:8800/mcp

Guardrails
  * Source systems are read-only. No tool writes to TM1, Saracen, Fusion, HMI or BFA.
  * Actions write only to FinSight's own workspace (workspace/ next to this file): findings, draft commentary
    and review requests. Nothing leaves FinSight until a checker approves it in the app.
  * Every tool call is appended to workspace/audit.jsonl with its arguments and a short result summary.
All data is synthetic pilot data.
"""
import argparse
import functools
import json
import os
import time
import uuid
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

import finsight_data as F
from finsight_data import D, r1

WS = Path(os.environ.get("FINSIGHT_WORKSPACE", F.HERE / "workspace"))
WS.mkdir(parents=True, exist_ok=True)
AUDIT, ITEMS = WS / "audit.jsonl", WS / "items.json"

mcp = FastMCP("finsight", log_level="WARNING", instructions=(
    "FinSight connects a bank's management reporting (TM1, by operating segment and market), external reporting "
    "(Saracen IFRS and FINREP, by legal entity), the general ledger cost detail (Fusion) and product P&L (HMI, BFA). "
    "Operating segments: IWPB (markets SG, MY), CIB (CIB_HK, CIB_SG, CIB_UK), UK, HK and CC (Corporate Centre); GROUP is the "
    "sum of the five. Months are 2026-01 to 2026-10, amounts USD millions. Source tools are read-only. Use the workspace "
    "tools to record findings, draft commentary and ask a checker to review; never present a draft as approved. Start "
    "with describe_structure, reconcile before you explain, cite the tool results you rely on, and escalate anything "
    "unexplained of 0.5m or more."))

READ = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)


def _audit(tool, args, ok, summary):
    with AUDIT.open("a") as f:
        f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "tool": tool, "args": args, "ok": ok, "result": summary}) + "\n")


def tool(ann):
    """Register a tool and log every call to the audit trail. Bad arguments come back as an error the agent can read."""
    def wrap(fn):
        @functools.wraps(fn)
        def inner(**kw):
            try:
                out = fn(**kw)
            except F.ScopeError as e:
                _audit(fn.__name__, kw, False, str(e))
                return {"error": str(e)}
            _audit(fn.__name__, kw, True, (json.dumps(out)[:240]))
            return out
        return mcp.tool(annotations=ann)(inner)
    return wrap


# ---------------------------------------------------------------------------------------------------------------------
# Structure
# ---------------------------------------------------------------------------------------------------------------------
@tool(READ)
def describe_structure() -> dict:
    """Operating segments and their markets, legal entities, consolidation levels, where each market is booked, and the
    sources FinSight reads. Call this first to learn the scopes other tools accept."""
    return {
        "segments": [{"id": s["id"], "name": s["n"], "markets": [{"id": m, "name": F.NAMES[m]} for m in s["m"]]} for s in D["segments"]],
        "group": "GROUP = IWPB + CIB + UK + HK + CC",
        "legal_entities": [{"id": e["id"], "name": e["n"], "regulator": e["reg"], "segment": e.get("seg"), "live": e["live"]} for e in D["org"]["entities"]],
        "consolidation_levels": [{"id": l["id"], "name": l["n"], "of": l["of"]} for l in D["org"]["levels"]],
        "booking": [{"segment": b[0], "market": b[1], "lines": b[2], "entity": b[3]} for b in D["org"]["booking"]],
        "months": [F.period(i) for i in range(10)], "finrep_quarter_ends": F.quarter_refs(),
        "sources": {"TM1": "management P&L by market and MR line, Actual/Target/PY", "Saracen": "IFRS lines and statements, FINREP templates, by entity",
                    "Fusion": "cost centre x account detail and journals", "HMI": "product P&L, Hong Kong", "BFA": "product P&L, Singapore and UK"},
    }


# ---------------------------------------------------------------------------------------------------------------------
# TM1
# ---------------------------------------------------------------------------------------------------------------------
@tool(READ)
def tm1_results(scope: str = "GROUP", month: str = "2026-10", compare: str = "Target") -> dict:
    """TM1 management P&L for a scope, year to date and for the month, against Target or PY: each MR line, the subtotals
    (revenue, ECL, operating expenses, PBT) and the PBT of every market in scope."""
    s, ms = F.units(scope)
    u, cv = F.month_index(month), ("PY" if str(compare).upper() == "PY" else "Target")
    line = lambda l: {"line": l, "name": D["tm1Names"][l], "ytd": r1(F.tm1(l, "Actual", u, ms)), "ytd_" + cv.lower(): r1(F.tm1(l, cv, u, ms)),
                      "month": r1(F.tm1(l, "Actual", u, ms, False)), "variance_ytd": r1(F.tm1(l, "Actual", u, ms) - F.tm1(l, cv, u, ms))}
    tot = {g: {"ytd": r1(F.tm1_group(g, "Actual", u, ms)), "ytd_" + cv.lower(): r1(F.tm1_group(g, cv, u, ms)),
               "variance_ytd": r1(F.tm1_group(g, "Actual", u, ms) - F.tm1_group(g, cv, u, ms))} for g in ("revenue", "ecl", "opex", "pbt")}
    return {"scope": s, "name": F.NAMES[s], "period": F.period(u), "compare": cv, "lines": [line(l) for l in F.lines_in(ms)], "totals": tot,
            "by_market": [{"market": k, "name": F.NAMES[k], "segment": F.segment_of(k), "pbt_ytd": r1(F.tm1_group("pbt", "Actual", u, [k])),
                           "vs_" + cv.lower(): r1(F.tm1_group("pbt", "Actual", u, [k]) - F.tm1_group("pbt", cv, u, [k]))} for k in ms]}


# Management view of operating income (MVOI): TM1 revenue lines grouped by business line. Same tree and default mapping as the app.
MVOI_TREE = [("Wealth and personal banking", [("Personal banking", [("PB_NII", "Net interest income"), ("PB_NNII", "Non-interest income")]),
                                              ("Wealth", [("W_INV", "Investment distribution"), ("W_PB", "Private banking"), ("W_INS", "Life insurance")])]),
             ("Corporate and institutional banking", [("C_GB", "Global banking and transaction banking"), ("C_MSS", "Markets and securities services")]),
             ("Corporate Centre", [("CC_T", "Central treasury and other income")])]
MVOI_MAP = {"NII_RETAIL": "PB_NII", "NII_OTH": "PB_NII", "FEE_RETAIL": "PB_NNII", "WLT_INV": "W_INV", "NII_PB": "W_PB", "WLT_PB": "W_PB",
            "WLT_INS": "W_INS", "CIB_NII": "C_GB", "CIB_FEE": "C_GB", "CIB_MKT": "C_MSS", "CC_TRS": "CC_T"}


@tool(READ)
def mvoi(scope: str = "GROUP", month: str = "2026-10", period: str = "ytd", compare: str = "Target") -> dict:
    """Management view of operating income (MVOI) for a scope: TM1 revenue lines grouped by business line (wealth and
    personal banking, corporate and institutional banking, Corporate Centre), for the month, quarter to date or year to
    date, against Target or PY. Adjusted basis; notable items in revenue are listed separately. Each leaf carries its TM1
    lines and, where HMI or BFA hold product detail, its products."""
    s, ms = F.units(scope)
    u, cv = F.month_index(month), ("PY" if str(compare).upper() == "PY" else "Target")
    p = str(period).lower()
    a0 = u if p in ("month", "mon") else u - u % 3 if p == "qtd" else 0
    rng = lambda arr: sum((arr or [0.0] * 10)[a0:u + 1])
    tv = lambda l, ver, keys=ms: sum(rng(D["tm1"][k][ver].get(l)) for k in keys)

    def leaf(lid, name):
        ls = [l for l, x in MVOI_MAP.items() if x == lid]
        a, c = sum(tv(l, "Actual") for l in ls), sum(tv(l, cv) for l in ls)
        prods = {}
        for k in ms:
            for code, lines in (D["products"].get(k) or {}).items():
                for l in ls:
                    if l in lines:
                        prods[code] = prods.get(code, 0.0) + rng(lines[l]["Actual"])
        out = {"line": name, "actual": r1(a), cv.lower(): r1(c), "change": r1(a - c), "tm1_lines": ls, "_a": a, "_c": c}
        if any(abs(v) >= .05 for v in prods.values()):
            out["products"] = sorted(({"product": D["productNames"][c_][0], "actual": r1(v)} for c_, v in prods.items() if abs(v) >= .05), key=lambda x: -x["actual"])
        return out

    def node(n):
        if isinstance(n[1], str):
            return leaf(*n)
        kids = [node(k) for k in n[1]]
        a, c = sum(k["_a"] for k in kids), sum(k["_c"] for k in kids)
        return {"line": n[0], "actual": r1(a), cv.lower(): r1(c), "change": r1(a - c), "lines": kids, "_a": a, "_c": c}

    tree = [node(n) for n in MVOI_TREE]
    a, c = sum(n["_a"] for n in tree), sum(n["_c"] for n in tree)

    def strip(n):
        n.pop("_a", None), n.pop("_c", None)
        [strip(k) for k in n.get("lines", [])]
    [strip(n) for n in tree]
    lo, hi = F.period(a0), F.period(u)
    nots = [x for x in D["notables"] if x["market"] in ms and x["ifrs_line"] in ("IFRS_NII", "IFRS_FEE", "IFRS_INS", "IFRS_FVTPL", "IFRS_OOI") and lo <= x["period"] <= hi]
    leaves = []
    walk = lambda n: [walk(k) for k in n["lines"]] if "lines" in n else leaves.append(n)
    [walk(n) for n in tree]
    return {"scope": s, "name": F.NAMES[s], "period": {"month": "month", "mon": "month", "qtd": "quarter to date"}.get(p, "year to date"), "to": hi,
            "compare": cv, "basis": "adjusted (management view)", "operating_income": r1(a), cv.lower(): r1(c), "change": r1(a - c), "business_lines": tree,
            "largest_movements": sorted(({"line": x["line"], "change": x["change"]} for x in leaves), key=lambda x: -abs(x["change"]))[:3],
            "notable_items_in_revenue": [{"item": x["item"], "market": x["market"], "period": x["period"], "usd_m": x["usd_m"]} for x in nots],
            "reported_operating_income": r1(a + sum(x["usd_m"] for x in nots))}


@tool(READ)
def mica_hierarchy(code: str = "", scope: str = "GROUP", month: str = "2026-10", compare: str = "Target") -> dict:
    """The MICA account dimension (mi_mica) below the TM1 MR lines. Give a MICA code (or part of a description) to get
    that element: its path to the top, its type (C consolidated, N leaf), its children with year-to-date values, and for
    leaves the MR line, MVOI line, IFRS line and Fusion accounts it maps to. With no code, returns the top of the tree."""
    els = {e[0]: e for e in D["mica"]["els"]}
    kids = {}
    for e in D["mica"]["els"]:
        if e[3]:
            kids.setdefault(e[3], []).append(e[0])
    s_, ms = F.units(scope)
    u, cv = F.month_index(month), ("PY" if str(compare).upper() == "PY" else "Target")

    def val(c, ver):
        e = els[c]
        return e[5] * F.tm1(e[4], ver, u, ms) if e[2] == "N" else sum(val(k, ver) for k in kids.get(c, []))
    q = str(code).strip()
    hit = els.get(q.upper()) if q else next(e for e in els.values() if not e[3])
    if not hit and q:
        hit = next((e for e in els.values() if q.lower() in e[1].lower()), None)
    if not hit:
        raise F.ScopeError(f"No MICA element matches {q!r}. Codes look like MB10100000000.")
    path, p_ = [], hit[3]
    while p_:
        path.insert(0, {"code": p_, "name": els[p_][1]})
        p_ = els[p_][3]
    mv = {l: x for l, x in MVOI_MAP.items()}
    leaf_names = {lid: n for _, kids_ in MVOI_TREE for k in kids_ for lid, n in ([k] if isinstance(k[1], str) else k[1])}
    out = {"dimension": D["mica"]["dim"], "scope": s_, "name": F.NAMES[s_], "to": F.period(u), "compare": cv,
           "element": {"code": hit[0], "name": hit[1], "type": hit[2], "ytd_actual": r1(val(hit[0], "Actual")), "vs_" + cv.lower(): r1(val(hit[0], "Actual") - val(hit[0], cv))},
           "path": path, "children": [{"code": c, "name": els[c][1], "type": els[c][2], "ytd_actual": r1(val(c, "Actual")), "vs_" + cv.lower(): r1(val(c, "Actual") - val(c, cv))} for c in kids.get(hit[0], [])]}
    if hit[2] == "N":
        out["maps_to"] = {"mr_line": hit[4], "mr_line_name": D["tm1Names"].get(hit[4], ""), "mvoi_line": leaf_names.get(mv.get(hit[4], ""), "not in operating income"),
                          "ifrs_line": D["ifrsNames"].get(hit[6], hit[6]), "fusion_accounts": hit[7].split() if hit[7] else [], "share_of_mr_line": hit[5]}
    return out


@tool(READ)
def tm1_variance_drivers(scope: str = "GROUP", month: str = "2026-10", compare: str = "Target", top: int = 6) -> dict:
    """The largest year-to-date variances against Target or PY by MR line and market, biggest first. Use it to decide
    where to dig."""
    s, ms = F.units(scope)
    u, cv = F.month_index(month), ("PY" if str(compare).upper() == "PY" else "Target")
    rows = []
    for k in ms:
        for l in F.lines_in([k]):
            v = F.tm1(l, "Actual", u, [k]) - F.tm1(l, cv, u, [k])
            if abs(v) >= .05:
                kind = "cost" if l.startswith("OPX") else "credit" if l == "ECL" else "income"
                rows.append({"market": k, "market_name": F.NAMES[k], "line": l, "name": D["tm1Names"][l].split(" · ", 1)[-1] if l.startswith(("CIB_", "CC_")) else D["tm1Names"][l], "kind": kind, "variance_ytd": r1(v), "favourable": v > 0})
    rows.sort(key=lambda x: -abs(x["variance_ytd"]))
    pbt = F.tm1_group("pbt", "Actual", u, ms) - F.tm1_group("pbt", cv, u, ms)
    return {"scope": s, "period": F.period(u), "compare": cv, "pbt_variance_ytd": r1(pbt), "drivers": rows[: max(1, min(int(top), 30))]}


# ---------------------------------------------------------------------------------------------------------------------
# Saracen
# ---------------------------------------------------------------------------------------------------------------------
@tool(READ)
def reconcile_tm1_to_ifrs(scope: str = "GROUP", month: str = "2026-10") -> dict:
    """Rebuild each Saracen IFRS line from TM1 through the owned mapping table and compare, year to date, for every
    market in scope. Breaks of 0.05m or more are listed with any notable item or pilot-agent finding that explains them."""
    s, ms = F.units(scope)
    u = F.month_index(month)
    out, breaks = [], []
    for k in ms:
        rows = []
        for n, code, fn in F.MAP:
            a, b = fn(u, [k]), F.ifrs_line(code, u, [k])
            rows.append({"line": n, "code": code, "tm1_mapped": r1(a), "saracen": r1(b), "difference": r1(b - a)})
            if abs(b - a) >= .05 and code not in ("IFRS_TOI", "IFRS_PBT"):
                nots = [x for x in D["notables"] if x["market"] == k and x["period"] <= F.period(u) and (x["ifrs_line"] == code or (code == "IFRS_OPEX" and x["ifrs_line"] == "IFRS_OTHX"))]
                fnd = [x for x in D["findings"]["reconciliation"] if x["market"] == k and x["period"] <= F.period(u) and code in x["reference"]]
                breaks.append({"market": k, "line": n, "code": code, "difference": r1(b - a),
                               "notable_items": [{"item": x["item"], "period": x["period"], "usd_m": x["usd_m"]} for x in nots],
                               "agent_findings": [{"type": x["type"], "period": x["period"], "explanation": x["explanation"], "action": x["action"]} for x in fnd],
                               "explained_by_notables": r1(sum(x["usd_m"] for x in nots))})
        out.append({"market": k, "name": F.NAMES[k], "lines": rows})
    pbt = [r for m in out for r in m["lines"] if r["code"] == "IFRS_PBT"]
    return {"scope": s, "period": F.period(u), "pbt_tm1": r1(sum(r["tm1_mapped"] for r in pbt)), "pbt_saracen": r1(sum(r["saracen"] for r in pbt)),
            "markets": out, "breaks": breaks}


@tool(READ)
def ifrs_statement(entity: str = "GROUP", month: str = "2026-10", statement: str = "income") -> dict:
    """Saracen IFRS primary statement for a legal entity or consolidation level: income statement (YTD and month) or
    balance sheet (month end). Consolidation levels include their intragroup eliminations."""
    e, of, el = F.entity_members(entity)
    u, bs = F.month_index(month), str(statement).lower().startswith("bal")
    keys, meta = of + el, D["ifrsPrimaryMeta"]["bs" if bs else "is"]
    rows = [{"code": c, "name": n, **({"month_end": r1(F.ip_sum(keys, "bs", c, u))} if bs else {"ytd": r1(F.ip_sum(keys, "is", c, u)), "month": r1(F.ip_sum(keys, "is", c, u, False))})}
            for c, n, *_ in meta]
    return {"entity": e, "name": F.entity_name(e), "period": F.period(u), "statement": "balance sheet" if bs else "income statement", "lines": rows}


@tool(READ)
def ifrs_segment_note(entity: str = "GROUP", month: str = "2026-10") -> dict:
    """IFRS 8 segment analysis for an entity or level: each operating segment's activity booked there, plus intragroup
    not eliminated at that level. The segments must add up to the entity's IFRS profit before tax."""
    e, of, el = F.entity_members(entity)
    u, P = F.month_index(month), D["ifrsPrimary"]
    cib = lambda k, c: D["cib"][k]["is"][c][1][u] if k in D["cib"] else 0.0
    seg = lambda k: F.ENTITIES[k].get("seg")
    lines = [("Total operating income", "IS_TOI"), ("Expected credit losses", "IS_ECL"), ("Operating expenses", "IS_OPEX"), ("Profit before tax", "IS_PBT")]
    cols = {}
    for g in F.SEGM:
        if g == "CIB" and any(k in D["cib"] for k in of):
            cols[F.SEG_NAME[g]] = {n: r1(sum(cib(k, c) for k in of)) for n, c in lines}
        elif g != "CIB" and any(seg(k) == g for k in of):
            cols[F.SEG_NAME[g]] = {n: r1(sum(P[k]["is"][c][1][u] - cib(k, c) - F.ic_income(k, c, u) for k in of if seg(k) == g)) for n, c in lines}
    intra = {n: r1(sum(F.ic_income(k, c, u) for k in of) + sum(P[x]["is"][c][1][u] for x in el)) for n, c in lines}
    if any(abs(v) >= .05 for v in intra.values()):
        cols["Intragroup"] = intra
    tot = r1(sum(v["Profit before tax"] for v in cols.values()))
    ent = r1(F.ip_sum(of + el, "is", "IS_PBT", u))
    return {"entity": e, "name": F.entity_name(e), "period": F.period(u), "segments": cols, "segments_total_pbt": tot, "entity_ifrs_pbt": ent, "ties": abs(tot - ent) < .15}


@tool(READ)
def finrep_template(entity: str = "GROUP", quarter_end: str = "2026-09-30", template: str = "F 18.00", contains: str = "") -> dict:
    """Saracen FINREP cells for an entity or level at a quarter end (2026-03-31, 2026-06-30, 2026-09-30). Optionally
    keep only rows whose label contains some text, for example 'Loans and advances'."""
    e, of, el = F.entity_members(entity)
    if quarter_end not in F.quarter_refs():
        raise F.ScopeError(f"FINREP quarter ends are {', '.join(F.quarter_refs())}.")
    M, cells = F.finrep_cells(of + el, quarter_end, template)
    rows = [{"row": r, "column": c, "amount": r1(v)} for (r, c), v in cells.items() if not contains or contains.lower() in r.lower()]
    return {"entity": e, "name": F.entity_name(e), "quarter_end": quarter_end, "template": template, "template_name": M["name"], "cells": rows[:200], "cells_total": len(rows)}


@tool(READ)
def ifrs_finrep_lineage(entity: str = "GROUP", quarter_end: str = "2026-09-30", line: str = "", statement: str = "") -> dict:
    """IFRS to FINREP lineage for an entity or consolidation level at a quarter end: each IFRS balance sheet and income
    statement line (year to date), the FINREP template cells it is built from, the scope difference (the insurance
    subsidiary, consolidated in IFRS and held as an investment in FINREP), any unexplained difference and a status of
    tie, scope or break. Give part of a line name (for example 'customer accounts') to get just that line with its cells;
    statement 'balance_sheet' or 'income_statement' narrows the list."""
    e, of, el = F.entity_members(entity)
    if quarter_end not in F.quarter_refs():
        raise F.ScopeError(f"FINREP quarter ends are {', '.join(F.quarter_refs())}.")
    L = F.lineage(of + el, quarter_end)
    sts = {"balance_sheet": ["bs"], "income_statement": ["is"]}.get(statement, ["bs", "is"])
    rows = [dict(x, statement="balance_sheet" if st == "bs" else "income_statement") for st in sts for x in L[st]]
    if line:
        rows = [x for x in rows if line.lower() in x["line"].lower()]
        if not rows:
            raise F.ScopeError(f"No IFRS line matches {line!r}.")

    def clean(x, cells):
        y = {k: (r1(v) if isinstance(v, float) else v) for k, v in x.items() if k not in ("cells", "id", "kind")}
        if cells:
            y["finrep_cells"] = [{**c, "amount": r1(c["amount"])} for c in x["cells"]]
        return y
    allr = L["bs"] + L["is"]
    return {"entity": e, "name": F.entity_name(e), "quarter_end": quarter_end,
            "summary": {"lines": len(allr), "tie": sum(x["status"] == "tie" for x in allr), "scope": sum(x["status"] == "scope" for x in allr),
                        "breaks": [x["line"] for x in allr if x["status"] == "break"]},
            "lines": [clean(x, bool(line)) for x in rows]}


@tool(READ)
def finrep_validation(entity: str = "GROUP", quarter_end: str = "2026-09-30") -> dict:
    """Saracen FINREP validation rules for an entity (or every entity in a level) at a quarter end, with any breaks and
    the FINREP agent's findings on them."""
    e, of, _ = F.entity_members(entity)
    ch = [x for x in D["finrepChecks"] if x["market"] in of and x["reference_date"] == quarter_end]
    br = [x for x in ch if x["status"] != "pass"]
    geo = {F.ENTITIES[k]["geo"] for k in of}
    fnd = [x for x in D["findings"]["finrep"] if x["market"] in geo and x["period"] == quarter_end]
    return {"entity": e, "quarter_end": quarter_end, "rules_run": len(ch), "breaks": [{"entity": x["market"], "template": x["template"], "rule": x["rule"], "difference": r1(x["difference_usd_m"])} for x in br],
            "agent_findings": [{"market": x["market"], "reference": x["reference"], "amount": x["amount_usd_m"], "explanation": x["explanation"], "action": x["action"]} for x in fnd]}


# ---------------------------------------------------------------------------------------------------------------------
# Fusion
# ---------------------------------------------------------------------------------------------------------------------
@tool(READ)
def fusion_costs(scope: str = "GROUP", month: str = "2026-10", by: str = "category", mr_line: str = "", top: int = 10) -> dict:
    """Fusion operating costs (positive = cost) for a scope by cost category, cost centre or account: year to date, the
    month, and the move from the previous month. Optionally keep one TM1 MR line (OPX_DC, OPX_VP, OPX_IC)."""
    s, ms = F.units(scope)
    u = F.month_index(month)
    key = {"category": lambda c: c["cat"], "cost_centre": lambda c: c["cc"] + " " + c["ccn"], "account": lambda c: c["acct"] + " " + c["an"]}.get(by)
    if not key:
        raise F.ScopeError("by must be category, cost_centre or account.")
    agg = {}
    for c in D["cells"]:
        if c["mk"] in ms and (not mr_line or c["mr"] == mr_line):
            o = agg.setdefault(key(c), [0.0, 0.0, 0.0])
            o[0] += sum(c["m"][: u + 1]); o[1] += c["m"][u]; o[2] += c["m"][u] - (c["m"][u - 1] if u else 0.0)
    rows = sorted(({by: k, "ytd": r1(v[0]), "month": round(v[1], 2), "move_vs_prior_month": round(v[2], 2)} for k, v in agg.items()), key=lambda x: -x["ytd"])
    tm1_opex = -F.tm1_group("opex", "Actual", u, ms)
    return {"scope": s, "period": F.period(u), "by": by, "total_ytd": r1(sum(v[0] for v in agg.values())), "tm1_opex_ytd": r1(tm1_opex),
            "rows": rows[: max(1, min(int(top), 50))], "note": "Fusion includes notable items that TM1 holds outside operating expenses."}


@tool(READ)
def fusion_journals(market: str, month: str = "2026-10", cost_centre: str = "", top: int = 10) -> dict:
    """Largest Fusion journals for one market and month (optionally one cost centre), with any cost-anomaly finding on them."""
    _, ms = F.units(market)
    u = F.month_index(month)
    js = [j for j in D["journals"] if j[0] in ms and j[1] == F.period(u) and (not cost_centre or j[2].startswith(cost_centre))]
    js.sort(key=lambda j: -abs(j[8]))
    flag = {x["reference"]: x for x in D["findings"]["cost_anomaly"]}
    return {"market": market, "period": F.period(u), "journals": [{"journal": j[3], "cost_centre": j[2], "account": j[4], "supplier": j[5] or None, "source": j[6], "date": j[7], "usd_m": round(j[8], 3),
            **({"anomaly": flag[j[3]]["explanation"]} if j[3] in flag else {})} for j in js[: max(1, min(int(top), 40))]],
            "note": "" if js else "No journal detail is held for this market in the pilot; use fusion_costs for the cost-centre totals."}


@tool(READ)
def cost_drivers(market: str, from_month: str = "2026-09", to_month: str = "2026-10") -> dict:
    """The cost driver agent's month-on-month analysis for a pilot market (HK, SG, UK): movement by category and cost
    centre, and what moved beyond the planned phasing."""
    k = str(market).upper()
    x = D["drivers"].get(k)
    if not x:
        raise F.ScopeError("Cost driver analysis is held for HK, SG and UK. For other markets use fusion_costs, which gives the move from the prior month.")
    return x


@tool(READ)
def notable_items(scope: str = "GROUP") -> dict:
    """Approved notable items (one-offs held outside the management view) for the markets in scope."""
    _, ms = F.units(scope)
    return {"items": [x for x in D["notables"] if x["market"] in ms]}


# ---------------------------------------------------------------------------------------------------------------------
# HMI and BFA
# ---------------------------------------------------------------------------------------------------------------------
@tool(READ)
def product_pl(market: str, month: str = "2026-10", top: int = 8) -> dict:
    """Product P&L year to date from HMI (Hong Kong) or BFA (Singapore, UK): revenue, ECL, costs and PBT by product
    against Target, plus whether the products tie to each TM1 MR line."""
    k = str(market).upper()
    if k not in D["products"]:
        raise F.ScopeError("Product P&L is held for HK (HMI), SG and UK (BFA) only.")
    u, P = F.month_index(month), D["products"][k]
    rows = []
    for code, L in P.items():
        a = {"revenue": 0.0, "ecl": 0.0, "costs": 0.0, "target_pbt": 0.0}
        for l, v in L.items():
            y = sum(v["Actual"][: u + 1])
            a["ecl" if l == "ECL" else "costs" if l.startswith("OPX") else "revenue"] += y
            a["target_pbt"] += sum(v["Target"][: u + 1])
        pbt = a["revenue"] + a["ecl"] + a["costs"]
        rows.append({"product": D["productNames"][code][0], "family": D["productNames"][code][1], "revenue": r1(a["revenue"]), "pbt": r1(pbt), "vs_target": r1(pbt - a["target_pbt"])})
    rows.sort(key=lambda x: -abs(x["vs_target"]))
    gaps = [x for x in D["productTie"] if x["market"] == k]
    return {"market": k, "source": D["productSource"][k], "period": F.period(u), "products": rows[: max(1, min(int(top), 30))], "tie_breaks": gaps}


@tool(READ)
def agent_findings(scope: str = "GROUP", agent: str = "") -> dict:
    """What the pilot's check agents (reconciliation, finrep, cost_driver, cost_anomaly, product) found for the markets
    in scope, with the action taken."""
    _, ms = F.units(scope)
    geo = set(ms)
    out = {a: [x for x in fs if x["market"] in geo] for a, fs in D["findings"].items() if not agent or a == agent}
    return {"findings": out}


# ---------------------------------------------------------------------------------------------------------------------
# Workspace actions (FinSight only; nothing is sent anywhere)
# ---------------------------------------------------------------------------------------------------------------------
def _items():
    return json.loads(ITEMS.read_text()) if ITEMS.exists() else []


def _save(items):
    ITEMS.write_text(json.dumps(items, indent=1))


def _add(kind, **x):
    it = {"id": f"{kind[:3].upper()}-{uuid.uuid4().hex[:6]}", "kind": kind, "status": "draft", "at": time.strftime("%Y-%m-%dT%H:%M:%S"), **x}
    items = _items()
    items.append(it)
    _save(items)
    return it


@tool(WRITE)
def raise_finding(scope: str, month: str, title: str, amount_usd_m: float, classification: str, evidence: str) -> dict:
    """Record a finding in the FinSight workspace. classification: timing, mapping, notable, data_error, unexplained,
    business_driver. Evidence should name the tool results it rests on. Findings start as drafts."""
    F.units(scope); F.month_index(month)
    return _add("finding", scope=scope, period=F.period(F.month_index(month)), title=title, amount_usd_m=round(float(amount_usd_m), 2), classification=classification, evidence=evidence)


@tool(WRITE)
def draft_commentary(scope: str, month: str, audience: str, text: str) -> dict:
    """Save draft commentary for a pack (audience e.g. ExCo, CFO, Board). It stays a draft until a checker approves it."""
    F.units(scope); F.month_index(month)
    return _add("commentary", scope=scope, period=F.period(F.month_index(month)), audience=audience, text=text)


@tool(WRITE)
def request_review(item_id: str, reviewer_role: str, note: str) -> dict:
    """Send a workspace item (finding or commentary) to a checker (maker-checker). The agent cannot approve its own work."""
    items = _items()
    it = next((x for x in items if x["id"] == item_id), None)
    if not it:
        raise F.ScopeError(f"No workspace item {item_id}.")
    it.update(status="for_review", reviewer_role=reviewer_role, review_note=note)
    _save(items)
    return it


@tool(READ)
def list_workspace(status: str = "") -> dict:
    """Findings, commentary and review requests in the FinSight workspace."""
    return {"items": [x for x in _items() if not status or x["status"] == status]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--http", type=int, help="serve streamable HTTP on this localhost port instead of stdio")
    a = ap.parse_args()
    if a.http:
        mcp.settings.port = a.http
        mcp.run(transport="streamable-http")
    else:
        mcp.run()
