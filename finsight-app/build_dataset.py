"""Build the FinSight synthetic dataset pack: one Excel workbook and a zip of CSVs, with a README and data dictionary.

It holds the same data the FinSight app runs on (data.json, the pilot data with its planted faults), laid out as flat
tables, plus the full Fusion journal lines and the IFRS to FINREP lineage. Everything is synthetic.

Run after export_data.py:  python3 build_dataset.py   (writes ./dataset)
"""
import ast
import csv
import io
import json
import sys
import zipfile
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "dataset"
sys.path.insert(0, str(ROOT / "finsight-mcp"))
import finsight_data as F  # noqa: E402  (lineage and entity helpers; reads the same data.json)

D = json.loads((HERE / "data.json").read_text(encoding="utf-8"))
M = D["months"]
ENT = {e["id"]: e for e in D["org"]["entities"]}
LEV = {l["id"]: l for l in D["org"]["levels"]}
ELIM = {l["elim"]: l for l in D["org"]["levels"]}
SEG_OF = {m: s["id"] for s in D["segments"] for m in s["m"]}
QE = sorted(D["finrep"]["HKB"])


def key_info(k):
    """Reporting unit key -> (unit type, name)."""
    if k in ENT:
        return "Legal entity", ENT[k]["n"]
    if k in ELIM:
        return "Consolidation elimination", f"Eliminations · {ELIM[k]['n']}"
    return "Market (management view)", D["unitNames"].get(k, k)


def mvoi_map():
    """MVOI tree and MR line map, read from the MCP server source so the two stay the same."""
    tree = mp = None
    for node in ast.parse((ROOT / "finsight-mcp" / "server.py").read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id == "MVOI_TREE":
                tree = ast.literal_eval(node.value)
            elif node.targets[0].id == "MVOI_MAP":
                mp = ast.literal_eval(node.value)
    leaf = {}
    for l1, kids in tree:
        for l2, sub in kids:
            if isinstance(sub, list):
                for code, name in sub:
                    leaf[code] = (l1, l2, name)
            else:
                leaf[l2] = (l1, sub, sub)
    return leaf, mp


# ---------------------------------------------------------------------------------------------------------------------
# Tables: (sheet, description, [(column, meaning)], rows)
# ---------------------------------------------------------------------------------------------------------------------
T = []


def table(sheet, desc, cols, rows):
    T.append((sheet, desc, cols, rows))


table("Segments", "Operating segments and the markets in each. Management reporting (TM1, HMI, BFA) rolls markets up to segments and Group.",
      [("segment_id", "Operating segment code"), ("segment", "Segment name"), ("segment_full_name", "Full name"), ("market", "Market (reporting unit) code"), ("market_name", "Market name")],
      [[s["id"], s["n"], s["full"], m, D["unitNames"].get(m, m)] for s in D["segments"] for m in s["m"]])

table("Legal_entities", "Legal entities for external reporting (IFRS, FINREP). Entities marked live have data in the pilot.",
      [("entity_id", "Legal entity code"), ("entity", "Name"), ("geography", "Country or Group"), ("regulator", "Local regulator"),
       ("regulatory_reporting", "Regulatory reporting basis"), ("businesses_booked", "Businesses booked in the entity"), ("live_in_pilot", "Has data in the pilot")],
      [[e["id"], e["n"], e["geo"], e["reg"], e["fw"], ", ".join(e.get("biz", [])), "Yes" if e.get("live") else "No"] for e in D["org"]["entities"]])

table("Consolidation_levels", "Consolidation levels: the entities added together and the elimination unit that removes intragroup balances.",
      [("level_id", "Level code"), ("level", "Name"), ("entities", "Entities consolidated"), ("elimination_unit", "Unit holding the eliminations")],
      [[l["id"], l["n"], ", ".join(l["of"]), l["elim"]] for l in D["org"]["levels"]])

table("Booking", "Where each operating segment's market is booked (management view to legal entity).",
      [("segment", "Operating segment code"), ("market", "Market code"), ("lines", "MR lines booked"), ("entity_id", "Legal entity")],
      [list(b[:4]) for b in D["org"]["booking"]])

table("Intragroup", "Intragroup transactions: real in each entity's own accounts and eliminated on consolidation. Income is monthly, $m.",
      [("id", "Transaction id"), ("description", "Description"), ("kind", "loan or recharge"), ("from_entity", "Lending or charging entity"), ("to_entity", "Borrowing or charged entity"),
       ("balance_usd_m", "Loan balance, $m"), ("monthly_income_usd_m", "Monthly interest or fee, $m"), ("eliminated_at", "Elimination units"), ("ifrs_lines", "IFRS lines affected")],
      [[x["id"], x["n"], x["kind"], x["from"], x["to"], x.get("bal") or "", x["income"][0], ", ".join(x["lv"]), ", ".join(x["lines"])] for x in D["org"]["ic"]])

table("TM1_lines", "TM1 MR lines (management P&L lines).",
      [("mr_line", "MR line code"), ("mr_line_name", "Name")], [[k, v] for k, v in D["tm1Names"].items()])

rows = []
for k, vs in D["tm1"].items():
    for ver, lines in vs.items():
        for line, vals in lines.items():
            if not any(vals):
                continue
            for i, v in enumerate(vals):
                rows.append([SEG_OF.get(k, ""), k, D["unitNames"].get(k, k), ver, M[i], line, D["tm1Names"].get(line, line), v])
table("TM1_MR", "TM1 management P&L by market, version, month and MR line. Periodic (month) amounts in $m; revenue positive, costs negative.",
      [("segment", "Operating segment"), ("market", "Market code"), ("market_name", "Market"), ("version", "Actual, Target (the plan), Forecast (the latest outlook) or PY (prior year)"), ("period", "Month, YYYY-MM"),
       ("mr_line", "MR line code"), ("mr_line_name", "MR line"), ("amount_usd_m", "Amount for the month, $m")], rows)

leaf, mp = mvoi_map()
table("MVOI_mapping", "Management view of operating income: each TM1 revenue line mapped to a business line (the app's default mapping).",
      [("mr_line", "TM1 MR line"), ("mr_line_name", "Name"), ("mvoi_code", "MVOI leaf code"), ("mvoi_line", "MVOI line"), ("business_group", "MVOI level 2"), ("business", "MVOI level 1")],
      [[l, D["tm1Names"].get(l, l), c, leaf[c][2], leaf[c][1], leaf[c][0]] for l, c in mp.items()])

table("MICA", "The mi_mica account dimension below the TM1 MR lines. C = consolidated element, N = leaf. Leaves map to one MR line (with a share), an IFRS line and Fusion accounts.",
      [("element", "MICA code"), ("description", "Description"), ("type", "C or N"), ("parent", "Parent element"), ("mr_line", "TM1 MR line (leaves)"), ("share_of_mr_line", "Share of the MR line (leaves)"),
       ("ifrs_line", "IFRS line (leaves)"), ("fusion_accounts", "Fusion natural accounts (leaves)")],
      [list(e) for e in D["mica"]["els"]])

# Fusion: full journal lines for the pilot markets
jl = []
with (ROOT / "finsight-agents" / "data" / "faulted" / "fusion_cost_detail.csv").open(encoding="utf-8") as f:
    for r in csv.DictReader(f):
        jl.append([r["journal_id"], int(r["line"]), r["accounting_date"], r["period"], r["market"], r["legal_entity"], r["cost_centre"], r["cost_centre_name"], r["account"], r["account_name"],
                   r["cost_category"], r["supplier"], r["journal_source"], r["description"], r["currency"], float(r["amount_local"]), round(float(r["amount_usd"]) / 1e6, 6),
                   r["mr_line"], r["ifrs_line"], r["finrep_line"], r["notable_item"]])
table("Fusion_journals", "Fusion general ledger journal lines for Hong Kong, Singapore and the UK (pilot markets). Costs are debits (positive). Notable items are flagged.",
      [("journal_id", "Journal id"), ("line", "Line number"), ("accounting_date", "Accounting date"), ("period", "Month"), ("market", "Market"), ("ledger_entity", "Ledger entity code"),
       ("cost_centre", "Cost centre"), ("cost_centre_name", "Cost centre name"), ("account", "Natural account"), ("account_name", "Account name"), ("cost_category", "Cost category"),
       ("supplier", "Supplier (invented)"), ("journal_source", "Source system or journal type"), ("description", "Line description"), ("currency", "Local currency"),
       ("amount_local", "Amount in local currency"), ("amount_usd_m", "Amount, $m"), ("mr_line", "TM1 MR line it maps to"), ("ifrs_line", "IFRS line it maps to"),
       ("finrep_line", "FINREP line it maps to"), ("notable_item", "Notable item code, if any")], jl)

table("Fusion_cost_cells", "Fusion costs by market, cost centre and account, by month ($m, debits positive). Covers every market, including those without journal detail.",
      [("market", "Market"), ("cost_centre", "Cost centre"), ("cost_centre_name", "Name"), ("account", "Natural account"), ("account_name", "Account name"), ("cost_category", "Cost category"),
       ("mr_line", "TM1 MR line"), ("period", "Month"), ("amount_usd_m", "Amount, $m")],
      [[c["mk"], c["cc"], c["ccn"], c["acct"], c["an"], c["cat"], c["mr"], M[i], v] for c in D["cells"] for i, v in enumerate(c["m"]) if v])

table("Product_master", "Products used by HMI (Hong Kong) and BFA (Singapore, UK).",
      [("product", "Product code"), ("product_name", "Name"), ("product_group", "Group")], [[k, v[0], v[1]] for k, v in D["productNames"].items()])
rows = []
for mk, prods in D["products"].items():
    for p, lines in prods.items():
        for line, vs in lines.items():
            for ver, vals in vs.items():
                for i, v in enumerate(vals):
                    if v:
                        rows.append([D["productSource"][mk], mk, p, D["productNames"][p][0], line, D["tm1Names"].get(line, line), ver, M[i], v])
table("Product_PL", "Product P&L from HMI and BFA, by market, product, MR line, version and month ($m). Products add up to TM1 by MR line.",
      [("source", "HMI or BFA"), ("market", "Market"), ("product", "Product code"), ("product_name", "Product"), ("mr_line", "MR line"), ("mr_line_name", "MR line name"),
       ("version", "Actual or Target"), ("period", "Month"), ("amount_usd_m", "Amount, $m")], rows)

rows = [[k, D["unitNames"].get(k, k), c, D["ifrsNames"].get(c, c), M[i], v] for k, lines in D["ifrs"].items() for c, vals in lines.items() for i, v in enumerate(vals)]
table("IFRS_summary", "Saracen IFRS summary lines by market and month (periodic $m; loans and customer accounts are month-end balances in $bn).",
      [("market", "Market"), ("market_name", "Market name"), ("line", "IFRS summary line code"), ("line_name", "Line"), ("period", "Month"), ("amount", "Amount")], rows)

IS_N = {x[0]: x for x in D["ifrsPrimaryMeta"]["is"]}
BS_N = {x[0]: x for x in D["ifrsPrimaryMeta"]["bs"]}
rows, rows2 = [], []
for k, st in D["ifrsPrimary"].items():
    ut, un = key_info(k)
    for o, (c, n, lvl, _) in enumerate(D["ifrsPrimaryMeta"]["is"], 1):
        mon, ytd = st["is"].get(c, [[0.0] * 10, [0.0] * 10])
        for i in range(10):
            rows.append([ut, k, un, M[i], o, c, n, lvl, mon[i], ytd[i]])
    for o, (c, n, lvl, sec) in enumerate(D["ifrsPrimaryMeta"]["bs"], 1):
        bal = st["bs"].get(c, [0.0] * 10)
        for i in range(10):
            rows2.append([ut, k, un, M[i], o, c, n, sec, lvl, bal[i]])
    py = D.get("ifrsPY", {}).get(k)
    if py:
        for o, (c, n, lvl, _) in enumerate(D["ifrsPrimaryMeta"]["is"], 1):
            mon, ytd = py["is"].get(c, [[0.0] * 12, [0.0] * 12])
            for i in range(12):
                rows.append([ut, k, un, f"2025-{i + 1:02d}", o, c, n, lvl, mon[i], ytd[i]])
        for o, (c, n, lvl, sec) in enumerate(D["ifrsPrimaryMeta"]["bs"], 1):
            bal = py["bs"].get(c, [0.0] * 12)
            for i in range(12):
                rows2.append([ut, k, un, f"2025-{i + 1:02d}", o, c, n, sec, lvl, bal[i]])
rows.sort(key=lambda r: (r[1], r[3], r[4])); rows2.sort(key=lambda r: (r[1], r[3], r[4]))
table("IFRS_income_statement", "Saracen IFRS consolidated income statement by reporting unit and month, January 2025 to October 2026: the month and year to date, $m. 2025 is the mock prior year. Consolidation levels = their entities + their elimination unit.",
      [("unit_type", "Legal entity, consolidation elimination or market"), ("unit", "Unit code"), ("unit_name", "Unit"), ("period", "Month"), ("line_order", "Order"), ("line_code", "Line code"),
       ("line_name", "Line"), ("line_level", "0 line, 1 component, 2 subtotal"), ("month_usd_m", "Month, $m"), ("ytd_usd_m", "Year to date, $m")], rows)
table("IFRS_balance_sheet", "Saracen IFRS consolidated balance sheet by reporting unit at each month end, January 2025 to October 2026, $m. 2025 is the mock prior year; December 2025 is the 2026 opening position.",
      [("unit_type", "Legal entity, consolidation elimination or market"), ("unit", "Unit code"), ("unit_name", "Unit"), ("period", "Month end"), ("line_order", "Order"), ("line_code", "Line code"),
       ("line_name", "Line"), ("section", "asset, liability or equity"), ("line_level", "0 line, 2 total"), ("balance_usd_m", "Balance, $m")], rows2)

rows = []
for k, refs in D["finrep"].items():
    ut, un = key_info(k)
    for ref, tpls in refs.items():
        for t, cells in tpls.items():
            Mt = D["finrepMeta"][t]
            for ri, ci, a in cells:
                rows.append([ut, k, un, ref, t, Mt["name"], Mt["rows"][ri][0], Mt["rows"][ri][1], Mt["cols"][ci][0], Mt["cols"][ci][1], a])
    for ref, (bref, kb, kp) in D.get("finrepPY", {}).get(k, {}).items():
        for t, cells in refs[bref].items():
            Mt, f = D["finrepMeta"][t], kp if t == "F 02.00" else kb
            for ri, ci, a in cells:
                rows.append([ut, k, un, ref, t, Mt["name"], Mt["rows"][ri][0], Mt["rows"][ri][1], Mt["cols"][ci][0], Mt["cols"][ci][1], round(a * f, 2)])
rows.sort(key=lambda r: (r[1], r[3], r[4]))
table("FINREP", "Saracen FINREP cells by reporting unit and quarter end, March 2025 to September 2026: one row per template, row and column, $m. 2025 quarter ends are the mock prior year. F 02.00 is year to date; F 12.01 quarter to date. Row references marked 'to confirm' are illustrative.",
      [("unit_type", "Legal entity, consolidation elimination or market"), ("unit", "Unit code"), ("unit_name", "Unit"), ("reference_date", "Quarter end"), ("template", "Template"),
       ("template_name", "Template name"), ("row_ref", "Row reference"), ("row", "Row label"), ("column_ref", "Column reference"), ("column", "Column label"), ("amount_usd_m", "Amount, $m")], rows)

rows = []
for e in list(LEV) + [k for k, x in ENT.items() if x.get("live")]:
    _, of, el = F.entity_members(e)
    for ref in QE:
        L = F.lineage(of + el, ref)
        for st in ("bs", "is"):
            for x in L[st]:
                cells = " ".join(f"{'- ' if c['sign'] < 0 else ('+ ' if j else '')}{c['template']} {c['row_ref'] or c['row']} [{c['column']}]" for j, c in enumerate(x["cells"])) or "no FINREP cell"
                rows.append([e, F.entity_name(e), ref, "Balance sheet" if st == "bs" else "Income statement (YTD)", x["line"], cells,
                             round(x["ifrs"], 4), round(x["finrep"], 4), round(x["scope"], 4), round(x["unexplained"], 4), x["status"]])
table("IFRS_FINREP_lineage", "Each IFRS line traced to the FINREP cells it is built from, by entity or level and quarter end. Scope = the insurance subsidiary (consolidated in IFRS, an investment in FINREP).",
      [("entity", "Entity or level"), ("entity_name", "Name"), ("reference_date", "Quarter end"), ("statement", "Statement"), ("ifrs_line", "IFRS line"), ("finrep_cells", "FINREP cells (template, row, [column])"),
       ("ifrs_usd_m", "IFRS, $m"), ("finrep_usd_m", "FINREP, $m"), ("scope_usd_m", "Scope difference, $m"), ("unexplained_usd_m", "Unexplained, $m"), ("status", "tie, scope or break")], rows)

table("Checks_IFRS", "IFRS statement checks by unit and month: subtotals, balancing, agreement with the IFRS lines and, at quarter ends, with FINREP.",
      [("unit", "Unit"), ("period", "Month"), ("statement", "Statement"), ("rule", "Rule"), ("difference_usd_m", "Difference, $m"), ("status", "pass or break")],
      [[x["market"], x["period"], x["statement"], x["rule"], x["difference_usd_m"], x["status"]] for x in D["ifrsChecks"]])
table("Checks_FINREP", "FINREP validation rules by unit and quarter end.",
      [("unit", "Unit"), ("reference_date", "Quarter end"), ("template", "Template"), ("rule", "Rule"), ("difference_usd_m", "Difference, $m"), ("status", "pass or break")],
      [[x["market"], x["reference_date"], x["template"], x["rule"], x["difference_usd_m"], x["status"]] for x in D["finrepChecks"]])
table("Notable_items", "Notable items: in Saracen and Fusion, excluded from TM1 (which reports ex notables).",
      [("market", "Market"), ("period", "Month"), ("item", "Item"), ("amount_usd_m", "Amount, $m"), ("ifrs_line", "IFRS line")],
      [[x["market"], x["period"], x["item"], x["usd_m"], x["ifrs_line"]] for x in D["notables"]])

key = json.loads((ROOT / "finsight-agents" / "data" / "answer_key.json").read_text(encoding="utf-8"))
FDESC = {"duplicate_journal": "A journal posted twice", "miscoded_cost_centre": "A cost booked to the wrong cost centre", "unreversed_accrual": "An accrual that was never reversed",
         "outsize_journal": "An unusually large journal", "largest_driver": "The journal behind the largest cost movement", "recharge_spike": "A spike in intragroup recharges",
         "mapping": "Insurance income mapped to fees in Saracen IFRS", "unexplained": "An ECL charge in Saracen with no TM1 equivalent", "statement_break": "Other liabilities overstated by $25m; the balance sheet no longer adds up",
         "validation_break": "A FINREP cell changed so a cross-template rule fails", "unallocated": "Product P&L does not add up to TM1"}
table("Planted_faults", "Deliberate errors added to the data to test the agents. Everything else ties; these are the breaks FinSight should find.",
      [("fault_id", "Fault id"), ("agent", "Agent expected to find it"), ("type", "Fault type"), ("what", "What was changed"), ("market", "Market"), ("period", "Month or quarter end"), ("detail", "Detail")],
      [[x["id"], x["agent"], x["type"], FDESC.get(x["type"], ""), x["market"], x.get("period") or x.get("reference_date") or x.get("to_period", ""),
        "; ".join(f"{k}={v}" for k, v in x.items() if k not in ("id", "agent", "type", "market", "period", "reference_date"))] for x in key["faults"]])
rows = []
for ag, fs in D["findings"].items():
    for x in fs:
        rows.append([ag, x.get("market", ""), x.get("period", ""), x.get("type", ""), x.get("reference", "") or x.get("line", "") or x.get("journal_id", ""), x.get("amount_usd_m", ""), x.get("explanation", ""), x.get("action", "")])
table("Agent_findings", "What the FinSight agents found on this data (offline run), with the action taken.",
      [("agent", "Agent"), ("market", "Market"), ("period", "Month or quarter end"), ("type", "Finding type"), ("reference", "Line, rule or journal"), ("amount_usd_m", "Amount, $m"),
       ("explanation", "Explanation"), ("action", "Action")], rows)

README = [
    ("FinSight synthetic dataset", "h"),
    ("Made-up finance data for a bank's management and external reporting, built to show how TM1, Fusion, Saracen (IFRS and FINREP), HMI and BFA connect. No real bank, customer, employee or supplier data is used; every name, code and amount is invented.", ""),
    ("", ""),
    ("Scope", "h"),
    ("January to October 2026, USD $m. Five operating segments (Global IWPB, Global CIB, UK, Hong Kong, Corporate Centre) and eight markets for management reporting; six live legal entities and three consolidation levels for external reporting. FINREP at Q1 to Q3 2026 quarter ends.", ""),
    ("", ""),
    ("How it was built", "h"),
    ("1. A sample TM1 cube (Actual, Target, prior year by market and MR line) is the anchor.", ""),
    ("2. Fusion journals are built so that operating expenses, excluding notable items, equal TM1 operating expenses.", ""),
    ("3. Saracen IFRS lines are mapped from the TM1 MR lines with fixed rules, plus notable items. The income statement splits them into gross components and adds tax at an illustrative rate.", ""),
    ("4. The FINREP balance sheet is built from TM1 loans and deposits with fixed ratios (sector mix, IFRS 9 stages, non-performing share, coverage, days past due). F 02.00 is the IFRS P&L in regulatory format.", ""),
    ("5. The IFRS balance sheet is the FINREP one plus the insurance subsidiary consolidated line by line, so equity and profit agree and total assets differ by scope.", ""),
    ("6. HMI and BFA split each TM1 line across 11 products; products add up to TM1.", ""),
    ("7. Markets are booked into legal entities, with intragroup loans and recharges eliminated at each consolidation level.", ""),
    ("8. A fixed seed makes every rebuild identical. A few faults are then planted on purpose (sheet Planted_faults); they are the only breaks.", ""),
    ("9. A mock 2025 prior year is added for the IFRS statements and FINREP, for comparatives. The income statement follows the TM1 prior-year version against Actual by market; balance sheets grow into the January 2026 position, with retained earnings rolling with 2025 profit; FINREP 2025 is each 2026 return scaled to the 2025 IFRS balance sheet and profit, so it balances but ties to IFRS only approximately. 2025 has no planted faults.", ""),
    ("10. A mock TM1 Forecast version is added: the latest outlook for each month, close to Actual (about 2% on income, 1.5% on costs, 12% on credit losses), unlike Target, which is the plan set at the start of the year.", ""),
    ("", ""),
    ("How the sources tie", "h"),
    ("Fusion opex ex notables = TM1 opex · TM1 PBT ex notables + notable items = IFRS PBT · IFRS opex = Fusion opex incl. notables · FINREP PBT = IFRS PBT · FINREP loans = IFRS loans · IFRS equity = FINREP equity · products = TM1 · MICA total = TM1 PBT · segments add up to Group.", ""),
    ("", ""),
    ("Conventions", "h"),
    ("TM1 and Saracen show income positive and costs negative; Fusion shows costs as positive debits. Consolidation levels are the sum of their entities plus their elimination unit. FINREP row references marked 'to confirm' are illustrative. In practice FINREP scope follows each regulator's reporting perimeter.", ""),
    ("", ""),
]


def write():
    OUT.mkdir(exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "README"
    head = PatternFill("solid", fgColor="1F1F1F")
    for text, kind in README:
        ws.append([text])
        c = ws.cell(ws.max_row, 1)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if kind == "h":
            c.font = Font(bold=True, size=13)
    ws.append(["The sheet list with row counts is on the Contents sheet; every column is described on Data_dictionary."])
    ws.column_dimensions["A"].width = 130
    ct = wb.create_sheet("Contents")
    ct.append(["Sheet", "Rows", "What it holds"])
    for c in ct[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = head
    for sheet, desc, cols, rows in T:
        ct.append([sheet, len(rows), desc])
    for col, w in (("A", 26), ("B", 10), ("C", 130)):
        ct.column_dimensions[col].width = w
    for row in ct.iter_rows(min_row=2):
        row[1].number_format = "#,##0"
        row[2].alignment = Alignment(wrap_text=True, vertical="top")
    ct.freeze_panes = "A2"
    dd = wb.create_sheet("Data_dictionary")
    dd.append(["Sheet", "Column", "Meaning"])
    for sheet, desc, cols, rows in T:
        for c, m in cols:
            dd.append([sheet, c, m])
    for sheet, desc, cols, rows in [("Data_dictionary", "", [("Sheet", ""), ("Column", ""), ("Meaning", "")], None)] + T:
        s = dd if rows is None else wb.create_sheet(sheet[:31])
        if rows is not None:
            s.append([c for c, _ in cols])
            for r in rows:
                s.append(r)
        for c in s[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = head
        s.freeze_panes = "A2"
        s.auto_filter.ref = s.dimensions
        for i, (c, _) in enumerate(cols, 1):
            L = get_column_letter(i)
            sample = [len(str(x[i - 1])) for x in (rows or [])[:200] if i - 1 < len(x)] if rows else [40]
            s.column_dimensions[L].width = max(10, min(60, max([len(c) + 2] + sample) + 2))
            if rows and c.endswith(("usd_m", "amount")):
                for cell in s[L][1:]:
                    cell.number_format = "#,##0.0000"
    wb.save(OUT / "FinSight_synthetic_dataset.xlsx")

    z = zipfile.ZipFile(OUT / "FinSight_synthetic_dataset_csv.zip", "w", zipfile.ZIP_DEFLATED)
    for sheet, desc, cols, rows in T:
        b = io.StringIO()
        w = csv.writer(b)
        w.writerow([c for c, _ in cols])
        w.writerows(rows)
        z.writestr(f"{sheet.lower()}.csv", b.getvalue())
    b = io.StringIO()
    w = csv.writer(b)
    w.writerow(["sheet", "column", "meaning"])
    for sheet, desc, cols, rows in T:
        for c, m in cols:
            w.writerow([sheet.lower(), c, m])
    z.writestr("data_dictionary.csv", b.getvalue())
    md = "\n\n".join(("## " + t) if k == "h" else t for t, k in README if t) + "\n\n" + "\n".join(f"- `{s.lower()}.csv` ({len(r):,} rows): {d}" for s, d, c, r in T) + "\n"
    z.writestr("README.md", md.replace("## FinSight synthetic dataset", "# FinSight synthetic dataset", 1))
    z.close()
    (OUT / "README.md").write_text(md.replace("## FinSight synthetic dataset", "# FinSight synthetic dataset", 1), encoding="utf-8")
    total = sum(len(r) for _, _, _, r in T)
    print(f"{len(T)} tables, {total:,} rows ->", ", ".join(f"{p.name} {p.stat().st_size // 1024} KB" for p in sorted(OUT.glob("FinSight_*"))))


if __name__ == "__main__":
    write()
