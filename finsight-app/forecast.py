"""Mock TM1 Forecast version: the latest outlook for each month, January to October 2026.

Synthetic. Target is the plan set at the start of the year; Forecast is the outlook made shortly before each month
closed, so it sits much closer to Actual. For every market, MR line and month the Forecast is the Actual with a
small, steady miss: about 2% on income lines, 1.5% on cost lines and 12% on credit losses, with a bias that is the
same for the whole year for one line in one market (so a market can run consistently ahead of or behind its
forecast) plus a little month-to-month noise. Zero actuals stay zero. Deterministic: the same data every run.
"""
import hashlib, json
from pathlib import Path


def _r(*parts):
    """Deterministic number in [-1, 1) from the parts."""
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(h[:4], "big") / 2 ** 31 - 1


def build(out):
    for mk, vs in out["tm1"].items():
        act = vs["Actual"]
        fc = {}
        for line, arr in act.items():
            tot = sum(arr)
            size = .12 if line == "ECL" else .015 if tot < 0 else .02
            bias = size * _r("fc", mk, line)
            fc[line] = [round(a * (1 - bias - size * .5 * _r("fc", mk, line, i)), 3) if abs(a) > 1e-9 else 0.0 for i, a in enumerate(arr)]
        vs["Forecast"] = fc
    return out


if __name__ == "__main__":
    P = Path(__file__).resolve().parent / "data.json"
    d = json.loads(P.read_text())
    build(d)
    P.write_text(json.dumps(d, separators=(",", ":"), ensure_ascii=False))
    print("data.json", P.stat().st_size, "bytes; Forecast added for", len(d["tm1"]), "markets")
