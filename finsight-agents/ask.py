"""Ask FinSight: run TM1, Saracen, Fusion, HMI and BFA in an agentic way by prompting.

Type a question or an instruction in plain English. the AI model picks the tools it needs from the sources you allow,
calls them (read-only), and answers with figures, the source of each, and what to look at next. It can also run
any of the five pilot agents and report what they found.

    python3 ask.py "Why did UK operating expenses rise in October?"
    python3 ask.py "Show the Singapore balance sheet at September and check it balances" --sources saracen
    python3 ask.py "Which products are furthest behind target in Hong Kong?" --sources hmi,tm1
    python3 ask.py "Run the FINREP agent and summarise the breaks"
    python3 ask.py                                   # chat: keep asking follow-up questions

Needs:  pip install anthropic   and   ant auth login   # or set ANTHROPIC_API_KEY
"""

import argparse
import json
import sys

import agents as A
import tools as T

SOURCES = ["tm1", "saracen", "fusion", "hmi", "bfa"]
SOURCE_NAMES = {"tm1": "TM1", "saracen": "Saracen", "fusion": "Fusion", "hmi": "HMI", "bfa": "BFA"}
# Which tools each source opens up (all read-only)
TOOLS_BY_SOURCE = {
    "tm1": ["tm1_lines", "notable_register"],
    "saracen": ["saracen_lines", "ifrs_statement", "ifrs_statement_checks", "finrep_validate", "finrep_qoq", "reconcile_mr_to_ifrs"],
    "fusion": ["fusion_summary", "fusion_journals", "scan_anomalies", "cost_drivers"],
    "hmi": ["product_pl", "product_tieout"],
    "bfa": ["product_pl", "product_tieout"],
}
# Which sources each pilot agent needs
AGENT_SOURCES = {"reconciliation": {"tm1", "saracen"}, "finrep": {"saracen"}, "cost_driver": {"fusion", "tm1"},
                 "cost_anomaly": {"fusion"}, "product": {"tm1"}}
PRODUCT_MARKETS = {"hmi": ["HK"], "bfa": ["SG", "UK"]}

BRIEF = """You are Ask FinSight, an agent for a bank's management reporting team. You can reach these sources
through read-only tools: {sources}. TM1 holds the management P&L (Actual, Target, PY). Saracen holds external
reporting: the IFRS scenario (summary lines, and the primary income statement and balance sheet) and the FINREP
scenario (quarterly EBA templates). Fusion holds the general ledger with granular cost detail by cost centre,
account and journal. HMI (Hong Kong) and BFA (Singapore, UK) hold product P&L below the TM1 MR lines.
Data covers January to October 2026; FINREP quarter ends are 2026-03-31, 2026-06-30 and 2026-09-30. Markets are HK,
SG and UK. All figures are synthetic pilot data in USD millions unless a tool says otherwise.

Work out which tools answer the request, call them, and never estimate a figure a tool can give you. If the request
needs a source you were not given, say which source and stop rather than guess. To run one of the pilot agents, call
run_pilot_agent. Answer for a finance reader in plain text: lead with the answer, give the figures with their market,
month and source, then one line on what to look at next. Keep it short; no tables or headings."""


def build_tools(sources):
    names, defs = [], []
    for s in sources:
        names += [t for t in TOOLS_BY_SOURCE[s] if t not in names]
    for n in names:
        d = json.loads(json.dumps(A.TOOLS[n]["def"]))
        if n == "product_pl":  # only the markets the allowed product systems cover
            d["input_schema"]["properties"]["market"] = {"type": "string", "enum": sum((PRODUCT_MARKETS[s] for s in sources if s in PRODUCT_MARKETS), [])}
        defs.append(d)
    runnable = [a for a, need in AGENT_SOURCES.items() if need <= set(sources) and (a != "product" or {"hmi", "bfa"} & set(sources))]
    if runnable:
        defs.append({"name": "run_pilot_agent", "strict": True,
                     "description": "Runs one of the pilot agents on the pilot data (its fixed checks, read-only) and returns its findings: "
                                    "reconciliation (TM1 to Saracen IFRS, plus the IFRS statements), finrep (FINREP validation), "
                                    "cost_driver (UK cost movement Sep to Oct), cost_anomaly (Fusion journal scan), product (HMI and BFA to TM1).",
                     "input_schema": {"type": "object", "additionalProperties": False, "required": ["agent"],
                                      "properties": {"agent": {"type": "string", "enum": runnable}}}})
    return names, defs


def call_tool(d, name, args, allowed):
    if name == "run_pilot_agent":
        return A.run_offline(args["agent"], d.dataset if hasattr(d, "dataset") else "faulted")
    if name not in allowed:
        raise ValueError(f"{name} is not open to this session")
    return A.TOOLS[name]["fn"](d, args)


def ask(messages, sources, dataset="faulted", verbose=True):
    """One turn: runs the model with the allowed tools until it answers. Appends to messages; returns the answer text."""
    import anthropic

    d = T.Data(dataset)
    allowed, defs = build_tools(sources)
    if not A.MODEL:
        sys.exit("Set FINSIGHT_MODEL to the approved model ID.")
    client = anthropic.Anthropic()
    system = BRIEF.format(sources=", ".join(SOURCE_NAMES[s] for s in sources))
    for _ in range(20):
        resp = client.beta.messages.create(
            model=A.MODEL, max_tokens=16000, system=system, tools=defs, messages=messages,
            thinking={"type": "adaptive"}, output_config={"effort": "high"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError(f"Request declined: {resp.stop_details}")
        messages.append({"role": "assistant", "content": resp.content})
        calls = [b for b in resp.content if b.type == "tool_use"]
        if not calls:
            return "".join(b.text for b in resp.content if b.type == "text").strip()
        results = []
        for c in calls:
            if verbose:
                print(f"  · {c.name}({json.dumps(c.input)})", file=sys.stderr)
            try:
                out = json.dumps(call_tool(d, c.name, c.input, allowed))
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": out})
            except Exception as e:  # a failed tool goes back to the model as an error, not a crash
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": f"Error: {e}", "is_error": True})
        messages.append({"role": "user", "content": results})
    raise RuntimeError("Stopped after 20 rounds without an answer")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt", nargs="?", help="what to ask; leave out to chat")
    ap.add_argument("--sources", default=",".join(SOURCES), help="comma-separated: " + ",".join(SOURCES))
    ap.add_argument("--dataset", choices=["clean", "faulted"], default="faulted")
    ap.add_argument("--tools", action="store_true", help="list the tools the chosen sources open, then stop")
    a = ap.parse_args()
    sources = [s.strip().lower() for s in a.sources.split(",") if s.strip()]
    bad = [s for s in sources if s not in SOURCES]
    if bad:
        ap.error(f"unknown source {bad[0]}; choose from {', '.join(SOURCES)}")
    if a.tools:
        print("\n".join(t["name"] for t in build_tools(sources)[1]))
        return
    messages = []
    if a.prompt:
        messages.append({"role": "user", "content": a.prompt})
        print(ask(messages, sources, a.dataset))
        return
    print(f"Ask FinSight · sources: {', '.join(SOURCE_NAMES[s] for s in sources)} · empty line to quit")
    while True:
        q = input("\n> ").strip()
        if not q:
            break
        messages.append({"role": "user", "content": q})
        print("\n" + ask(messages, sources, a.dataset))


if __name__ == "__main__":
    main()
