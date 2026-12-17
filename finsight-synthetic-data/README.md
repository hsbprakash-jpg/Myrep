# FinSight synthetic data: Saracen and Fusion

Made-up data for building and demoing FinSight's Saracen and Fusion connections.
It is generated from the same **sample TM1 cube** the FinSight prototype uses
(IWPB Hong Kong, Singapore and UK, January to October 2026, USD), so all three
sources reconcile to each other.

Run `python3 generate.py` to rebuild everything in `output/` (fixed seed, so the
output is the same every time).

## What's in `output/`

| File | Source | Rows | What it holds |
|---|---|---|---|
| `tm1_reference.csv` | TM1 | 990 | The sample cube by month, market and MR line, for Actual, Target and PY |
| `saracen_ifrs.csv` | Saracen · IFRS scenario | 450 | IFRS income statement lines by entity and month (periodic and YTD), plus loans and customer accounts |
| `saracen_finrep.csv` | Saracen · FINREP scenario | 4,167 | The main EBA FINREP disclosures, by entity at Q1–Q3 2026 quarter ends, one row per cell (template, row, column): F 01.01–01.03 balance sheet; F 04.04.1 amortised cost by counterparty sector and IFRS 9 stage; F 05.01 loans by product and sector; F 08.01 deposits by sector and product; F 12.01 allowance movements by stage; F 18.00 performing and non-performing exposures; F 19.00 forborne exposures; F 02.00 profit or loss (YTD). Built in `finrep_templates.py` |
| `saracen_ifrs_primary.csv` | Saracen · IFRS scenario | 1,740 | The IFRS primary statements by entity and month: consolidated income statement (27 lines, month and YTD, from interest income down to profit attributable to owners and non-controlling interests) and consolidated balance sheet at month end (31 lines: assets, liabilities, equity). Built in `ifrs_statements.py` |
| `fusion_cost_detail.csv` | Fusion | 5,719 | Journal lines: legal entity, cost centre, natural account, cost category, supplier, journal source, local and USD amounts, and the MR, IFRS and FINREP line each maps to |
| `reconciliation.csv` | All | 117 | The tie-out checks below, all tied |
| `finsight_synthetic_data.xlsx` | All | | The same five tables as sheets, plus a README sheet |

## How the sources tie

| Check | Rule |
|---|---|
| Cost detail to MR | Fusion operating expenses, excluding notable items = TM1 Operating expenses (and by MR line: Direct cost ex VP, Variable pay, Indirect costs) |
| External to ledger | Saracen IFRS Total operating expenses = Fusion operating expenses including notable items |
| MR to external | TM1 PBT ex notables + notable items = Saracen IFRS Profit before tax |
| FINREP to IFRS | Saracen FINREP profit before tax (YTD) = Saracen IFRS profit before tax (YTD) |
| FINREP to IFRS (loans) | FINREP F 01.01 loans and advances (net) = Saracen IFRS loans and advances to customers, at each quarter end |
| IFRS to FINREP (equity) | IFRS balance sheet total equity = FINREP F 01.03 total equity, at each quarter end |

## IFRS primary statements

`ifrs_statements.py` builds the income statement from the Saracen IFRS summary lines (gross interest and fees,
insurance revenue and service expense, expense lines, tax at an illustrative rate per entity) and the balance sheet
from the FINREP balance sheet plus the insurance subsidiary. IFRS consolidates the insurer line by line, so total
assets are larger than in FINREP (prudential scope, where the insurer is an investment); equity and profit are the
same in both. The statements pass 387 checks in `../finsight-agents/tools.py` (`ifrs_statement_checks`): subtotals,
the balance sheet balances, the income statement agrees with the Saracen IFRS lines, and at quarter ends loans,
equity and profit agree with FINREP.

### Mapping MR to IFRS (synthetic rules)

- Net interest income = MR Banking NII less 3%, which IFRS presents as trading income (FVTPL).
- Net fee income = Retail Banking fees + Wealth Investment Distribution + Wealth Private Bank.
- Insurance service result = Wealth Insurance.
- Operating expenses are built up from Fusion accounts: 61xxx staff → Employee compensation and benefits;
  62xxx–68xxx → General and administrative; 69xxx → Depreciation and amortisation.
- FINREP shows the same figures in regulatory presentation: gross interest and fee income and expense,
  staff and other administrative expenses, depreciation, provisions (notable items) and impairment (ECL).

### Notable items

These are in Saracen and Fusion but not in TM1, which reports "ex notables":

| Market | Month | Item | $m |
|---|---|---|---|
| SG | Mar 2026 | Gain on disposal of branch property | +6.0 |
| UK | Jun 2026 | Customer redress provision | −12.0 |
| HK | Sep 2026 | Restructuring costs | −8.5 |

## Conventions and assumptions

- Fusion amounts are debits (costs positive). TM1 and Saracen show costs as negatives.
- USD is the reporting currency. Fusion local amounts use fixed synthetic rates
  (HKD 7.80, SGD 1.34, GBP 0.79 per USD).
- Entities (`LE_HK01`, `LE_SG01`, `LE_UK01`), cost centres and suppliers are invented.
- Balances move evenly from the PY value at December 2025 to the Actual value at October 2026.
- FINREP row references are left as `[EBA row reference to confirm]`. FINREP is produced for all three
  entities here for illustration; in practice its scope follows the regulator's reporting perimeter.
- No real customer, employee or supplier data is used.


## HMI and BFA product P&L

`python3 generate_products.py` (after `generate.py`) splits every TM1 MR line across 11 products and writes
`hmi_product_pl.csv` (Hong Kong), `bfa_product_pl.csv` (Singapore and UK) and `product_master.csv`, plus three sheets
in the workbook. Actual and Target, January to October 2026; products sum to TM1 exactly (660 of 660 checks).
Which markets each system covers is an assumption: change `SOURCE_FOR_MARKET` if it differs.

## FINREP templates

Template codes and titles follow the EBA FINREP framework (Annex III of the ITS on supervisory reporting). Row and
column codes confirmed from public EBA sources are shown plainly; the rest carry "(to confirm)" until Regulatory
Reporting checks them against the current taxonomy. The data passes all 36 FINREP validation rules in
`../finsight-agents/tools.py` (balance sheet balances; F 04.04.1, F 05.01, F 18.00, F 12.01 and F 01.01 agree on
loans, stages and impairment; F 07.01 past-due amounts tie to the F 18.00 days-past-due buckets; F 08.01 agrees with F 01.02; net loans and PBT tie to Saracen IFRS). Ratios and their
quarterly drift are illustrative, set in `PARAMS` and `TREND`.

## MICA account dimension

`mica.py` builds a synthetic `mi_mica` dimension: the management chart of accounts below the TM1 MR lines. It has 61
elements: 42 leaves (type N) under 19 consolidations (type C), six levels from profit before tax. Codes are MB plus 11
digits (a class digit and five two-digit levels, for example MB1 01 02 02 01 03), so a parent can also be read from a
code. Each leaf carries Description, MR_Line, IFRS_Line and, for costs, Fusion_Accts attributes. The pilot holds no
MICA-level actuals, so each leaf takes a fixed share of its MR line: the leaves of every MR line add up to it, and the
MICA total equals TM1 profit before tax. `output/mi_mica_export.csv` is the dimension in the TM1 export layout
(ELEMENTS, EDGES, ATTRIBUTES, ATTR_VALUES rows); `../finsight-app/export_data.py` writes it.
