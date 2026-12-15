"""End-to-end test: start the mock HMI and BFA APIs, pull through the connectors, and check the result
matches the source files row for row. Also checks bad credentials, retries on 429, and the tie to TM1.

    python3 test_connector.py
"""

import csv
import os
import sys
import threading
from collections import defaultdict
from pathlib import Path

import connector as C
import mock_server as M

ROOT = Path(__file__).resolve().parent.parent


def main():
    httpd = M.serve("faulted", 8811, flaky=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    os.environ.update({"FINSIGHT_HMI_CLIENT_ID": "finsight-pilot", "FINSIGHT_HMI_CLIENT_SECRET": "pilot-secret",
                       "FINSIGHT_BFA_CLIENT_ID": "finsight-pilot", "FINSIGHT_BFA_CLIENT_SECRET": "pilot-secret"})
    ok = True

    def check(name, cond, detail=""):
        nonlocal ok
        ok &= bool(cond)
        print(f"{'PASS' if cond else 'FAIL'}  {name}{'  ' + detail if detail else ''}")

    for s in ("hmi", "bfa"):
        c = C.SOURCES[s](base_url=f"http://127.0.0.1:8811/{s}")
        h = c.health()
        check(f"{s.upper()} health", h["ok"], f"{h['latency_ms']} ms")
        rows = c.pull()
        with (ROOT / "finsight-agents" / "data" / "faulted" / f"{s}_product_pl.csv").open() as f:
            src = {(r["market"], r["period"], r["version"], r["product_code"], r["mr_line"]): round(float(r["amount_usd_m"]), 4) for r in csv.DictReader(f)}
        got = {(r["market"], r["period"], r["version"], r["product_code"], r["mr_line"]): r["amount_usd_m"] for r in rows}
        check(f"{s.upper()} pull matches source", got == src, f"{len(rows):,} rows, {c.stats['pages']} pages, {c.stats['retries']} retry after 429")
        check(f"{s.upper()} retried the rate-limited request", c.stats["retries"] >= 1)
        bad = C.SOURCES[s](base_url=f"http://127.0.0.1:8811/{s}", client_id="finsight-pilot", client_secret="wrong")
        try:
            bad.pull(periods=["2026-10"])
            check(f"{s.upper()} rejects bad credentials", False)
        except C.SourceError as e:
            check(f"{s.upper()} rejects bad credentials", "401" in str(e))

    # The API path gives the agents the same answer as the files
    sys.path.insert(0, str(ROOT / "finsight-agents"))
    import tools as T
    via_api = T.product_tieout(T.Data("faulted", product_api="http://127.0.0.1:8811"))
    via_csv = T.product_tieout(T.Data("faulted"))
    check("Product tie-out via API equals via files", via_api == via_csv, f"{len(via_api)} finding(s)")
    httpd.shutdown()
    print("\nAll connector tests pass." if ok else "\nSome connector tests failed.")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
