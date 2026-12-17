"""Synthetic FINREP (IFRS) disclosures for one entity at one quarter end.

The main FINREP templates for a retail and wealth bank: the balance sheet and its asset quality.
Template codes and titles follow the EBA FINREP framework (Annex III of the ITS on supervisory reporting).

  F 01.01  Balance sheet statement: assets
  F 01.02  Balance sheet statement: liabilities
  F 01.03  Balance sheet statement: equity
  F 02.00  Statement of profit or loss                                   (YTD; built in generate.py)
  F 04.04.1 Financial assets at amortised cost by instrument and counterparty sector, by IFRS 9 stage
  F 05.01  Loans and advances other than held for trading by product (by counterparty sector)
  F 07.01  Financial assets subject to impairment that are past due, by stage and days past due
  F 08.01  Financial liabilities by product and counterparty sector (deposits)
  F 12.01  Movements in allowances for credit losses, by stage
  F 18.00  Performing and non-performing exposures
  F 19.00  Forborne exposures

Row and column codes: CONFIRMED_REFS lists the codes checked against public EBA sources. Every other code is
from the published template layout as we understand it and is marked "to confirm" until Regulatory Reporting
checks it against the current taxonomy. Ratios are illustrative and set in PARAMS.
"""

TEMPLATES = {
    "F 01.01": "Balance sheet statement: assets",
    "F 01.02": "Balance sheet statement: liabilities",
    "F 01.03": "Balance sheet statement: equity",
    "F 02.00": "Statement of profit or loss",
    "F 04.04.1": "Financial assets at amortised cost by instrument, counterparty sector and stage",
    "F 05.01": "Loans and advances other than held for trading by product",
    "F 07.01": "Financial assets subject to impairment that are past due",
    "F 08.01": "Financial liabilities by product and counterparty sector",
    "F 12.01": "Movements in allowances for credit losses",
    "F 18.00": "Performing and non-performing exposures",
    "F 19.00": "Forborne exposures",
}
# (template, "r" or "c", code) checked against public EBA sources (risk dashboard cell references, Q&A, FCA copy of Annex III)
CONFIRMED_REFS = {("F 01.01", "r", "010"), ("F 01.01", "r", "050"), ("F 01.03", "r", "310"),
                  ("F 04.04.1", "c", "015"), ("F 04.04.1", "c", "030"), ("F 04.04.1", "c", "040"),
                  ("F 04.04.1", "c", "050"), ("F 04.04.1", "c", "060"), ("F 04.04.1", "c", "070"),
                  ("F 18.00", "c", "060"), ("F 18.00", "c", "140")}

PARAMS = {  # households: non-performing share, Stage 2 share; tax rate
    "HK": {"npe": .010, "s2": .060, "tax": .165},
    "SG": {"npe": .011, "s2": .070, "tax": .17},
    "UK": {"npe": .015, "s2": .085, "tax": .25},
}
# Quarter-on-quarter drift in non-performing and Stage 2 shares (illustrative)
TREND = {"HK": {"npe": .02, "s2": -.03}, "SG": {"npe": .04, "s2": .02}, "UK": {"npe": .06, "s2": .05}}
SECTORS = ["Central banks", "General governments", "Credit institutions", "Other financial corporations",
           "Non-financial corporations", "Households"]
LOAN_SHARE = {"Central banks": 0, "General governments": .01, "Credit institutions": .03, "Other financial corporations": .03,
              "Non-financial corporations": .10, "Households": .83}
NPE_X = {"Central banks": 0, "General governments": 0, "Credit institutions": 0, "Other financial corporations": .3,
         "Non-financial corporations": 2.0, "Households": 1.0}
S2_X = {"Central banks": 0, "General governments": .15, "Credit institutions": .3, "Other financial corporations": .3,
        "Non-financial corporations": 1.4, "Households": 1.0}
COV = {"s1": .0012, "s2": .025, "s3": {"Other financial corporations": .30, "Non-financial corporations": .40, "Households": .22}}
DS_SHARE = {"Central banks": .10, "General governments": .55, "Credit institutions": .20, "Other financial corporations": .10,
            "Non-financial corporations": .05, "Households": 0}
# Days past due (illustrative). Performing: share of Stage 1 / Stage 2 that is past due. Non-performing: unlikely-to-pay share
# (not past due or <= 90 days) and the split of the rest across the F 18.00 buckets over 90 days.
PD = {"s1_30": .004, "s2_30": .10, "s2_30_90": .20, "s3_30": .08, "s3_30_90": .12}
UTP = .45
NP_DPD = [("> 90 days <= 180 days", .14), ("> 180 days <= 1 year", .13), ("> 1 year <= 2 years", .11),
          ("> 2 years <= 5 years", .10), ("> 5 years <= 7 years", .04), ("> 7 years", .03)]
assert abs(UTP + sum(w for _, w in NP_DPD) - 1) < 1e-9 and PD["s3_30"] + PD["s3_30_90"] <= UTP
DPD3 = ("<= 30 days", "> 30 days <= 90 days", "> 90 days")
DEP_SHARE = {"Central banks": 0, "General governments": .02, "Credit institutions": .03, "Other financial corporations": .07,
             "Non-financial corporations": .15, "Households": .73}
DEP_PRODUCTS = ["Current accounts / overnight deposits", "Deposits with agreed maturity", "Deposits redeemable at notice",
                "Repurchase agreements"]
DEP_MIX = {"General governments": (.6, .4, 0, 0), "Credit institutions": (.3, .4, 0, .3), "Other financial corporations": (.4, .35, 0, .25),
           "Non-financial corporations": (.65, .3, .05, 0), "Households": (.5, .35, .15, 0), "Central banks": (1, 0, 0, 0)}
LOAN_PRODUCTS = [("010", "On demand [call] and short notice [current account]"), ("020", "Credit card debt"), ("030", "Trade receivables"),
                 ("040", "Finance leases"), ("050", "Reverse repurchase loans"), ("060", "Other term loans"), ("070", "Advances that are not loans")]
PRODUCT_MIX = {"Households": (.01, .06, 0, 0, 0, .93, 0), "Non-financial corporations": (.08, 0, .10, .05, 0, .77, 0),
               "Other financial corporations": (0, 0, 0, 0, .40, .60, 0), "Credit institutions": (.30, 0, 0, 0, .30, .40, 0),
               "General governments": (0, 0, 0, 0, 0, 1, 0), "Central banks": (0, 0, 0, 0, 0, 0, 0)}
MEMO = [("090", "of which: loans collateralised by immovable property", {"Households": .70, "Non-financial corporations": .35}),
        ("100", "of which: other collateralised loans", {"Households": .02, "Non-financial corporations": .15, "Other financial corporations": .40}),
        ("110", "of which: credit for consumption", {"Households": .13}),
        ("120", "of which: lending for house purchase", {"Households": .70}),
        ("130", "of which: project finance loans", {"Non-financial corporations": .05})]


def sector_quality(g, sector, p):
    """Gross loans g for one sector -> stage amounts and impairment."""
    npe, s2 = g * p["npe"] * NPE_X[sector], g * p["s2"] * S2_X[sector]
    s1 = g - npe - s2
    c3 = COV["s3"].get(sector, .3)
    return {"g": g, "s1": s1, "s2": s2, "s3": npe, "i1": s1 * COV["s1"], "i2": s2 * COV["s2"], "i3": npe * c3}


def disclosures(mk, net_loans, deps, y, prev_closing=None, quarter=0):
    """All balance sheet templates for one entity and quarter end ($m).

    net_loans: Saracen IFRS loans and advances to customers (net, $m); deps: customer deposits ($m);
    y: YTD IFRS flows to the quarter end; prev_closing: last quarter's allowance by stage (for F 12.01).
    Returns (rows, closing) with rows as (template, row_ref, row_label, col_ref, col_label, amount).
    """
    p = dict(PARAMS[mk])
    p["npe"] *= 1 + TREND[mk]["npe"] * quarter
    p["s2"] *= 1 + TREND[mk]["s2"] * quarter
    # Gross loans so that gross less allowance equals the IFRS net balance
    unit = {s: sector_quality(LOAN_SHARE[s], s, p) for s in SECTORS}
    k = sum(u["i1"] + u["i2"] + u["i3"] for u in unit.values())
    G = net_loans / (1 - k)
    L = {s: {key: v * G for key, v in unit[s].items()} for s in SECTORS}
    ds_gross = deps * .15
    DS = {s: ds_gross * DS_SHARE[s] for s in SECTORS}
    ds_imp = ds_gross * .0003
    ds_net = ds_gross - ds_imp
    rows = []

    def add(t, rr, rl, cr, cl, v):
        rows.append((t, rr, rl, cr, cl, v))

    # ---- F 01.02 liabilities and F 01.03 equity first: assets are balanced against them
    liab = [("010", "Financial liabilities held for trading", deps * .015),
            ("070", "Financial liabilities designated at fair value through profit or loss", deps * .01),
            ("120", "Financial liabilities measured at amortised cost · Deposits", deps),
            ("130", "Financial liabilities measured at amortised cost · Debt securities issued", deps * .04),
            ("140", "Financial liabilities measured at amortised cost · Other financial liabilities", deps * .025),
            ("150", "Derivatives – Hedge accounting", deps * .002),
            ("170", "Provisions", deps * .003 - y["IFRS_OTHX"]),
            ("240", "Tax liabilities", deps * .004),
            ("280", "Other liabilities", deps * .012)]
    v = dict((lbl, x) for _, lbl, x in liab)
    amc = sum(v[l] for l in v if l.startswith("Financial liabilities measured at amortised cost"))
    tl = sum(x for _, _, x in liab)
    eq = [("010", "Capital", tl * .040), ("040", "Share premium", tl * .010), ("090", "Accumulated other comprehensive income", tl * .002),
          ("190", "Retained earnings", tl * .020), ("210", "Other reserves", tl * .002),
          ("250", "Profit or loss attributable to owners of the parent", y["IFRS_PBT"] * (1 - p["tax"]))]
    te = sum(x for _, _, x in eq)
    # ---- F 01.01 assets
    cash = deps * .14
    fvoci = deps * .30
    assets = [("010", "Cash, cash balances at central banks and other demand deposits", cash),
              ("020", "Cash, cash balances at central banks and other demand deposits · Cash on hand", cash * .03),
              ("030", "Cash, cash balances at central banks and other demand deposits · Cash balances at central banks", cash * .85),
              ("040", "Cash, cash balances at central banks and other demand deposits · Other demand deposits", cash * .12),
              ("050", "Financial assets held for trading", deps * .02),
              ("096", "Non-trading financial assets mandatorily at fair value through profit or loss", deps * .005),
              ("141", "Financial assets at fair value through other comprehensive income", fvoci),
              ("142", "Financial assets at fair value through other comprehensive income · Equity instruments", fvoci * .01),
              ("143", "Financial assets at fair value through other comprehensive income · Debt securities", fvoci * .99),
              ("181", "Financial assets at amortised cost", ds_net + net_loans),
              ("182", "Financial assets at amortised cost · Debt securities", ds_net), ("183", "Financial assets at amortised cost · Loans and advances", net_loans),
              ("240", "Derivatives – Hedge accounting", deps * .003),
              ("260", "Investments in subsidiaries, joint ventures and associates", deps * .035),
              ("270", "Tangible assets", net_loans * .006), ("300", "Intangible assets", net_loans * .002),
              ("330", "Tax assets", deps * .002)]
    main = sum(x for r, l, x in assets if " · " not in l)
    other = tl + te - main
    assert other > 0, (mk, other)
    assets += [("360", "Other assets", other), ("380", "TOTAL ASSETS", tl + te)]
    for r, l, x in assets:
        add("F 01.01", r, l, "010", "Carrying amount", x)
    for r, l, x in liab[:2]:
        add("F 01.02", r, l, "010", "Carrying amount", x)
    add("F 01.02", "110", "Financial liabilities measured at amortised cost", "010", "Carrying amount", amc)
    for r, l, x in liab[2:]:
        add("F 01.02", r, l, "010", "Carrying amount", x)
    add("F 01.02", "300", "TOTAL LIABILITIES", "010", "Carrying amount", tl)
    for r, l, x in eq:
        add("F 01.03", r, l, "010", "Carrying amount", x)
    add("F 01.03", "300", "TOTAL EQUITY", "010", "Carrying amount", te)
    add("F 01.03", "310", "TOTAL EQUITY AND TOTAL LIABILITIES", "010", "Carrying amount", tl + te)

    # ---- F 04.04.1 amortised cost by instrument, sector and stage
    cols = [("015", "Gross carrying amount · Stage 1"), ("030", "Gross carrying amount · Stage 2"), ("040", "Gross carrying amount · Stage 3"),
            ("050", "Accumulated impairment · Stage 1"), ("060", "Accumulated impairment · Stage 2"), ("070", "Accumulated impairment · Stage 3")]
    keys = ["s1", "s2", "s3", "i1", "i2", "i3"]
    ds_rows = {s: {"s1": DS[s], "s2": 0, "s3": 0, "i1": DS[s] / ds_gross * ds_imp if ds_gross else 0, "i2": 0, "i3": 0} for s in SECTORS if s != "Households"}
    for label, block in (("Debt securities", ds_rows), ("Loans and advances", L)):
        tot = {k2: sum(b[k2] for b in block.values()) for k2 in keys}
        for (cr, cl), k2 in zip(cols, keys):
            add("F 04.04.1", "", label, cr, cl, tot[k2])
        for s, b in block.items():
            for (cr, cl), k2 in zip(cols, keys):
                add("F 04.04.1", "", f"{label} · {s}", cr, cl, b[k2])
    closing = {"Stage 1": sum(b["i1"] for b in L.values()) + ds_imp, "Stage 2": sum(b["i2"] for b in L.values()),
               "Stage 3": sum(b["i3"] for b in L.values())}

    # ---- F 05.01 loans by product and counterparty sector (gross carrying amount)
    for (rr, rl), i in zip(LOAN_PRODUCTS, range(7)):
        for ci, s in enumerate(SECTORS):
            add("F 05.01", rr, rl, f"{(ci + 1) * 10:03d}", s, L[s]["g"] * PRODUCT_MIX[s][i])
    for ci, s in enumerate(SECTORS):
        add("F 05.01", "080", "LOANS AND ADVANCES", f"{(ci + 1) * 10:03d}", s, L[s]["g"])
    for rr, rl, share in MEMO:
        for ci, s in enumerate(SECTORS):
            add("F 05.01", rr, rl, f"{(ci + 1) * 10:03d}", s, L[s]["g"] * share.get(s, 0))

    # ---- F 08.01 deposits by counterparty sector and product (amortised cost)
    for s in SECTORS:
        d = deps * DEP_SHARE[s]
        add("F 08.01", "", f"Deposits · {s}", "030", "Amortised cost", d)
        for prod, w in zip(DEP_PRODUCTS, DEP_MIX[s]):
            add("F 08.01", "", f"Deposits · {s} · {prod}", "030", "Amortised cost", d * w)
    add("F 08.01", "", "DEPOSITS", "030", "Amortised cost", deps)
    add("F 08.01", "", "Debt securities issued", "030", "Amortised cost", v["Financial liabilities measured at amortised cost · Debt securities issued"])
    add("F 08.01", "", "Other financial liabilities", "030", "Amortised cost", v["Financial liabilities measured at amortised cost · Other financial liabilities"])
    add("F 08.01", "", "FINANCIAL LIABILITIES AT AMORTISED COST", "030", "Amortised cost", amc)

    # ---- F 18.00 performing and non-performing exposures
    c18 = [("010", "Gross carrying amount"), ("020", "Performing"), ("", "Performing · of which past due > 30 days <= 90 days"),
           ("", "Performing · of which Stage 2"), ("060", "Non-performing"), ("", "Non-performing · unlikely to pay, not past due or <= 90 days"),
           ("", "Non-performing · past due > 90 days"), ("", "Non-performing · of which defaulted"), ("", "Non-performing · of which Stage 3"),
           ("140", "Accumulated impairment · performing"), ("", "Accumulated impairment · performing · of which Stage 2"),
           ("", "Accumulated impairment · non-performing"), ("", "Accumulated impairment · non-performing · of which Stage 3"),
           ("", "Collateral received on non-performing exposures")]
    # Days past due (DPD) buckets as laid out in F 18.00: performing in two buckets, non-performing in unlikely to pay plus six
    c18[2:3] = [("", "Performing · not past due or past due <= 30 days"), ("", "Performing · past due > 30 days <= 90 days")]
    c18[7:8] = [("", f"Non-performing · past due {b}") for b, _ in NP_DPD]
    COLL = {"Households": .75, "Non-financial corporations": .55, "Other financial corporations": .5}

    def f18(b, sector):
        npe = b["s3"]
        perf, pd30 = b["s1"] + b["s2"], b["s2"] * PD["s2_30_90"]
        return [b["g"], perf, perf - pd30, pd30, b["s2"], npe, npe * UTP] + [npe * w for _, w in NP_DPD] + [npe, npe,
                b["i1"] + b["i2"], b["i2"], b["i3"], b["i3"], npe * COLL.get(sector, .5)]

    def sub(b, share, npe_x, s2_x, sector):
        g = b["g"] * share
        npe, s2 = b["s3"] * share * npe_x, b["s2"] * share * s2_x
        q = {"g": g, "s1": g - npe - s2, "s2": s2, "s3": npe}
        q.update(i1=q["s1"] * COV["s1"], i2=s2 * COV["s2"], i3=npe * COV["s3"].get(sector, .3))
        return q

    lines = [("Loans and advances", {k2: sum(b[k2] for b in L.values()) for k2 in L["Households"]}, "Households")]
    for s in SECTORS:
        lines.append((f"Loans and advances · {s}", L[s], s))
        if s == "Non-financial corporations":
            lines.append((f"Loans and advances · {s} · of which SMEs", sub(L[s], .45, 1.2, 1.1, s), s))
            lines.append((f"Loans and advances · {s} · of which collateralised by commercial immovable property", sub(L[s], .35, .9, 1.0, s), s))
        if s == "Households":
            lines.append(("Loans and advances · Households · of which collateralised by residential immovable property", sub(L[s], .70, .6, .8, s), s))
            lines.append(("Loans and advances · Households · of which credit for consumption", sub(L[s], .13, 2.5, 1.6, s), s))
    lines.append(("Debt securities", {"g": ds_gross, "s1": ds_gross, "s2": 0, "s3": 0, "i1": ds_imp, "i2": 0, "i3": 0}, "General governments"))
    for label, b, s in lines:
        for (cr, cl), x in zip(c18, f18(b, s)):
            add("F 18.00", "", label, cr, cl, x)

    # ---- F 07.01 financial assets subject to impairment that are past due, by stage and DPD (past-due amounts only).
    # Ties: Stage 1 + Stage 2 > 30 <= 90 days = F 18.00 performing past due > 30 <= 90 days; Stage 3 > 90 days = F 18.00
    # non-performing past due > 90 days (all buckets); Stage 3 <= 90 days sits inside F 18.00 unlikely to pay.
    c07 = [(f"{(i + 1) * 10:03d}", f"{st} · {d}") for i, (st, d) in enumerate((st, d) for st in ("Stage 1", "Stage 2", "Stage 3") for d in DPD3)]

    def f07(b):
        return [b["s1"] * PD["s1_30"], 0.0, 0.0, b["s2"] * PD["s2_30"], b["s2"] * PD["s2_30_90"], 0.0,
                b["s3"] * PD["s3_30"], b["s3"] * PD["s3_30_90"], b["s3"] * (1 - UTP)]
    tot07 = [0.0] * 9
    for s in SECTORS:
        tot07 = [a + x for a, x in zip(tot07, f07(L[s]))]
    for label, vals in ([("Debt securities", [0.0] * 9), ("Loans and advances", tot07)]
                        + [(f"Loans and advances · {s}", f07(L[s])) for s in SECTORS] + [("TOTAL", tot07)]):
        for (cr, cl), x in zip(c07, vals):
            add("F 07.01", "", label, cr, cl, x)

    # ---- F 19.00 forborne exposures
    FP = {"Households": .004, "Non-financial corporations": .008, "Other financial corporations": .002}
    FN = {"Households": .35, "Non-financial corporations": .45, "Other financial corporations": .3}
    c19 = ["Gross carrying amount of exposures with forbearance measures", "Performing forborne", "Non-performing forborne",
           "Accumulated impairment on forborne exposures", "Collateral received on forborne exposures"]
    tot19 = [0.0] * 5
    per = []
    for s in SECTORS:
        pf, nf = L[s]["g"] * FP.get(s, 0), L[s]["s3"] * FN.get(s, 0)
        vals = [pf + nf, pf, nf, pf * COV["s2"] + nf * COV["s3"].get(s, .3), (pf + nf) * .6]
        per.append((s, vals))
        tot19 = [a + b for a, b in zip(tot19, vals)]
    for label, vals in [("Loans and advances", tot19)] + [(f"Loans and advances · {s}", x) for s, x in per]:
        for cl, x in zip(c19, vals):
            add("F 19.00", "", label, "", cl, x)

    # ---- F 12.01 movements in allowances, by stage (internally consistent; not tied to the P&L charge here)
    opening = prev_closing or {k2: x * .97 for k2, x in closing.items()}
    for st in ("Stage 1", "Stage 2", "Stage 3"):
        o, c = opening[st], closing[st]
        orig = c * {"Stage 1": .06, "Stage 2": .02, "Stage 3": 0}[st]
        derec = -o * {"Stage 1": .04, "Stage 2": .03, "Stage 3": .02}[st]
        wo = -o * .04 if st == "Stage 3" else 0.0
        chg = c - o - orig - derec - wo
        for rl, x in (("Opening balance", o), ("Increases due to origination and acquisition", orig),
                      ("Decreases due to derecognition", derec), ("Changes due to change in credit risk (net)", chg),
                      ("Decrease in allowance account due to write-offs", wo), ("Closing balance", c)):
            add("F 12.01", "", rl, "", st, x)
    return rows, closing
