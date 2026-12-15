"""FinSight connectors for HMI and BFA: pull product-level P&L over each system's API.

Each source has its own API shape. An adapter per source handles auth, paging, period format and
field names, and returns rows in one canonical layout that the FinSight tools and agents use:

    source, market, entity, period (YYYY-MM), version (Actual | Target),
    product_code, product_name, mr_line, amount_usd_m

Credentials come from environment variables named in sources.json (never from code or files):
    FINSIGHT_HMI_CLIENT_ID, FINSIGHT_HMI_CLIENT_SECRET, FINSIGHT_BFA_CLIENT_ID, FINSIGHT_BFA_CLIENT_SECRET
Base URLs come from sources.json, or FINSIGHT_HMI_URL / FINSIGHT_BFA_URL to override.

    python3 connector.py health
    python3 connector.py sync --out ./synced          # writes hmi_product_pl.csv and bfa_product_pl.csv
    python3 connector.py sync --source bfa --market UK --from 2026-08 --to 2026-10

Read-only: the connectors only ever call GET on data endpoints.
"""

import argparse
import csv
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "sources.json").read_text())
CANONICAL = ["source", "market", "entity", "period", "version", "product_code", "product_name", "mr_line", "amount_usd_m"]
MONTHS = [f"2026-{m:02d}" for m in range(1, 11)]


class SourceError(RuntimeError):
    pass


class Connector:
    """Shared plumbing: token caching, retries with backoff, JSON over HTTPS."""
    name = ""

    def __init__(self, base_url=None, client_id=None, client_secret=None, timeout=20, max_retries=4):
        cfg = CONFIG[self.name]
        self.cfg = cfg
        self.base = (base_url or os.environ.get(f"FINSIGHT_{self.name.upper()}_URL") or cfg["base_url"]).rstrip("/")
        self.client_id = client_id or os.environ.get(cfg["client_id_env"])
        self.client_secret = client_secret or os.environ.get(cfg["client_secret_env"])
        self.timeout, self.max_retries = timeout, max_retries
        self._token, self._expiry = None, 0.0
        self.stats = {"requests": 0, "retries": 0, "pages": 0, "rows": 0}

    # -- HTTP -----------------------------------------------------------------
    def _call(self, method, path, params=None, body=None, headers=None, auth=True):
        url = self.base + path + ("?" + urllib.parse.urlencode(params) if params else "")
        for attempt in range(self.max_retries + 1):
            h = {"Accept": "application/json", **(headers or {})}
            if auth:
                h["Authorization"] = "Bearer " + self.token()
            req = urllib.request.Request(url, data=body, method=method, headers=h)
            self.stats["requests"] += 1
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.loads(r.read().decode())
            except urllib.error.HTTPError as e:
                if e.code == 401 and auth and attempt == 0:
                    self._token = None          # token expired or revoked: get a new one once
                    continue
                if e.code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    wait = float(e.headers.get("Retry-After") or 0) or min(2 ** attempt, 30)
                    self.stats["retries"] += 1
                    time.sleep(wait)
                    continue
                raise SourceError(f"{self.name.upper()} {method} {path} failed: HTTP {e.code} {e.read()[:200]!r}") from None
            except urllib.error.URLError as e:
                if attempt < self.max_retries:
                    self.stats["retries"] += 1
                    time.sleep(min(2 ** attempt, 30))
                    continue
                raise SourceError(f"{self.name.upper()} unreachable at {self.base}: {e.reason}") from None
        raise SourceError(f"{self.name.upper()} {method} {path}: retries exhausted")

    def token(self):
        if self._token and time.time() < self._expiry - 60:
            return self._token
        if not (self.client_id and self.client_secret):
            raise SourceError(f"No credentials for {self.name.upper()}: set {self.cfg['client_id_env']} and {self.cfg['client_secret_env']}")
        self._token, ttl = self._fetch_token()
        self._expiry = time.time() + ttl
        return self._token

    def health(self):
        t = time.time()
        out = self._call("GET", self.cfg["health_path"], auth=False)
        return {"source": self.name.upper(), "base_url": self.base, "ok": out.get("status") == "ok",
                "data_as_of": out.get("dataAsOf"), "latency_ms": round((time.time() - t) * 1000)}

    def pull(self, markets=None, periods=MONTHS, versions=("Actual", "Target")):
        rows = []
        for mk in markets or self.cfg["markets"]:
            for v in versions:
                rows += self._pull(mk, periods, v)
        validate(rows, self.name.upper())
        self.stats["rows"] = len(rows)
        return rows


class HMI(Connector):
    """HMI: OAuth form login, one entity-month per query, page-numbered, amounts in USD units."""
    name = "hmi"
    VERSION = {"Actual": "ACT", "Target": "TGT"}

    def _fetch_token(self):
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": self.client_id,
                                       "client_secret": self.client_secret}).encode()
        r = self._call("POST", self.cfg["token_path"], body=body, auth=False,
                       headers={"Content-Type": "application/x-www-form-urlencoded"})
        return r["access_token"], r.get("expires_in", 3600)

    def _pull(self, market, periods, version):
        out, entity = [], self.cfg["entities"][market]
        for p in periods:
            page = 1
            while True:
                r = self._call("GET", self.cfg["data_path"], {"entity": entity, "period": p.replace("-", ""),
                                                              "version": self.VERSION[version], "page": page, "page_size": 500})
                self.stats["pages"] += 1
                out += [{"source": "HMI", "market": market, "entity": x["ENTITY"], "period": f"{x['PERIOD'][:4]}-{x['PERIOD'][4:]}",
                         "version": version, "product_code": x["PROD_CD"], "product_name": x["PROD_DESC"],
                         "mr_line": x["MR_LINE"], "amount_usd_m": round(float(x["AMT_USD"]) / 1e6, 4)} for x in r["data"]]
                if page >= r["total_pages"]:
                    break
                page += 1
        return out


class BFA(Connector):
    """BFA: JSON login, a market and month range per query, cursor paging, amounts already in $m."""
    name = "bfa"

    def _fetch_token(self):
        r = self._call("POST", self.cfg["token_path"], auth=False, headers={"Content-Type": "application/json"},
                       body=json.dumps({"clientId": self.client_id, "clientSecret": self.client_secret}).encode())
        return r["accessToken"], r.get("expiresIn", 3600)

    def _pull(self, market, periods, version):
        out, cursor = [], None
        while True:
            q = {"market": market, "from": min(periods), "to": max(periods), "scenario": version}
            if cursor:
                q["cursor"] = cursor
            r = self._call("GET", self.cfg["data_path"], q)
            self.stats["pages"] += 1
            out += [{"source": "BFA", "market": x["marketCode"], "entity": self.cfg["entities"][x["marketCode"]], "period": x["month"],
                     "version": x["scenario"], "product_code": x["productId"], "product_name": x["productName"],
                     "mr_line": x["lineCode"], "amount_usd_m": round(float(x["valueUsdM"]), 4)}
                    for x in r["items"] if x["month"] in periods]
            cursor = r.get("nextCursor")
            if not cursor:
                return out


SOURCES = {"hmi": HMI, "bfa": BFA}


def validate(rows, src):
    """Reject a pull that would silently corrupt the product view."""
    seen = set()
    for i, r in enumerate(rows):
        missing = [c for c in CANONICAL if r.get(c) in (None, "")]
        if missing:
            raise SourceError(f"{src} row {i}: missing {missing}")
        if not isinstance(r["amount_usd_m"], float):
            raise SourceError(f"{src} row {i}: amount is not a number")
        k = (r["market"], r["period"], r["version"], r["product_code"], r["mr_line"])
        if k in seen:
            raise SourceError(f"{src}: duplicate row for {k}")
        seen.add(k)


def write_csv(rows, path):
    with Path(path).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CANONICAL)
        w.writeheader()
        w.writerows({**r, "amount_usd_m": f"{r['amount_usd_m']:.4f}"} for r in rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["health", "sync"])
    ap.add_argument("--source", choices=["hmi", "bfa", "all"], default="all")
    ap.add_argument("--market")
    ap.add_argument("--from", dest="lo", default=MONTHS[0])
    ap.add_argument("--to", dest="hi", default=MONTHS[-1])
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    for s in (["hmi", "bfa"] if a.source == "all" else [a.source]):
        c = SOURCES[s]()
        if a.command == "health":
            print(json.dumps(c.health()))
            continue
        periods = [p for p in MONTHS if a.lo <= p <= a.hi]
        rows = c.pull([a.market] if a.market else None, periods)
        Path(a.out).mkdir(parents=True, exist_ok=True)
        write_csv(rows, Path(a.out) / f"{s}_product_pl.csv")
        print(f"{s.upper()}: {len(rows):,} rows in {c.stats['pages']} pages, {c.stats['retries']} retries -> {a.out}/{s}_product_pl.csv")


if __name__ == "__main__":
    main()
