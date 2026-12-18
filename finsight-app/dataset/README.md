# FinSight synthetic dataset

Made-up finance data for a bank's management and external reporting, built to show how TM1, Fusion, Saracen (IFRS and FINREP), HMI and BFA connect. No real bank, customer, employee or supplier data is used; every name, code and amount is invented.

## Scope

January to October 2026, USD $m. Five operating segments (Global IWPB, Global CIB, UK, Hong Kong, Corporate Centre) and eight markets for management reporting; six live legal entities and three consolidation levels for external reporting. FINREP at Q1 to Q3 2026 quarter ends.

## How it was built

1. A sample TM1 cube (Actual, Target, prior year by market and MR line) is the anchor.

2. Fusion journals are built so that operating expenses, excluding notable items, equal TM1 operating expenses.

3. Saracen IFRS lines are mapped from the TM1 MR lines with fixed rules, plus notable items. The income statement splits them into gross components and adds tax at an illustrative rate.

4. The FINREP balance sheet is built from TM1 loans and deposits with fixed ratios (sector mix, IFRS 9 stages, non-performing share, coverage, days past due). F 02.00 is the IFRS P&L in regulatory format.

5. The IFRS balance sheet is the FINREP one plus the insurance subsidiary consolidated line by line, so equity and profit agree and total assets differ by scope.

6. HMI and BFA split each TM1 line across 11 products; products add up to TM1.

7. Markets are booked into legal entities, with intragroup loans and recharges eliminated at each consolidation level.

8. A fixed seed makes every rebuild identical. A few faults are then planted on purpose (sheet Planted_faults); they are the only breaks.

9. A mock 2025 prior year is added for the IFRS statements and FINREP, for comparatives. The income statement follows the TM1 prior-year version against Actual by market; balance sheets grow into the January 2026 position, with retained earnings rolling with 2025 profit; FINREP 2025 is each 2026 return scaled to the 2025 IFRS balance sheet and profit, so it balances but ties to IFRS only approximately. 2025 has no planted faults.

10. A mock TM1 Forecast version is added: the latest outlook for each month, close to Actual (about 2% on income, 1.5% on costs, 12% on credit losses), unlike Target, which is the plan set at the start of the year.

## How the sources tie

Fusion opex ex notables = TM1 opex · TM1 PBT ex notables + notable items = IFRS PBT · IFRS opex = Fusion opex incl. notables · FINREP PBT = IFRS PBT · FINREP loans = IFRS loans · IFRS equity = FINREP equity · products = TM1 · MICA total = TM1 PBT · segments add up to Group.

## Conventions

TM1 and Saracen show income positive and costs negative; Fusion shows costs as positive debits. Consolidation levels are the sum of their entities plus their elimination unit. FINREP row references marked 'to confirm' are illustrative. In practice FINREP scope follows each regulator's reporting perimeter.

- `segments.csv` (8 rows): Operating segments and the markets in each. Management reporting (TM1, HMI, BFA) rolls markets up to segments and Group.
- `legal_entities.csv` (7 rows): Legal entities for external reporting (IFRS, FINREP). Entities marked live have data in the pilot.
- `consolidation_levels.csv` (3 rows): Consolidation levels: the entities added together and the elimination unit that removes intragroup balances.
- `booking.csv` (10 rows): Where each operating segment's market is booked (management view to legal entity).
- `intragroup.csv` (4 rows): Intragroup transactions: real in each entity's own accounts and eliminated on consolidation. Income is monthly, $m.
- `tm1_lines.csv` (15 rows): TM1 MR lines (management P&L lines).
- `tm1_mr.csv` (2,760 rows): TM1 management P&L by market, version, month and MR line. Periodic (month) amounts in $m; revenue positive, costs negative.
- `mvoi_mapping.csv` (11 rows): Management view of operating income: each TM1 revenue line mapped to a business line (the app's default mapping).
- `mica.csv` (61 rows): The mi_mica account dimension below the TM1 MR lines. C = consolidated element, N = leaf. Leaves map to one MR line (with a share), an IFRS line and Fusion accounts.
- `fusion_journals.csv` (5,727 rows): Fusion general ledger journal lines for Hong Kong, Singapore and the UK (pilot markets). Costs are debits (positive). Notable items are flagged.
- `fusion_cost_cells.csv` (3,073 rows): Fusion costs by market, cost centre and account, by month ($m, debits positive). Covers every market, including those without journal detail.
- `product_master.csv` (11 rows): Products used by HMI (Hong Kong) and BFA (Singapore, UK).
- `product_pl.csv` (3,240 rows): Product P&L from HMI and BFA, by market, product, MR line, version and month ($m). Products add up to TM1 by MR line.
- `ifrs_summary.csv` (1,200 rows): Saracen IFRS summary lines by market and month (periodic $m; loans and customer accounts are month-end balances in $bn).
- `ifrs_income_statement.csv` (10,098 rows): Saracen IFRS consolidated income statement by reporting unit and month, January 2025 to October 2026: the month and year to date, $m. 2025 is the mock prior year. Consolidation levels = their entities + their elimination unit.
- `ifrs_balance_sheet.csv` (11,594 rows): Saracen IFRS consolidated balance sheet by reporting unit at each month end, January 2025 to October 2026, $m. 2025 is the mock prior year; December 2025 is the 2026 opening position.
- `finrep.csv` (60,893 rows): Saracen FINREP cells by reporting unit and quarter end, March 2025 to September 2026: one row per template, row and column, $m. 2025 quarter ends are the mock prior year. F 02.00 is year to date; F 12.01 quarter to date. Row references marked 'to confirm' are illustrative.
- `ifrs_finrep_lineage.csv` (1,269 rows): Each IFRS line traced to the FINREP cells it is built from, by entity or level and quarter end. Scope = the insurance subsidiary (consolidated in IFRS, an investment in FINREP).
- `checks_ifrs.csv` (1,161 rows): IFRS statement checks by unit and month: subtotals, balancing, agreement with the IFRS lines and, at quarter ends, with FINREP.
- `checks_finrep.csv` (972 rows): FINREP validation rules by unit and quarter end.
- `notable_items.csv` (3 rows): Notable items: in Saracen and Fusion, excluded from TM1 (which reports ex notables).
- `planted_faults.csv` (12 rows): Deliberate errors added to the data to test the agents. Everything else ties; these are the breaks FinSight should find.
- `agent_findings.csv` (15 rows): What the FinSight agents found on this data (offline run), with the action taken.
