"""Synthetic MICA account dimension (mi_mica) for the FinSight pilot.

MICA is the management chart of accounts that sits below the TM1 MR lines. Codes follow the pattern MB + 11 digits:
one class digit, then five two-digit levels (MB1 01 07 01 09 00), so a code's parent can also be read from the code.
Consolidated elements are type C, leaves type N. Every leaf carries attributes:

  Description   readable name
  MR_Line       the TM1 MR line it rolls up to (exactly one)
  IFRS_Line     the Saracen IFRS line it reports in
  Fusion_Accts  for cost leaves, the Fusion GL accounts behind it

The pilot has no MICA-level actuals, so each leaf holds a fixed share of its MR line: the leaves of an MR line add up to it
exactly, and the MICA total equals TM1 profit before tax. Shares and names are illustrative.

write_export() writes the dimension in the TM1 dimension-export layout (ELEMENTS, EDGES, ATTRIBUTES, ATTR_VALUES rows).
"""
import csv
from pathlib import Path

DIM = "mi_mica"
# (name, children) for consolidations; (name, MR line, share, IFRS line, Fusion accounts) for leaves
TREE = ("Profit before tax", [
    ("Total operating income", [
        ("Net interest income", [
            ("Retail banking net interest income", [
                ("Mortgages net interest income", "NII_RETAIL", .34, "IFRS_NII", ""),
                ("Credit cards net interest income", "NII_RETAIL", .16, "IFRS_NII", ""),
                ("Personal loans net interest income", "NII_RETAIL", .10, "IFRS_NII", ""),
                ("Deposit margin · current and savings accounts", "NII_RETAIL", .28, "IFRS_NII", ""),
                ("Deposit margin · term deposits", "NII_RETAIL", .12, "IFRS_NII", "")]),
            ("Private banking net interest income", [
                ("Private bank lending net interest income", "NII_PB", .55, "IFRS_NII", ""),
                ("Private bank deposit net interest income", "NII_PB", .45, "IFRS_NII", "")]),
            ("Balance sheet management net interest income", "NII_OTH", 1.0, "IFRS_NII", ""),
            ("Corporate and institutional net interest income", [
                ("Corporate lending net interest income", "CIB_NII", .45, "IFRS_NII", ""),
                ("Transaction banking deposits net interest income", "CIB_NII", .40, "IFRS_NII", ""),
                ("Trade finance net interest income", "CIB_NII", .15, "IFRS_NII", "")]),
            ("Central treasury net interest income", "CC_TRS", .68, "IFRS_NII", "")]),
        ("Net fee income", [
            ("Retail banking fees", [
                ("Account and card fees", "FEE_RETAIL", .60, "IFRS_FEE", ""),
                ("Lending fees", "FEE_RETAIL", .40, "IFRS_FEE", "")]),
            ("Wealth fees", [
                ("Investment distribution", [
                    ("Funds distribution", "WLT_INV", .55, "IFRS_FEE", ""),
                    ("Structured products", "WLT_INV", .25, "IFRS_FEE", ""),
                    ("Brokerage", "WLT_INV", .20, "IFRS_FEE", "")]),
                ("Private banking fees", [
                    ("Advisory and discretionary mandates", "WLT_PB", .70, "IFRS_FEE", ""),
                    ("Custody fees", "WLT_PB", .30, "IFRS_FEE", "")])]),
            ("Corporate and institutional fees", [
                ("Global payments", "CIB_FEE", .45, "IFRS_FEE", ""),
                ("Trade services", "CIB_FEE", .25, "IFRS_FEE", ""),
                ("Advisory and capital markets", "CIB_FEE", .30, "IFRS_FEE", "")])]),
        ("Insurance service result", [
            ("Life insurance service result", "WLT_INS", .85, "IFRS_INS", ""),
            ("Investment return on insurance assets", "WLT_INS", .15, "IFRS_INS", "")]),
        ("Trading and other income", [
            ("Markets and securities services", [
                ("Fixed income, currencies and commodities", "CIB_MKT", .55, "IFRS_FVTPL", ""),
                ("Equities", "CIB_MKT", .20, "IFRS_FVTPL", ""),
                ("Securities services", "CIB_MKT", .25, "IFRS_FVTPL", "")]),
            ("Central treasury trading income", "CC_TRS", .24, "IFRS_FVTPL", ""),
            ("Other operating income", "CC_TRS", .08, "IFRS_OOI", "")])]),
    ("Expected credit losses", [
        ("Expected credit losses · Stage 1 and 2", "ECL", .35, "IFRS_ECL", ""),
        ("Expected credit losses · Stage 3", "ECL", .65, "IFRS_ECL", "")]),
    ("Operating expenses", [
        ("Direct costs", [
            ("Staff costs", "OPX_DC", .55, "IFRS_STAFF", "61010 61020 61030 61040 61050"),
            ("Premises", "OPX_DC", .15, "IFRS_GA", "62010 62020 62030"),
            ("Marketing", "OPX_DC", .08, "IFRS_GA", "65010 65020"),
            ("Professional fees", "OPX_DC", .12, "IFRS_GA", "64010 64020 64030"),
            ("Technology", "OPX_DC", .05, "IFRS_GA", "63010 63020 63030"),
            ("Travel, telecoms and other", "OPX_DC", .05, "IFRS_GA", "66010 67010 67020")]),
        ("Variable pay", "OPX_VP", 1.0, "IFRS_STAFF", "61100"),
        ("Indirect costs", [
            ("Technology recharges", "OPX_IC", .45, "IFRS_GA", "68010"),
            ("Operations recharges", "OPX_IC", .25, "IFRS_GA", "68020"),
            ("Group functions recharges", "OPX_IC", .15, "IFRS_GA", "68030"),
            ("Depreciation and amortisation", "OPX_IC", .15, "IFRS_DA", "69010 69020")])])])


def build():
    """[code, name, type, parent, MR line, share, IFRS line, Fusion accounts], depth first. Codes: MB + class 1 + five 2-digit levels."""
    out = []

    def walk(node, parent, path):
        code = "MB1" + "".join(f"{x:02d}" for x in (path + [0] * 5)[:5])
        if isinstance(node[1], list):
            out.append([code, node[0], "C", parent, "", 0.0, "", ""])
            for i, ch in enumerate(node[1], 1):
                walk(ch, code, path + [i])
        else:
            name, mr, share, ifrs, fus = node
            out.append([code, name, "N", parent, mr, share, ifrs, fus])

    walk(TREE, "", [])
    # every MR line's leaves add up to the whole line
    tot = {}
    for e in out:
        if e[2] == "N":
            tot[e[4]] = tot.get(e[4], 0) + e[5]
    assert all(abs(v - 1) < 1e-9 for v in tot.values()), tot
    assert len({e[0] for e in out}) == len(out)
    return out


ATTRS = [("Description", "S"), ("MR_Line", "S"), ("IFRS_Line", "S"), ("Fusion_Accts", "S")]
COLS = ["dimension", "row_type", "element_name", "element_child", "attribute_name", "element_index", "object_type", "attribute_value", "weight"]


def write_export(path):
    """The dimension in the TM1 export layout: ELEMENTS, EDGES (parent, child, weight), ATTRIBUTES and ATTR_VALUES rows."""
    els = build()
    rows = [[DIM, "ELEMENTS", e[0], "", "", i, e[2], "", ""] for i, e in enumerate(els, 1)]
    rows += [[DIM, "EDGES", e[3], e[0], "", "", "", "", 1] for e in els if e[3]]
    rows += [[DIM, "ATTRIBUTES", "", "", a, "", t, "", ""] for a, t in ATTRS]
    for e in els:
        for a, v in (("Description", e[1]), ("MR_Line", e[4]), ("IFRS_Line", e[6]), ("Fusion_Accts", e[7])):
            if v:
                rows.append([DIM, "ATTR_VALUES", e[0], "", a, "", "", v, ""])
    with Path(path).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        w.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    n = write_export(Path(__file__).resolve().parent / "output" / "mi_mica_export.csv")
    els = build()
    print(f"mi_mica: {len(els)} elements ({sum(e[2] == 'N' for e in els)} leaves), {n} export rows")
