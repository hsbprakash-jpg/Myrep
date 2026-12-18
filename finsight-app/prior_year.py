"""Mock 2025 (prior year) IFRS primary statements and FINREP returns for every entity, elimination and market key.

Synthetic and clean (no planted faults). How the figures are built:
- Income statement, Jan-Dec 2025: each 2026 line is scaled by the TM1 prior-year version against Actual for the
  same market (revenue lines by the revenue ratio, costs by the cost ratio, credit losses by the ECL ratio), with
  small monthly variation. November and December use the August-October 2026 run-rate. Subtotals are recomputed,
  so every income statement identity holds; tax follows the 2026 effective rate.
- Balance sheet, month ends 2025: total assets follow the 2026 growth rate backwards from January 2026, with a
  small shift in the mix of lines. Capital, share premium and non-controlling interests are held; retained
  earnings roll back with the 2025 profit, so December 2025 plus January 2026 profit gives the January 2026
  figure. Loans to customers and customer accounts take up the rounding, so the balance sheet balances.
- Operating segments (market keys): each 2025 income statement line is aligned across the markets so the
  segments add up to the 2025 Group, as they do in 2026.
- Eliminations: income statement scaled uniformly (intragroup income and expense still cancel); balance sheet
  held at the January 2026 position.
- FINREP 2025 quarter ends: each template is the same quarter's 2026 return (Q3 2026 for December) scaled to the
  2025 IFRS balance sheet, and F 02.00 to the 2025 IFRS profit. Returns balance internally; ties to IFRS are
  approximate. Stored as [base reference, balance sheet factor, profit factor] and applied in the app.
"""
import hashlib, json
from pathlib import Path

IS_INC = ["IS_INT_INC", "IS_INT_EXP", "IS_FEE_INC", "IS_FEE_EXP", "IS_FVTPL", "IS_INS_REV", "IS_INS_EXP", "IS_OOI", "IS_ASSOC"]
IS_COST = ["IS_STAFF", "IS_GA", "IS_DEP", "IS_AMORT", "IS_OTHX"]
ASSETS = ["BS_CASH", "BS_TRADA", "BS_FVTPLA", "BS_DERA", "BS_LOANB", "BS_LOANC", "BS_FININV", "BS_INTANG", "BS_PPE", "BS_TAXA", "BS_OTHA"]
LIABS = ["BS_DEPB", "BS_CUSTAC", "BS_TRADL", "BS_FVL", "BS_DERL", "BS_DEBT", "BS_INSL", "BS_TAXL", "BS_PROV", "BS_OTHL"]
PY_REFS = {"2025-03-31": ("2026-03-31", 2), "2025-06-30": ("2026-06-30", 5), "2025-09-30": ("2026-09-30", 8), "2025-12-31": ("2026-09-30", 11)}
GEO = {"HKB": "HK", "SGB": "SG", "MYB": "MY", "UKRB": "UK", "UKNB": "UK", "GHC": "CC"}


def _r(*parts):
    """Deterministic number in [-1, 1) from the parts."""
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(h[:4], "big") / 2 ** 31 - 1


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


def _ratios(tm1):
    """Revenue, cost and ECL ratios of TM1 prior year to Actual, Jan-Oct, for one market (or the group)."""
    def tot(ver, pick):
        return sum(sum(v) for l, v in tm1[ver].items() if pick(l, sum(tm1["Actual"][l])))
    rev = lambda l, a: l != "ECL" and a > 0
    cost = lambda l, a: l != "ECL" and a < 0
    ecl = lambda l, a: l == "ECL"
    out = []
    for pick, lo, hi in ((rev, .8, 1.15), (cost, .85, 1.12), (ecl, .5, 1.8)):
        a, p = tot("Actual", pick), tot("PY", pick)
        out.append(_clip(p / a, lo, hi) if abs(a) > 1e-6 else 1.0)
    return out


def _subtotals(m, i):
    """Recompute the income statement subtotals of one month from its component lines."""
    g = lambda c: m[c][0][i]
    def put(c, v):
        m.setdefault(c, [[0.0] * 12, [0.0] * 12])[0][i] = v
    put("IS_NII", g("IS_INT_INC") + g("IS_INT_EXP"))
    put("IS_FEE", g("IS_FEE_INC") + g("IS_FEE_EXP"))
    put("IS_INS", g("IS_INS_REV") + g("IS_INS_EXP"))
    put("IS_TOI", sum(g(c) for c in ("IS_NII", "IS_FEE", "IS_FVTPL", "IS_INS", "IS_OOI")))
    put("IS_NOI", g("IS_TOI") + g("IS_ECL"))
    put("IS_OPEX", sum(g(c) for c in IS_COST))
    put("IS_OP", g("IS_NOI") + g("IS_OPEX"))
    put("IS_PBT", g("IS_OP") + g("IS_ASSOC"))


def _align_markets(ipy, markets, group):
    """Make the 2025 market (operating segment) income statements add up to the 2025 Group, line by line.

    Entities and markets are generated separately, so their small random variations differ. Each component
    line of each month is scaled across the markets to the Group total (or, where scaling is unsafe, the
    difference goes to the largest market); subtotals, tax and profit are then recomputed for every market.
    """
    mk = [k for k in markets if k in ipy]
    gk = [k for k in group if k in ipy]
    if not mk or not gk:
        return

    def fit(c, i):
        G = sum(ipy[k]["is"].get(c, [[0.0] * 12])[0][i] for k in gk)
        vals = {k: ipy[k]["is"].setdefault(c, [[0.0] * 12, [0.0] * 12])[0][i] for k in mk}
        M = sum(vals.values())
        if abs(M) > 1e-6 and 0.5 < G / M < 2:
            for k in mk:
                ipy[k]["is"][c][0][i] = vals[k] * G / M
        elif abs(G - M) > 1e-9:
            big = max(mk, key=lambda k: abs(vals[k]))
            ipy[big]["is"][c][0][i] = vals[big] + G - M

    for i in range(12):
        for c in IS_INC + IS_COST + ["IS_ECL"]:
            fit(c, i)
        for k in mk:
            _subtotals(ipy[k]["is"], i)
        for c in ("IS_TAX", "IS_PAT_NCI"):
            fit(c, i)
        for k in mk:
            m = ipy[k]["is"]
            m["IS_PAT"][0][i] = m["IS_PBT"][0][i] + m["IS_TAX"][0][i]
            m["IS_PAT_OWN"][0][i] = m["IS_PAT"][0][i] - m["IS_PAT_NCI"][0][i]
    for k in mk:
        for c, (mon, _) in ipy[k]["is"].items():
            run, ytd = 0.0, []
            for x in mon:
                run += x
                ytd.append(round(run, 3))
            ipy[k]["is"][c] = [[round(x, 3) for x in mon], ytd]


def build(out):
    tm1 = out["tm1"]
    grp = {"Actual": {}, "PY": {}}
    for mk, vs in tm1.items():
        for ver in ("Actual", "PY"):
            for l, a in vs[ver].items():
                g = grp[ver].setdefault(l, [0.0] * 10)
                for i, x in enumerate(a):
                    g[i] += x
    R = {mk: _ratios(vs) for mk, vs in tm1.items()}
    R["_G"] = _ratios(grp)
    IP = out["ifrsPrimary"]
    ipy, fpy = {}, {}
    for key, st in IP.items():
        elim = key.startswith("E_")
        fr, fc, fe = R.get(GEO.get(key, key), R["_G"])
        # ---- income statement, 12 months of 2025 ----
        per = {}
        def base(c, i):
            a = st["is"].get(c, [[0.0] * 10])[0]
            return a[i] if i < 10 else sum(a[7:10]) / 3
        for i in range(12):
            for c in IS_INC + IS_COST + ["IS_ECL"]:
                if elim:
                    f = fr
                else:
                    f = fe if c == "IS_ECL" else fc if c in IS_COST else fr
                    f *= 1 + .03 * _r(key, c, i) + (.015 * _r(key, c) if c != "IS_ECL" else .1 * _r(key, c))
                per.setdefault(c, [0.0] * 12)[i] = base(c, i) * f
        L = lambda c, i: per[c][i]
        S = lambda name, cs: per.setdefault(name, [0.0] * 12)
        for i in range(12):
            per.setdefault("IS_NII", [0.0] * 12)[i] = L("IS_INT_INC", i) + L("IS_INT_EXP", i)
            per.setdefault("IS_FEE", [0.0] * 12)[i] = L("IS_FEE_INC", i) + L("IS_FEE_EXP", i)
            per.setdefault("IS_INS", [0.0] * 12)[i] = L("IS_INS_REV", i) + L("IS_INS_EXP", i)
            per.setdefault("IS_TOI", [0.0] * 12)[i] = sum(L(c, i) for c in ("IS_NII", "IS_FEE", "IS_FVTPL", "IS_INS", "IS_OOI"))
            per.setdefault("IS_NOI", [0.0] * 12)[i] = L("IS_TOI", i) + L("IS_ECL", i)
            per.setdefault("IS_OPEX", [0.0] * 12)[i] = sum(L(c, i) for c in IS_COST)
            per.setdefault("IS_OP", [0.0] * 12)[i] = L("IS_NOI", i) + L("IS_OPEX", i)
            per.setdefault("IS_PBT", [0.0] * 12)[i] = L("IS_OP", i) + L("IS_ASSOC", i)
        y = lambda c: sum(st["is"].get(c, [[0.0] * 10, [0.0] * 10])[1][9:10])
        pbt26, tax26, pat26, nci26 = y("IS_PBT"), y("IS_TAX"), y("IS_PAT"), y("IS_PAT_NCI")
        rate = _clip(tax26 / pbt26, -.4, 0) if abs(pbt26) > 1 else -.18
        nci = _clip(nci26 / pat26, 0, .5) if abs(pat26) > 1 else 0.0
        for i in range(12):
            if elim:
                tx = base("IS_TAX", i) * fr
            else:
                tx = per["IS_PBT"][i] * rate
            per.setdefault("IS_TAX", [0.0] * 12)[i] = tx
            per.setdefault("IS_PAT", [0.0] * 12)[i] = per["IS_PBT"][i] + tx
            per.setdefault("IS_PAT_NCI", [0.0] * 12)[i] = per["IS_PAT"][i] * nci
            per.setdefault("IS_PAT_OWN", [0.0] * 12)[i] = per["IS_PAT"][i] - per["IS_PAT_NCI"][i]
        isy = {}
        for c, a in per.items():
            run, ytd = 0.0, []
            for x in a:
                run += x
                ytd.append(run)
            isy[c] = [[round(x, 3) for x in a], [round(x, 3) for x in ytd]]
        # ---- balance sheet, month ends 2025 ----
        b26 = st["bs"]
        J = lambda c: b26.get(c, [0.0] * 10)[0]
        bs = {c: [0.0] * 12 for c in b26}
        if elim:
            for c in b26:
                bs[c] = [round(J(c), 2)] * 12
        else:
            ta0, ta9 = b26["BS_TA"][0], b26["BS_TA"][9]
            g = _clip((ta9 / ta0) ** (1 / 9) - 1, -.01, .015) if ta0 > 1 else 0.0
            pat_own_jan26 = st["is"].get("IS_PAT_OWN", [[0.0] * 10])[0][0]
            re_dec = J("BS_RE") - pat_own_jan26
            for i in range(12):
                sm = (1 + g) ** (i - 12) * (1 + .003 * _r(key, "ta", i))
                back = (11 - i) / 11
                mix = lambda c: 1 + back * .05 * _r(key, c, "mix") + .004 * _r(key, c, i)
                for c in ("BS_CAP", "BS_SHP", "BS_NCI"):
                    bs[c][i] = J(c)
                bs["BS_OTHR"][i] = J("BS_OTHR") * (1 + back * .03 * _r(key, "othr"))
                bs["BS_RE"][i] = re_dec - sum(per["IS_PAT_OWN"][i + 1:12])
                bs["BS_TSE"][i] = sum(bs[c][i] for c in ("BS_CAP", "BS_SHP", "BS_OTHR", "BS_RE"))
                bs["BS_TE"][i] = bs["BS_TSE"][i] + bs["BS_NCI"][i]
                ta = ta0 * sm
                for c in ASSETS:
                    if c != "BS_LOANC":
                        bs[c][i] = J(c) * sm * mix(c)
                bs["BS_LOANC"][i] = ta - sum(bs[c][i] for c in ASSETS if c != "BS_LOANC")
                bs["BS_TA"][i] = ta
                tl = ta - bs["BS_TE"][i]
                tl0 = J("BS_TL")
                for c in LIABS:
                    if c != "BS_CUSTAC":
                        bs[c][i] = J(c) * (tl / tl0 if abs(tl0) > 1 else 1) * mix(c)
                bs["BS_CUSTAC"][i] = tl - sum(bs[c][i] for c in LIABS if c != "BS_CUSTAC")
                bs["BS_TL"][i] = tl
                bs["BS_TLE"][i] = tl + bs["BS_TE"][i]
            bs = {c: [round(x, 2) for x in a] for c, a in bs.items()}
        ipy[key] = {"is": isy, "bs": bs}
        # ---- FINREP factors per 2025 quarter end ----
        if key in out["finrep"]:
            fpy[key] = {}
            for ref, (bref, mi) in PY_REFS.items():
                bm = int(bref[5:7]) - 1
                ta26, ta25 = b26.get("BS_TA", [0] * 10)[bm], bs.get("BS_TA", [0] * 12)[mi]
                kb = ta25 / ta26 if abs(ta26) > 1 and not elim else 1.0
                p26 = st["is"].get("IS_PAT_OWN", [[0] * 10, [0] * 10])[1][bm]
                p25 = isy["IS_PAT_OWN"][1][mi]
                kp = p25 / p26 if not elim and abs(p26) > 1 and 0.2 < p25 / p26 < 4 else fr * (mi + 1) / (bm + 1)
                fpy[key][ref] = [bref, round(kb, 6), round(kp, 6)]
    lv = next((x for x in out.get("org", {}).get("levels", []) if x["id"] == "GROUP"), None)
    group = lv["of"] + [lv["elim"]] if lv else list(GEO) + ["E_GRP"]
    _align_markets(ipy, list(out["tm1"]), group)
    out["ifrsPY"] = ipy
    out["finrepPY"] = fpy
    return out


if __name__ == "__main__":
    P = Path(__file__).resolve().parent / "data.json"
    d = json.loads(P.read_text())
    build(d)
    P.write_text(json.dumps(d, separators=(",", ":"), ensure_ascii=False))
    print("data.json", P.stat().st_size, "bytes; prior year for", len(d["ifrsPY"]), "keys")
