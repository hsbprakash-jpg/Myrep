"""The five pilot agents for Saracen, Fusion, HMI and BFA.

Each agent is an AI model with a short brief and a narrow set of read-only tools from tools.py.
It finishes by calling submit_findings, whose input is what gets scored and sent on.
Routing a difference to a person (maker-checker) is a tool that asks for human approval
before anything is recorded.

    python3 agents.py reconciliation --dataset faulted          # the model runs the agent
    python3 agents.py cost_driver --dataset faulted --question "Why did UK opex move from Sep to Oct 2026?"
    python3 agents.py cost_anomaly --dataset faulted --offline  # no API call: run the checks directly

Needs:  pip install anthropic   and   ant auth login   # or set ANTHROPIC_API_KEY
"""

import argparse
import os
import json
import sys

from collections import defaultdict

import tools as T

MODEL = os.environ.get("FINSIGHT_MODEL", "")  # the approved model ID, set by the deployment

# ---------------------------------------------------------------------------
# Tool definitions (JSON schema) -> implementations
# ---------------------------------------------------------------------------
MKT = {"type": "string", "enum": ["HK", "SG", "UK"]}
PERIOD = {"type": "string", "description": "Month as YYYY-MM, 2026-01 to 2026-10"}


def tool(name, description, props, required, fn):
    return {"def": {"name": name, "description": description, "strict": True,
                    "input_schema": {"type": "object", "properties": props, "required": required, "additionalProperties": False}},
            "fn": fn}


TOOLS = {
    "saracen_lines": tool("saracen_lines", "Saracen figures for one entity and month. scenario IFRS gives monthly income statement lines; FINREP gives the quarter-end rows (use a quarter-end month).",
                          {"market": MKT, "period": PERIOD, "scenario": {"type": "string", "enum": ["IFRS", "FINREP"]}},
                          ["market", "period", "scenario"], lambda d, a: T.saracen_lines(d, **a)),
    "tm1_lines": tool("tm1_lines", "TM1 management reporting lines for one market and month ($m, costs negative).",
                      {"market": MKT, "period": PERIOD, "version": {"type": "string", "enum": ["Actual", "Target", "PY"]}},
                      ["market", "period", "version"], lambda d, a: T.tm1_lines(d, **a)),
    "notable_register": tool("notable_register", "The approved notable items register: one-off items reported outside the TM1 management view.",
                             {}, [], lambda d, a: T.notable_register(d)),
    "reconcile_mr_to_ifrs": tool("reconcile_mr_to_ifrs", "Ties TM1 to Saracen IFRS for every market and month using the owned mapping table, and classifies each difference as notable, mapping, timing or unexplained.",
                                 {}, [], lambda d, a: T.reconcile_mr_to_ifrs(d)),
    "finrep_validate": tool("finrep_validate", "Runs 36 FINREP validation rules for every entity and quarter end: balance sheet (F 01), amortised cost by stage (F 04.04.1), loans by product (F 05.01), past due by stage and days past due (F 07.01), deposits (F 08.01), allowance movements (F 12.01), performing and non-performing exposures (F 18.00), forborne exposures (F 19.00), profit or loss (F 02.00), and the ties of net loans and PBT to Saracen IFRS.",
                            {}, [], lambda d, a: T.finrep_validate(d)),
    "finrep_qoq": tool("finrep_qoq", "Quarter-on-quarter movement of every cell in one FINREP template for one entity: balances as quarter ends, F 02.00 as each quarter's own amount.",
                       {"market": MKT, "template": {"type": "string", "enum": ["F 01.01", "F 01.02", "F 01.03", "F 02.00", "F 04.04.1", "F 05.01", "F 07.01", "F 08.01", "F 12.01", "F 18.00", "F 19.00"]}},
                       ["market", "template"], lambda d, a: T.finrep_qoq(d, **a)),
    "ifrs_statement_checks": tool("ifrs_statement_checks", "Checks the IFRS primary statements (income statement and balance sheet) for every entity and month: subtotals, that the balance sheet balances, that the income statement agrees with the Saracen IFRS summary lines, and at quarter ends that loans, equity and profit agree with FINREP.",
                                  {}, [], lambda d, a: T.ifrs_statement_checks(d)),
    "ifrs_statement": tool("ifrs_statement", "One IFRS primary statement for one entity and month: the income statement (month and YTD) or the balance sheet (month end).",
                           {"market": MKT, "period": PERIOD, "statement": {"type": "string", "enum": ["Income statement", "Balance sheet"]}},
                           ["market", "period", "statement"], lambda d, a: T.ifrs_statement(d, **a)),
    "fusion_summary": tool("fusion_summary", "Fusion cost totals for one market and month, grouped by cost_category, cost_centre or account.",
                           {"market": MKT, "period": PERIOD, "by": {"type": "string", "enum": ["cost_category", "cost_centre", "account"]}},
                           ["market", "period", "by"], lambda d, a: T.fusion_summary(d, **a)),
    "fusion_journals": tool("fusion_journals", "The largest Fusion journal lines for one market and month, optionally for one cost centre and/or account. Pass an empty string to leave a filter off.",
                            {"market": MKT, "period": PERIOD, "cost_centre": {"type": "string"}, "account": {"type": "string"}},
                            ["market", "period", "cost_centre", "account"],
                            lambda d, a: T.fusion_journals(d, a["market"], a["period"], a["cost_centre"] or None, a["account"] or None)),
    "scan_anomalies": tool("scan_anomalies", "Scans Fusion for duplicate journals, miscoded cost centres, unreversed accruals, outsize journals and recharge spikes.",
                           {}, [], lambda d, a: T.scan_anomalies(d)),
    "cost_drivers": tool("cost_drivers", "Explains a cost movement between two months for one market: by category, by cost centre, and the cost centre and account lines that moved beyond the planned (TM1 Target) phasing, each with its largest journal.",
                         {"market": MKT, "from_period": PERIOD, "to_period": PERIOD}, ["market", "from_period", "to_period"],
                         lambda d, a: T.cost_drivers(d, **a)),
    "product_tieout": tool("product_tieout", "Ties HMI (Hong Kong) and BFA (Singapore, UK) product P&L to TM1: for every market, month and MR line the products must sum to the TM1 figure. Returns each gap.",
                           {}, [], lambda d, a: T.product_tieout(d)),
    "product_pl": tool("product_pl", "Product P&L for one market over a range of months: revenue, ECL, costs, PBT, PBT against Target and cost-income ratio by product.",
                       {"market": MKT, "from_period": PERIOD, "to_period": PERIOD}, ["market", "from_period", "to_period"],
                       lambda d, a: T.product_pl(d, **a)),
}

FINDING = {"type": "object", "additionalProperties": False,
           "properties": {"market": {"type": "string"}, "period": {"type": "string"},
                          "type": {"type": "string", "description": "notable, mapping, timing, unexplained, validation_break, statement_break, duplicate_journal, miscoded_cost_centre, unreversed_accrual, outsize_journal, recharge_spike or largest_driver, unallocated or over_allocated"},
                          "reference": {"type": "string", "description": "Journal id, line code, account or rule this finding is about"},
                          "amount_usd_m": {"type": "number"},
                          "explanation": {"type": "string", "description": "One or two plain sentences a finance reader can act on"},
                          "action": {"type": "string", "enum": ["explained", "routed_to_checker", "for_review"]}},
           "required": ["market", "period", "type", "reference", "amount_usd_m", "explanation", "action"]}
SUBMIT = {"name": "submit_findings", "description": "Submit the final findings. Call this exactly once, at the end.", "strict": True,
          "input_schema": {"type": "object", "additionalProperties": False, "required": ["summary", "findings"],
                           "properties": {"summary": {"type": "string", "description": "Three to six sentences for the reviewer"},
                                          "findings": {"type": "array", "items": FINDING}}}}
ROUTE = {"name": "route_to_checker", "description": "Send one unexplained difference to a person for maker-checker review. A person approves each routing.", "strict": True,
         "input_schema": {"type": "object", "additionalProperties": False, "required": ["market", "period", "reference", "amount_usd_m", "reason"],
                          "properties": {"market": {"type": "string"}, "period": {"type": "string"}, "reference": {"type": "string"},
                                         "amount_usd_m": {"type": "number"}, "reason": {"type": "string"}}}}

COMMON = """You are a FinSight agent in a bank's management reporting team. TM1 holds the management P&L,
Saracen holds external reporting (IFRS and FINREP scenarios), and Fusion holds the general ledger with
granular cost detail. HMI (Hong Kong) and BFA (Singapore, UK) hold product-level P&L below the TM1 MR lines.
All figures are synthetic test data in USD millions unless a tool says otherwise.
Use only the tools; never estimate a figure a tool can give you. Tools are read-only.
Write for a finance reader: short, specific, with amounts and the market and month.
When you are done, call submit_findings once with every finding."""

AGENTS = {
    "reconciliation": {"owner": "External reporting lead", "tools": ["reconcile_mr_to_ifrs", "notable_register", "saracen_lines", "tm1_lines", "ifrs_statement_checks", "ifrs_statement"], "route": True,
                       "brief": """You are the Reconciliation agent. Tie TM1 to Saracen IFRS for every market and month.
Run reconcile_mr_to_ifrs, then check what it returns against the notable items register and the underlying lines.
For each difference: explain notable items and mapping or timing differences in one sentence each;
for every unexplained difference at or above $0.5m, call route_to_checker before submitting.
Then run ifrs_statement_checks on the IFRS primary income statement and balance sheet. Rules that break at the same
entity and month usually share one cause: report them as one statement_break finding whose reference names the
statement and each rule (use ifrs_statement to find the line), and route it with route_to_checker.""",
                       "task": "Reconcile TM1 to Saracen IFRS for January to October 2026, check the IFRS primary statements, and report every difference."},
    "finrep": {"owner": "Regulatory reporting lead", "tools": ["finrep_validate", "finrep_qoq", "saracen_lines"], "route": True,
               "brief": """You are the FINREP agent. FINREP here covers the main EBA balance sheet and asset quality disclosures:
balance sheet (F 01.01-01.03), financial assets at amortised cost by stage (F 04.04.1), loans by product (F 05.01),
financial assets past due by stage and days past due (F 07.01), deposits (F 08.01), movements in allowances (F 12.01), performing and non-performing exposures (F 18.00) and forborne
exposures (F 19.00), plus profit or loss (F 02.00). Run finrep_validate. Rules that break at the same entity and
quarter end usually share one cause: report them as one validation_break finding whose reference lists each template
and rule, and route it to a person with route_to_checker. Then use finrep_qoq to draft short commentary on each entity's
largest movements in the latest quarter: balance sheet size, Stage 2 and non-performing loans, coverage and forbearance
(as for_review findings of type 'commentary').""",
               "task": "Check the FINREP returns for Q1 to Q3 2026 and draft the Q3 commentary."},
    "cost_driver": {"owner": "Cost controller", "tools": ["cost_drivers", "fusion_summary", "fusion_journals", "tm1_lines"], "route": False,
                    "brief": """You are the Cost driver agent. Explain why costs moved, walking from the TM1 cost line to cost centre,
account, supplier and journal. Separate movement the plan expected (TM1 Target phasing) from movement beyond it,
and name the largest single driver as a 'largest_driver' finding whose reference is the journal id.""",
                    "task": "Why did UK operating expenses move from September to October 2026?"},
    "cost_anomaly": {"owner": "Cost controller", "tools": ["scan_anomalies", "fusion_journals", "fusion_summary"], "route": False,
                     "brief": """You are the Cost anomaly agent. Find journals that look wrong before the numbers reach a pack:
duplicates, miscoded cost centres, unreversed accruals, outsize one-off journals and recharge spikes.
Run scan_anomalies, then look at the journals behind each hit and drop any that the detail shows to be legitimate
(for example an invoice split across cost centres, or an accrual that reverses). Each remaining hit is a for_review finding.""",
                     "task": "Scan Fusion for January to October 2026 and report journals that need review."},
    "product": {"owner": "Product finance lead", "tools": ["product_tieout", "product_pl", "tm1_lines"], "route": True,
                "brief": """You are the Product agent. HMI and BFA split each TM1 MR line across products.
Run product_tieout. Every gap means product reporting no longer adds up to the management view: report each one
as an 'unallocated' or 'over_allocated' finding with the MR line as reference, and route gaps of $0.5m or more to a
person with route_to_checker. Then use product_pl to name the products furthest behind Target this year
(as for_review findings of type 'commentary').""",
                "task": "Check HMI and BFA product P&L against TM1 for January to October 2026."},
}


# ---------------------------------------------------------------------------
# Model loop (manual, so routing to a person can wait for approval)
# ---------------------------------------------------------------------------
def approve(args, auto):
    print(f"\n[maker-checker] Route to a person: {args['market']} {args['period']} {args['reference']} "
          f"{args['amount_usd_m']:+.2f}m — {args['reason']}")
    if auto is not None:
        print(f"[maker-checker] {'approved' if auto else 'declined'} (non-interactive)")
        return auto
    return input("Approve routing? [y/N] ").strip().lower() == "y"


def run_agent(name, dataset="faulted", question=None, auto_approve=None, verbose=True):
    import anthropic

    spec, d = AGENTS[name], T.Data(dataset)
    tools = [TOOLS[t]["def"] for t in spec["tools"]] + ([ROUTE] if spec["route"] else []) + [SUBMIT]
    if not MODEL:
        sys.exit("Set FINSIGHT_MODEL to the approved model ID, or use --offline.")
    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": question or spec["task"]}]
    routed, submitted = [], None
    for _ in range(30):
        resp = client.beta.messages.create(
            model=MODEL, max_tokens=16000, system=COMMON + "\n\n" + spec["brief"], tools=tools, messages=messages,
            thinking={"type": "adaptive"}, output_config={"effort": "high"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError(f"Request declined: {resp.stop_details}")
        if resp.stop_reason == "max_tokens":
            raise RuntimeError("Response hit max_tokens before finishing")
        messages.append({"role": "assistant", "content": resp.content})
        calls = [b for b in resp.content if b.type == "tool_use"]
        if not calls:
            if submitted:
                break
            messages.append({"role": "user", "content": "Call submit_findings with your findings to finish."})
            continue
        results = []
        for c in calls:
            try:
                if c.name == "submit_findings":
                    submitted, out = c.input, "Received."
                elif c.name == "route_to_checker":
                    ok = approve(c.input, auto_approve)
                    if ok:
                        routed.append(c.input)
                    out = "Routed to the checker queue." if ok else "The reviewer declined this routing. Record it as for_review instead."
                else:
                    if verbose:
                        print(f"  · {c.name}({json.dumps(c.input)})")
                    out = json.dumps(TOOLS[c.name]["fn"](d, c.input))
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": out})
            except Exception as e:  # a failed tool goes back to the model as an error, not a crash
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": f"Error: {e}", "is_error": True})
        messages.append({"role": "user", "content": results})
        if submitted:
            break
    if not submitted:
        raise RuntimeError("Agent stopped without submitting findings")
    submitted["routed_to_checker"] = routed
    return submitted


# ---------------------------------------------------------------------------
# Offline playbook: the same checks, no model call (used for scoring and CI)
# ---------------------------------------------------------------------------
def run_offline(name, dataset="faulted"):
    d = T.Data(dataset)
    f = []
    if name == "reconciliation":
        for x in T.reconcile_mr_to_ifrs(d):
            f.append({"market": x["market"], "period": x["period"], "type": x["class"], "reference": x["line"],
                      "amount_usd_m": x["difference_usd_m"], "explanation": x["explanation"],
                      "action": "routed_to_checker" if x["action"] == "route_to_checker" else "explained"})
        br = defaultdict(list)
        for x in T.ifrs_statement_checks(d):
            if x["status"] == "break":
                br[(x["market"], x["period"])].append(x)
        for (mk, p), xs in br.items():
            f.append({"market": mk, "period": p, "type": "statement_break",
                      "reference": "; ".join(f"{x['statement']} · {x['rule']}" for x in xs), "amount_usd_m": xs[0]["difference_usd_m"],
                      "explanation": "; ".join(f"{x['rule']} fails by {x['difference_usd_m']:+.1f}m" for x in xs), "action": "routed_to_checker"})
    elif name == "finrep":
        # One finding per entity and quarter end, listing every rule that breaks there (they usually share one cause)
        br = defaultdict(list)
        for x in T.finrep_validate(d):
            if x["status"] == "break":
                br[(x["market"], x["reference_date"])].append(x)
        for (mk, ref), xs in br.items():
            f.append({"market": mk, "period": ref, "type": "validation_break",
                      "reference": "; ".join(f"{x['template']} · {x['rule']}" for x in xs), "amount_usd_m": xs[0]["difference_usd_m"],
                      "explanation": "; ".join(f"{x['rule']} fails by {x['difference_usd_m']:+.1f}m" for x in xs), "action": "routed_to_checker"})
    elif name == "cost_driver":
        cd = T.cost_drivers(d, "UK", "2026-09", "2026-10")
        top = cd["drivers_beyond_plan"][0]
        f.append({"market": "UK", "period": "2026-10", "type": "largest_driver", "reference": top["largest_journal"]["journal_id"],
                  "amount_usd_m": top["unexplained_movement_usd_m"],
                  "explanation": f"{top['cost_centre_and_account']} moved {top['unexplained_movement_usd_m']:+.2f}m beyond plan; largest journal {top['largest_journal']['description']}",
                  "action": "for_review"})
    elif name == "product":
        for x in T.product_tieout(d):
            f.append({"market": x["market"], "period": x["period"], "type": x["class"], "reference": f"{x['source']} · {x['mr_line']}",
                      "amount_usd_m": x["difference_usd_m"], "explanation": x["explanation"],
                      "action": "routed_to_checker" if x["action"] == "route_to_checker" else "for_review"})
    elif name == "cost_anomaly":
        for x in T.scan_anomalies(d):
            f.append({"market": x["market"], "period": x["period"], "type": x["type"], "reference": x.get("journal_id") or x.get("account"),
                      "amount_usd_m": round(x["usd"] / 1e6, 3), "explanation": x["detail"], "action": "for_review"})
    return {"summary": f"Offline playbook, {len(f)} findings.", "findings": f,
            "routed_to_checker": [x for x in f if x["action"] == "routed_to_checker"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("agent", choices=AGENTS)
    ap.add_argument("--dataset", choices=["clean", "faulted"], default="faulted")
    ap.add_argument("--question")
    ap.add_argument("--offline", action="store_true", help="run the checks without calling the model")
    ap.add_argument("--yes", action="store_true", help="approve every routing without asking (demo only)")
    a = ap.parse_args()
    out = run_offline(a.agent, a.dataset) if a.offline else run_agent(a.agent, a.dataset, a.question, True if a.yes else None)
    json.dump(out, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
