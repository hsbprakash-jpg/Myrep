"""Synthetic IFRS primary statements for one entity: income statement and balance sheet (statement of financial position).

Presentation follows IAS 1 as banks commonly apply it, with IFRS 9 measurement categories and IFRS 17 insurance lines.
  * The income statement splits the Saracen IFRS summary lines (net interest income, fees, insurance, ECL, costs)
    into their gross components and adds tax, so its subtotals equal those lines exactly.
  * The balance sheet is the accounting consolidation. It starts from the FINREP F 01 balance sheet (prudential
    consolidation) and consolidates the insurance subsidiary: its investment is replaced by the insurer's assets and
    insurance contract liabilities. Equity is the same in both; total assets differ by the insurer's gross-up.
"""

import finrep_templates as FT

INSURER_ASSETS = .13      # insurer's total assets / customer deposits (illustrative)

IS_LINES = [  # code, name, level (0 = line, 1 = component, 2 = subtotal / total)
    ("IS_INT_INC", "Interest income", 1), ("IS_INT_EXP", "Interest expense", 1), ("IS_NII", "Net interest income", 2),
    ("IS_FEE_INC", "Fee income", 1), ("IS_FEE_EXP", "Fee expense", 1), ("IS_FEE", "Net fee income", 2),
    ("IS_FVTPL", "Net income from financial instruments measured at fair value through profit or loss", 0),
    ("IS_INS_REV", "Insurance revenue", 1), ("IS_INS_EXP", "Insurance service expense", 1), ("IS_INS", "Insurance service result", 2),
    ("IS_OOI", "Other operating income", 0),
    ("IS_TOI", "Total operating income", 2),
    ("IS_ECL", "Change in expected credit losses and other credit impairment charges", 0),
    ("IS_NOI", "Net operating income", 2),
    ("IS_STAFF", "Employee compensation and benefits", 1), ("IS_GA", "General and administrative expenses", 1),
    ("IS_DEP", "Depreciation and impairment of property, plant and equipment and right-of-use assets", 1),
    ("IS_AMORT", "Amortisation and impairment of intangible assets", 1), ("IS_OTHX", "Other operating expenses", 1),
    ("IS_OPEX", "Total operating expenses", 2),
    ("IS_OP", "Operating profit", 2),
    ("IS_ASSOC", "Share of profit in associates and joint ventures", 0),
    ("IS_PBT", "Profit before tax", 2),
    ("IS_TAX", "Tax expense", 0),
    ("IS_PAT", "Profit for the period", 2),
    ("IS_PAT_OWN", "Attributable to owners of the parent", 1), ("IS_PAT_NCI", "Attributable to non-controlling interests", 1),
]
BS_LINES = [
    ("BS_CASH", "Cash and balances at central banks", 0, "asset"),
    ("BS_TRADA", "Trading assets", 0, "asset"),
    ("BS_FVTPLA", "Financial assets designated and otherwise mandatorily measured at fair value through profit or loss", 0, "asset"),
    ("BS_DERA", "Derivatives", 0, "asset"),
    ("BS_LOANB", "Loans and advances to banks", 0, "asset"),
    ("BS_LOANC", "Loans and advances to customers", 0, "asset"),
    ("BS_FININV", "Financial investments", 0, "asset"),
    ("BS_INTANG", "Goodwill and intangible assets", 0, "asset"),
    ("BS_PPE", "Property, plant and equipment", 0, "asset"),
    ("BS_TAXA", "Current and deferred tax assets", 0, "asset"),
    ("BS_OTHA", "Prepayments, accrued income and other assets", 0, "asset"),
    ("BS_TA", "Total assets", 2, "asset"),
    ("BS_DEPB", "Deposits by banks", 0, "liability"),
    ("BS_CUSTAC", "Customer accounts", 0, "liability"),
    ("BS_TRADL", "Trading liabilities", 0, "liability"),
    ("BS_FVL", "Financial liabilities designated at fair value", 0, "liability"),
    ("BS_DERL", "Derivatives", 0, "liability"),
    ("BS_DEBT", "Debt securities in issue", 0, "liability"),
    ("BS_INSL", "Insurance contract liabilities", 0, "liability"),
    ("BS_TAXL", "Current and deferred tax liabilities", 0, "liability"),
    ("BS_PROV", "Provisions", 0, "liability"),
    ("BS_OTHL", "Accruals, deferred income and other liabilities", 0, "liability"),
    ("BS_TL", "Total liabilities", 2, "liability"),
    ("BS_CAP", "Called up share capital", 0, "equity"),
    ("BS_SHP", "Share premium", 0, "equity"),
    ("BS_OTHR", "Other reserves", 0, "equity"),
    ("BS_RE", "Retained earnings", 0, "equity"),
    ("BS_TSE", "Total shareholders' equity", 2, "equity"),
    ("BS_NCI", "Non-controlling interests", 0, "equity"),
    ("BS_TE", "Total equity", 2, "equity"),
    ("BS_TLE", "Total liabilities and equity", 2, "equity"),
]


def income_statement(v, tax_rate):
    """v: Saracen IFRS summary lines for a period (IFRS_NII ... IFRS_PBT). Returns {code: amount}."""
    s = {"IS_INT_INC": v["IFRS_NII"] * 1.85, "IS_INT_EXP": -v["IFRS_NII"] * .85, "IS_NII": v["IFRS_NII"],
         "IS_FEE_INC": v["IFRS_FEE"] * 1.15, "IS_FEE_EXP": -v["IFRS_FEE"] * .15, "IS_FEE": v["IFRS_FEE"],
         "IS_FVTPL": v["IFRS_FVTPL"],
         "IS_INS_REV": v["IFRS_INS"] * 3.0, "IS_INS_EXP": -v["IFRS_INS"] * 2.0, "IS_INS": v["IFRS_INS"],
         "IS_OOI": v["IFRS_OOI"], "IS_TOI": v["IFRS_TOI"], "IS_ECL": v["IFRS_ECL"]}
    s["IS_NOI"] = s["IS_TOI"] + s["IS_ECL"]
    s.update(IS_STAFF=v["IFRS_STAFF"], IS_GA=v["IFRS_GA"], IS_DEP=v["IFRS_DA"] * .7, IS_AMORT=v["IFRS_DA"] * .3, IS_OTHX=v["IFRS_OTHX"])
    s["IS_OPEX"] = v["IFRS_OPEX"]
    s["IS_OP"] = s["IS_NOI"] + s["IS_OPEX"]
    s["IS_ASSOC"] = 0.0
    s["IS_PBT"] = s["IS_OP"] + s["IS_ASSOC"]
    s["IS_TAX"] = -s["IS_PBT"] * tax_rate
    s["IS_PAT"] = s["IS_PBT"] + s["IS_TAX"]
    s["IS_PAT_OWN"], s["IS_PAT_NCI"] = s["IS_PAT"], 0.0
    return s


def balance_sheet(mk, net_loans, deps, y_ytd, quarter):
    """Month-end statement of financial position ($m), built from the FINREP disclosures for the same inputs."""
    rows, _ = FT.disclosures(mk, net_loans, deps, y_ytd, None, quarter)
    f = {(t, r, c): x for t, _, r, _, c, x in rows}
    F1 = lambda t, r: f[(t, r, "Carrying amount")]
    ci_net = sum(f[("F 04.04.1", "Loans and advances · Credit institutions", f"Gross carrying amount · {st}")]
                 - f[("F 04.04.1", "Loans and advances · Credit institutions", f"Accumulated impairment · {st}")] for st in ("Stage 1", "Stage 2", "Stage 3"))
    cash = "Cash, cash balances at central banks and other demand deposits"
    ins_assets = deps * INSURER_ASSETS
    inv_sub = F1("F 01.01", "Investments in subsidiaries, joint ventures and associates")
    dep_banks = f[("F 08.01", "Deposits · Credit institutions", "Amortised cost")]
    deposits = F1("F 01.02", "Financial liabilities measured at amortised cost · Deposits")
    b = {"BS_CASH": F1("F 01.01", f"{cash} · Cash on hand") + F1("F 01.01", f"{cash} · Cash balances at central banks"),
         "BS_TRADA": F1("F 01.01", "Financial assets held for trading"),
         "BS_FVTPLA": F1("F 01.01", "Non-trading financial assets mandatorily at fair value through profit or loss") + ins_assets * .75,
         "BS_DERA": F1("F 01.01", "Derivatives – Hedge accounting"),
         "BS_LOANB": ci_net + F1("F 01.01", f"{cash} · Other demand deposits"),
         "BS_LOANC": F1("F 01.01", "Financial assets at amortised cost · Loans and advances") - ci_net,
         "BS_FININV": F1("F 01.01", "Financial assets at fair value through other comprehensive income")
                      + F1("F 01.01", "Financial assets at amortised cost · Debt securities") + ins_assets * .25,
         "BS_INTANG": F1("F 01.01", "Intangible assets"), "BS_PPE": F1("F 01.01", "Tangible assets"),
         "BS_TAXA": F1("F 01.01", "Tax assets"), "BS_OTHA": F1("F 01.01", "Other assets")}
    b["BS_TA"] = sum(b.values())
    b.update(BS_DEPB=dep_banks, BS_CUSTAC=deposits - dep_banks, BS_TRADL=F1("F 01.02", "Financial liabilities held for trading"),
             BS_FVL=F1("F 01.02", "Financial liabilities designated at fair value through profit or loss"),
             BS_DERL=F1("F 01.02", "Derivatives – Hedge accounting"),
             BS_DEBT=F1("F 01.02", "Financial liabilities measured at amortised cost · Debt securities issued"),
             BS_INSL=ins_assets - inv_sub, BS_TAXL=F1("F 01.02", "Tax liabilities"), BS_PROV=F1("F 01.02", "Provisions"),
             BS_OTHL=F1("F 01.02", "Financial liabilities measured at amortised cost · Other financial liabilities") + F1("F 01.02", "Other liabilities"))
    b["BS_TL"] = sum(b[k] for k in ("BS_DEPB", "BS_CUSTAC", "BS_TRADL", "BS_FVL", "BS_DERL", "BS_DEBT", "BS_INSL", "BS_TAXL", "BS_PROV", "BS_OTHL"))
    b.update(BS_CAP=F1("F 01.03", "Capital"), BS_SHP=F1("F 01.03", "Share premium"),
             BS_OTHR=F1("F 01.03", "Accumulated other comprehensive income") + F1("F 01.03", "Other reserves"),
             BS_RE=F1("F 01.03", "Retained earnings") + F1("F 01.03", "Profit or loss attributable to owners of the parent"))
    b["BS_TSE"] = b["BS_CAP"] + b["BS_SHP"] + b["BS_OTHR"] + b["BS_RE"]
    b["BS_NCI"] = 0.0
    b["BS_TE"] = b["BS_TSE"] + b["BS_NCI"]
    b["BS_TLE"] = b["BS_TL"] + b["BS_TE"]
    return b
