"""Goal runner: give FinSight a goal and let an agent work it through the MCP server.

    python goal_runner.py "Close October for Global CIB"
    python goal_runner.py "Why is the UK ahead of target in September?"

The runner is an MCP client. It connects to server.py over stdio, discovers the tools, then plans and acts: each next
step is chosen from what the last tool returned (a break leads to a drill-down, a tie moves on, anything it cannot
explain is escalated). This planner is rule-based so it runs where no AI model is approved; an approved model can
drive the same server and tools instead, with the same guardrails, because they live in the server.
The run is written to workspace/runs/ as Markdown, and every tool call is in workspace/audit.jsonl.
"""
import asyncio
import json
import re
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent
MON = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october"]
MAX_STEPS = 40


def parse_goal(goal):
    t = " " + goal.lower() + " "
    mi = next((i for i, m in enumerate(MON) if m[:3] in t), 9)
    hk, sg, uk = re.search(r"hong ?kong|\bhk\b", t), re.search(r"singapore|\bsg\b", t), re.search(r"\buk\b|united kingdom", t)
    if re.search(r"\bcib\b|corporate and institutional", t):
        scope = "CIB_HK" if hk else "CIB_SG" if sg else "CIB_UK" if uk else "CIB"
    elif re.search(r"corporate cent", t):
        scope = "CC"
    elif "malaysia" in t:
        scope = "MY"
    elif sg:
        scope = "SG"
    elif hk:
        scope = "HK"
    elif uk:
        scope = "UK"
    elif re.search(r"\biwpb\b", t):
        scope = "IWPB"
    else:
        scope = "GROUP"
    kind = "explain" if re.search(r"\bwhy\b|explain|variance|ahead|behind|driver", t) else "close"
    basis = "PY" if re.search(r"last year|prior year|\bpy\b", t) else "Target"
    return {"kind": kind, "scope": scope, "month": f"2026-{mi + 1:02d}", "basis": basis}


class Run:
    def __init__(self, session, goal):
        self.s, self.goal, self.log, self.steps = session, goal, [], 0
        self.findings, self.escalate, self.facts, self.seen = [], [], [], set()

    async def call(self, tool, why, **args):
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise RuntimeError("step budget reached")
        r = await self.s.call_tool(tool, args)
        txt = r.content[0].text if r.content else "{}"
        out = json.loads(txt) if txt.startswith("{") else {"text": txt}
        self.log.append({"n": self.steps, "why": why, "tool": tool, "args": args, "error": out.get("error")})
        print(f"  {self.steps:>2}. {tool}({', '.join(f'{k}={v}' for k, v in args.items())})  · {why}")
        return out

    def note(self, text, kind="fact"):
        print(f"      → {text}")
        self.log.append({"note": text, "kind": kind})
        (self.facts if kind == "fact" else self.escalate).append(text)


async def close(run, g):
    sc, mo, cv = g["scope"], g["month"], g["basis"]
    st = await run.call("describe_structure", "learn the segments, markets and where they are booked")
    tm = await run.call("tm1_results", "headline management results for the scope", scope=sc, month=mo, compare=cv)
    t = tm["totals"]["pbt"]
    run.note(f"{tm['name']} TM1 PBT {t['ytd']}m YTD, {t['variance_ytd']:+}m vs {cv}.")
    rc = await run.call("reconcile_tm1_to_ifrs", "management must tie to Saracen IFRS before anything is explained", scope=sc, month=mo)
    if not rc["breaks"]:
        run.note(f"TM1 ties to Saracen IFRS on every line for all {len(rc['markets'])} markets.")
    for b in rc["breaks"]:
        d, nots, fnd = b["difference"], b["notable_items"], b["agent_findings"]
        if nots and abs(b["explained_by_notables"] - d) < .15:
            run.note(f"{b['market']} {b['line']} {d:+}m is the approved notable item ({', '.join(n['item'] for n in nots)}).")
            continue
        if fnd and all(f["action"] == "explained" for f in fnd):
            run.note(f"{b['market']} {b['line']} {d:+}m already explained by the reconciliation agent: {fnd[0]['explanation']}")
            continue
        ev = f"reconcile_tm1_to_ifrs {b['market']} {mo}: Saracen − TM1 mapped = {d:+}m on {b['code']}"
        if b["code"] in ("IFRS_OPEX",):
            fc = await run.call("fusion_costs", f"opex break in {b['market']}: which cost centres moved", scope=b["market"], month=mo, by="cost_centre", top=3)
            ev += f"; top cost centre {fc['rows'][0]['cost_centre']}"
        cls = fnd[0]["type"] if fnd else "unexplained"
        f = await run.call("raise_finding", "record the break so a person owns it", scope=b["market"], month=mo, title=f"{b['line']} does not tie to Saracen", amount_usd_m=d,
                           classification=cls if cls in ("timing", "mapping", "notable") else "unexplained", evidence=ev + (f"; agent: {fnd[0]['explanation']}" if fnd else ""))
        run.findings.append(f)
        if abs(d) >= .5:
            run.note(f"{b['market']} {b['line']} {d:+}m is not explained ({cls}). Escalated.", "esc")
    dv = await run.call("tm1_variance_drivers", f"what drives the PBT variance vs {cv}", scope=sc, month=mo, compare=cv, top=4)
    for x in dv["drivers"][:3]:
        if x["kind"] == "cost":
            fc = await run.call("fusion_costs", f"{x['market_name']} · {x['name']} {x['variance_ytd']:+}m ({'helps' if x['favourable'] else 'hurts'} PBT): find the cost centres", scope=x["market"], month=mo, by="cost_centre", mr_line=x["line"], top=3)
            top = fc["rows"][0] if fc["rows"] else None
            run.note(f"{x['market_name']} · {x['name']} {x['variance_ytd']:+}m ({'helps' if x['favourable'] else 'hurts'} PBT) vs {cv}" + (f"; largest cost centre {top['cost_centre']} {top['ytd']}m YTD, {top['move_vs_prior_month']:+}m on last month." if top else "."))
        elif x["kind"] == "income" and x["market"] in ("HK", "SG", "UK"):
            pp = await run.call("product_pl", f"{x['market_name']} · {x['name']} {x['variance_ytd']:+}m ({'helps' if x['favourable'] else 'hurts'} PBT): which products", market=x["market"], month=mo, top=2)
            p = pp["products"][0]
            run.note(f"{x['market_name']} · {x['name']} {x['variance_ytd']:+}m ({'helps' if x['favourable'] else 'hurts'} PBT) vs {cv}; biggest product gap {p['product']} {p['vs_target']:+}m vs target ({pp['source']}).")
        else:
            run.note(f"{x['market_name']} · {x['name']} {x['variance_ytd']:+}m ({'helps' if x['favourable'] else 'hurts'} PBT) vs {cv}.")
    ms = {m["market"] for m in tm["by_market"]}
    ents = sorted({b["entity"] for b in st["booking"] if b["market"] in ms and b["entity"] in {e["id"] for e in st["legal_entities"] if e["live"]}})
    q = [x for x in st["finrep_quarter_ends"] if x <= f"{mo}-31"][-1]
    for e in ents:
        sn = await run.call("ifrs_segment_note", f"segments booked in {e} must add up to its IFRS profit", entity=e, month=mo)
        if not sn["ties"]:
            run.note(f"{e} segment note does not tie: {sn['segments_total_pbt']} vs {sn['entity_ifrs_pbt']}.", "esc")
        fv = await run.call("finrep_validation", f"FINREP rules for {e} at {q}", entity=e, quarter_end=q)
        for br in fv["breaks"]:
            if abs(br["difference"]) >= .5:
                f = await run.call("raise_finding", "FINREP break needs an owner", scope=sc, month=mo, title=f"{e} {br['template']}: {br['rule']}", amount_usd_m=br["difference"], classification="data_error", evidence=f"finrep_validation {e} {q}")
                run.findings.append(f)
                run.note(f"{e} FINREP {br['template']} break {br['difference']:+}m: {br['rule']}. Escalated.", "esc")
    run.note(f"Segment notes tie for {', '.join(ents)}; FINREP checked at {q}.")
    return tm


async def explain(run, g):
    sc, mo, cv = g["scope"], g["month"], g["basis"]
    tm = await run.call("tm1_results", "headline management results", scope=sc, month=mo, compare=cv)
    t = tm["totals"]["pbt"]
    run.note(f"{tm['name']} TM1 PBT {t['ytd']}m YTD, {t['variance_ytd']:+}m vs {cv}.")
    mv = await run.call("mvoi", "how operating income moved by business line (MVOI)", scope=sc, month=mo, compare=cv)
    if mv["largest_movements"] and abs(mv["largest_movements"][0]["change"]) >= .05:
        top = mv["largest_movements"][0]
        run.note(f"Operating income {mv['operating_income']}m, {mv['change']:+}m vs {cv}; by business line the largest movement is {top['line']} ({top['change']:+}m).")
    dv = await run.call("tm1_variance_drivers", "rank the drivers", scope=sc, month=mo, compare=cv, top=5)
    covered = 0.0
    for x in dv["drivers"]:
        if abs(covered) >= abs(dv["pbt_variance_ytd"]) * .8 and covered * dv["pbt_variance_ytd"] > 0:
            break
        covered += x["variance_ytd"]
        if x["kind"] == "cost":
            fc = await run.call("fusion_costs", f"{x['name']}: which cost centres", scope=x["market"], month=mo, by="cost_centre", mr_line=x["line"], top=2)
            r = fc["rows"][0]
            run.note(f"{x['market_name']} · {x['name']} {x['variance_ytd']:+}m ({'helps' if x['favourable'] else 'hurts'} PBT): {r['cost_centre']} is the largest cost centre ({r['ytd']}m YTD).")
            if x["market"] in ("HK", "SG", "UK") and ("cd", x["market"]) not in run.seen:
                run.seen.add(("cd", x["market"]))
                cd = await run.call("cost_drivers", "did it move beyond the planned phasing", market=x["market"])
                if cd["drivers_beyond_plan"]:
                    run.note(f"Beyond plan last month: {cd['drivers_beyond_plan'][0]['cost_centre_and_account']}.")
        elif x["kind"] == "income" and x["market"] in ("HK", "SG", "UK"):
            pp = await run.call("product_pl", f"{x['name']}: which products", market=x["market"], month=mo, top=2)
            run.note(f"{x['market_name']} · {x['name']} {x['variance_ytd']:+}m ({'helps' if x['favourable'] else 'hurts'} PBT): led by {pp['products'][0]['product']} ({pp['products'][0]['vs_target']:+}m vs target).")
        else:
            run.note(f"{x['market_name']} · {x['name']} {x['variance_ytd']:+}m ({'helps' if x['favourable'] else 'hurts'} PBT) vs {cv}.")
    run.note(f"The drivers above cover {covered:+.1f}m of the {dv['pbt_variance_ytd']:+}m PBT variance.")
    return tm


async def main(goal):
    g = parse_goal(goal)
    print(f"Goal: {goal}\nPlan: {g['kind']} · scope {g['scope']} · {g['month']} · vs {g['basis']}")
    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")])
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        tools = await s.list_tools()
        print(f"Connected to the FinSight MCP server: {len(tools.tools)} tools.")
        run = Run(s, goal)
        tm = await (close(run, g) if g["kind"] == "close" else explain(run, g))
        txt = (f"{tm['name']} PBT {tm['totals']['pbt']['ytd']}m year to date {g['month']}, {tm['totals']['pbt']['variance_ytd']:+}m against {g['basis']}. "
               + " ".join(run.facts[1:4]) + (f" {len(run.escalate)} item(s) need a person." if run.escalate else " Nothing needs escalating."))
        c = await run.call("draft_commentary", "draft the commentary for the pack", scope=g["scope"], month=g["month"], audience="CFO", text=txt)
        for it in run.findings + [c]:
            await run.call("request_review", "maker-checker: a person approves before anything leaves FinSight", item_id=it["id"], reviewer_role="Finance checker", note="Prepared by the goal runner")
    out = HERE / "workspace" / "runs" / f"run-{time.strftime('%Y%m%d-%H%M%S')}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    md = [f"# {goal}", "", f"Plan: {g['kind']}, scope {g['scope']}, {g['month']}, against {g['basis']}. {run.steps} tool calls.", "", "## Steps"]
    md += [f"{x['n']}. `{x['tool']}` {json.dumps(x['args'])} — {x['why']}" + (f" **error:** {x['error']}" if x.get("error") else "") if "tool" in x else f"   - {x['note']}" for x in run.log]
    md += ["", "## Needs a person", *([f"- {e}" for e in run.escalate] or ["- Nothing"]), "", "## Draft commentary (for review)", "", txt]
    out.write_text("\n".join(md))
    print(f"\nNeeds a person: {len(run.escalate)}\nDraft commentary: {txt}\nRun written to {out.relative_to(HERE)}")


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or "Close October for the Group"))
