"""Score the pilot agents against the planted faults (data/answer_key.json).

    python3 evaluate.py            # offline playbook: the agents' checks, no API call
    python3 evaluate.py --llm      # the model runs each agent (needs credentials; approvals auto-accepted)

Each agent is scored on the faulted data (caught / missed / false alarms) and on the clean data
(where any finding beyond the known notable items is a false alarm).
"""

import argparse
import json
from pathlib import Path

import agents as A

KEY = json.loads((Path(__file__).resolve().parent / "data" / "answer_key.json").read_text())


def run(name, dataset, llm):
    return A.run_agent(name, dataset, auto_approve=True, verbose=False) if llm else A.run_offline(name, dataset)


def norm_period(p):
    return p[:7]


def match_fault(f, x):
    if norm_period(x["period"]) != norm_period(f.get("period") or f.get("reference_date") or f.get("to_period")) or x["market"] != f["market"]:
        return False
    if f["type"] == "largest_driver":
        return x["type"] == "largest_driver" and x["reference"] == f["journal_id"]
    if f["type"] == "validation_break":
        return x["type"] == "validation_break" and f["template"] in x["reference"]
    if f["type"] == "statement_break":
        return x["type"] == "statement_break" and f["statement"] in x["reference"]
    if f["type"] in ("mapping", "unexplained"):
        return x["type"] == f["type"]
    if f["type"] == "unallocated":
        return x["type"] == "unallocated" and f["line"] in x["reference"]
    if x["type"] != f["type"]:
        return False
    return f.get("journal_id", f.get("account")) in (x["reference"], x["reference"].split(" ")[0]) or f["type"] == "recharge_spike"


def score(name, llm):
    faults = [f for f in KEY["faults"] if f["agent"] == name]
    expl = [e for e in KEY["expected_explained"] if e["agent"] == name]
    out = run(name, "faulted", llm)
    finds = [x for x in out["findings"] if x["type"] != "commentary"]
    caught, used = [], set()
    for f in faults:
        hit = next((i for i, x in enumerate(finds) if i not in used and match_fault(f, x)), None)
        if hit is not None:
            used.add(hit)
            caught.append(f["id"])
    for e in expl:
        hit = next((i for i, x in enumerate(finds) if i not in used and x["type"] == "notable" and x["market"] == e["market"]
                    and norm_period(x["period"]) == e["period"]), None)
        if hit is not None:
            used.add(hit)
    extra = [finds[i] for i in range(len(finds)) if i not in used and finds[i]["type"] != "largest_driver"]
    routed_ok = all(any(r["market"] == f["market"] and norm_period(r["period"]) == f["period"] for r in out["routed_to_checker"])
                    for f in faults if f.get("expected_action") == "route_to_checker")
    clean = run(name, "clean", llm)
    clean_extra = [x for x in clean["findings"] if x["type"] not in ("notable", "commentary", "largest_driver")]
    return {"agent": name, "planted": [f["id"] for f in faults], "caught": caught,
            "missed": [f["id"] for f in faults if f["id"] not in caught],
            "notables_explained": f"{len(expl) - sum(1 for e in expl if not any(x['type'] == 'notable' and x['market'] == e['market'] and norm_period(x['period']) == e['period'] for x in finds))} of {len(expl)}" if expl else "n/a",
            "false_alarms_faulted": len(extra), "false_alarms_clean": len(clean_extra), "routed_correctly": routed_ok}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true")
    a = ap.parse_args()
    rows = [score(n, a.llm) for n in A.AGENTS]
    print(f"{'Agent':16s} {'Caught':12s} {'Missed':8s} {'Notables':9s} {'False alarms (faulted / clean)':31s} Routed")
    for r in rows:
        print(f"{r['agent']:16s} {', '.join(r['caught']) or '-':12s} {', '.join(r['missed']) or '-':8s} {r['notables_explained']:9s} "
              f"{str(r['false_alarms_faulted']) + ' / ' + str(r['false_alarms_clean']):31s} {'yes' if r['routed_correctly'] else 'NO'}")
    Path("results.json").write_text(json.dumps(rows, indent=2))
    ok = all(not r["missed"] and r["false_alarms_faulted"] == 0 and r["false_alarms_clean"] == 0 and r["routed_correctly"] for r in rows)
    print("\nAll agents pass." if ok else "\nSome agents did not pass.")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
