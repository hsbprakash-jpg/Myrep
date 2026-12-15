"""Stand-in HMI and BFA APIs, serving the synthetic product P&L, for building and testing the connectors.

The two systems are deliberately given different API shapes, auth paths, period formats and paging,
because real source systems differ, and the connector's job is to absorb that. The shapes here are
assumptions to confirm with the HMI and BFA owners (see openapi.yaml).

    python3 mock_server.py                      # http://127.0.0.1:8800, faulted pilot data
    python3 mock_server.py --dataset clean --port 8801 --flaky

HMI   POST /hmi/oauth/token                          form: grant_type=client_credentials, client_id, client_secret
      GET  /hmi/api/v1/product-pl?entity=IWPB_HK&period=202610&version=ACT&page=1&page_size=500
      GET  /hmi/api/v1/health
BFA   POST /bfa/oauth2/token                         JSON: {"clientId", "clientSecret"}
      GET  /bfa/v2/pnl/products?market=UK&from=2026-01&to=2026-10&scenario=Actual&cursor=...
      GET  /bfa/v2/health

--flaky makes the first data request to each source fail with 429 (rate limited), to exercise retries.
Test credentials only: client id "finsight-pilot", secret "pilot-secret". Never reuse these anywhere real.
"""

import argparse
import csv
import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
DATASETS = {"clean": ROOT / "finsight-synthetic-data" / "output", "faulted": ROOT / "finsight-agents" / "data" / "faulted"}
CLIENTS = {"finsight-pilot": "pilot-secret"}
TOKENS = {}  # token -> (source, expiry)
HMI_VERSION = {"Actual": "ACT", "Target": "TGT"}
STATE = {"flaky": False, "tripped": set(), "rows": {}}


def load(dataset):
    for src in ("hmi", "bfa"):
        with (DATASETS[dataset] / f"{src}_product_pl.csv").open(encoding="utf-8") as f:
            STATE["rows"][src] = list(csv.DictReader(f))


class Handler(BaseHTTPRequestHandler):
    server_version = "FinSightMock/1.0"

    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, headers=None):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n).decode() if n else ""

    def issue(self, src, cid, secret):
        if CLIENTS.get(cid) != secret:
            return None
        tok = secrets.token_urlsafe(24)
        TOKENS[tok] = (src, time.time() + 3600)
        return tok

    def authed(self, src):
        h = self.headers.get("Authorization", "")
        tok = h[7:] if h.startswith("Bearer ") else ""
        s, exp = TOKENS.get(tok, (None, 0))
        return s == src and exp > time.time()

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/hmi/oauth/token":
            f = {k: v[0] for k, v in parse_qs(self.body()).items()}
            tok = f.get("grant_type") == "client_credentials" and self.issue("hmi", f.get("client_id"), f.get("client_secret"))
            return self.send(200, {"access_token": tok, "token_type": "Bearer", "expires_in": 3600}) if tok else self.send(401, {"error": "invalid_client"})
        if path == "/bfa/oauth2/token":
            try:
                f = json.loads(self.body() or "{}")
            except ValueError:
                f = {}
            tok = self.issue("bfa", f.get("clientId"), f.get("clientSecret"))
            return self.send(200, {"accessToken": tok, "expiresIn": 3600}) if tok else self.send(401, {"message": "Unknown client"})
        self.send(404, {"error": "not found"})

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path in ("/hmi/api/v1/health", "/bfa/v2/health"):
            return self.send(200, {"status": "ok", "source": u.path.split("/")[1].upper(), "dataAsOf": "2026-11-05"})
        src = "hmi" if u.path == "/hmi/api/v1/product-pl" else "bfa" if u.path == "/bfa/v2/pnl/products" else None
        if not src:
            return self.send(404, {"error": "not found"})
        if not self.authed(src):
            return self.send(401, {"error": "invalid_token"})
        if STATE["flaky"] and src not in STATE["tripped"]:
            STATE["tripped"].add(src)
            return self.send(429, {"error": "rate_limited"}, {"Retry-After": "1"})
        return self.hmi(q) if src == "hmi" else self.bfa(q)

    def hmi(self, q):
        period = q.get("period", "")
        if len(period) != 6 or not period.isdigit():
            return self.send(400, {"error": "period must be YYYYMM"})
        ver = {v: k for k, v in HMI_VERSION.items()}.get(q.get("version", "ACT"))
        rows = [r for r in STATE["rows"]["hmi"] if r["entity"] == q.get("entity") and r["period"] == f"{period[:4]}-{period[4:]}" and r["version"] == ver]
        page, size = int(q.get("page", 1)), min(int(q.get("page_size", 500)), 500)
        chunk = rows[(page - 1) * size: page * size]
        self.send(200, {"data": [{"ENTITY": r["entity"], "PERIOD": period, "VERSION": HMI_VERSION[r["version"]], "PROD_CD": r["product_code"],
                                  "PROD_DESC": r["product_name"], "MR_LINE": r["mr_line"], "AMT_USD": round(float(r["amount_usd_m"]) * 1e6, 2)}
                                 for r in chunk],
                        "page": page, "total_pages": max(1, -(-len(rows) // size)), "total_records": len(rows)})

    def bfa(self, q):
        mk, lo, hi, sc = q.get("market"), q.get("from", "0000-00"), q.get("to", "9999-99"), q.get("scenario", "Actual")
        rows = [r for r in STATE["rows"]["bfa"] if r["market"] == mk and lo <= r["period"] <= hi and r["version"] == sc]
        start = int(q.get("cursor") or 0)
        chunk = rows[start:start + 250]
        nxt = start + 250 if start + 250 < len(rows) else None
        self.send(200, {"items": [{"marketCode": r["market"], "month": r["period"], "scenario": r["version"], "productId": r["product_code"],
                                   "productName": r["product_name"], "lineCode": r["mr_line"], "valueUsdM": float(r["amount_usd_m"])} for r in chunk],
                        "nextCursor": str(nxt) if nxt is not None else None})


def serve(dataset="faulted", port=8800, flaky=False):
    load(dataset)
    STATE["flaky"], STATE["tripped"] = flaky, set()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return httpd


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", choices=DATASETS, default="faulted")
    ap.add_argument("--port", type=int, default=8800)
    ap.add_argument("--flaky", action="store_true")
    a = ap.parse_args()
    httpd = serve(a.dataset, a.port, a.flaky)
    print(f"Mock HMI and BFA APIs on http://127.0.0.1:{a.port} ({a.dataset} data)")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
