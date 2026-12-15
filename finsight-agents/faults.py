"""Plant known faults (and decoys that must NOT be flagged) into a copy of the synthetic data.

Reads  ../finsight-synthetic-data/output   (clean data)
Writes ./data/faulted/                      (same files, with faults)  and  ./data/answer_key.json

F1 duplicate journal       UK  2026-08  consultancy invoice posted twice
F2 miscoded cost centre    SG  2026-07  cloud hosting posted to the marketing cost centre
F3 unreversed accrual      HK  2026-06  professional-fees accrual with no July reversal
F4 outsize one-off journal UK  2026-10  advertising journal about 6x normal
F5 recharge spike          SG  2026-09  group functions recharge about 40% above run-rate
F6 Saracen mapping error   HK  2026-08  part of insurance service result booked under net fee income
F7 unexplained difference  UK  2026-10  $1.2m ECL adjustment in Saracen, not in TM1
F8 FINREP validation break UK  Q2 2026  F 05.01 households' other term loans overstated by $50m: products no longer sum to the total
F10 FINREP asset quality   SG  Q3 2026  F 18.00 households' Stage 2 understated by $120m: no longer agrees with F 04.04.1
F11 IFRS balance sheet     UK  2026-09  other liabilities overstated by $25m: lines no longer add to total liabilities
F9 product feed gap        UK  2026-08  BFA is missing $0.6m of credit card interest income that TM1 has

Decoy (product): HMI HK Jul 2026 moves $0.3m of retail NII from mortgages to current accounts; the line still ties.

Decoys: correctly reversed accruals (HK, SG), and an invoice legitimately split across two cost centres (UK).
"""

import csv
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLEAN = HERE.parent / "finsight-synthetic-data" / "output"
OUT = HERE / "data" / "faulted"
KEY = HERE / "data" / "answer_key.json"


def read(name, folder=CLEAN):
    with (folder / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write(name, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def journal(base, **kw):
    r = dict(base)
    r.update({k: (f"{v:.2f}" if isinstance(v, float) else str(v)) for k, v in kw.items()})
    return r


FX = {"HK": 7.80, "SG": 1.34, "UK": 0.79}


def money(r, usd):
    r["amount_usd"] = f"{usd:.2f}"
    r["amount_local"] = f"{usd * FX[r['market']]:.2f}"
    return r


def plant_fusion(rows):
    key = []

    def find(**kw):
        return [r for r in rows if all(r[k] == v for k, v in kw.items())]

    # F1 duplicate: repost the largest UK Aug consultancy line, same supplier, amount and date, new journal id
    src = max(find(market="UK", period="2026-08", account="64010"), key=lambda r: float(r["amount_usd"]))
    dup = journal(src, journal_id="JE-UK-202608-90001", line=1)
    rows.append(dup)
    key.append({"id": "F1", "agent": "cost_anomaly", "type": "duplicate_journal", "market": "UK", "period": "2026-08",
                "journal_id": dup["journal_id"], "duplicate_of": src["journal_id"]})

    # F2 miscoded cost centre: move the largest SG Jul cloud hosting line to the marketing cost centre
    src = max(find(market="SG", period="2026-07", account="63020"), key=lambda r: float(r["amount_usd"]))
    src["cost_centre"], src["cost_centre_name"] = "SG-MKT-01", "Marketing"
    src["description"] = src["description"].replace("Technology services", "Marketing")
    key.append({"id": "F2", "agent": "cost_anomaly", "type": "miscoded_cost_centre", "market": "SG", "period": "2026-07",
                "journal_id": src["journal_id"], "line": src["line"]})

    # F3 unreversed accrual (HK, Jun) and two decoy accruals that are reversed the next month
    tmpl = find(market="HK", period="2026-06", account="64010")[0]

    def accrual(mk, period, date, jid, usd, cc, ccn, reverses=None):
        base = find(market=mk, account="64010")[0]
        r = journal(base, journal_id=jid, line=1, period=period, accounting_date=date, cost_centre=cc,
                    cost_centre_name=ccn, supplier="", journal_source="Accrual",
                    description=("Reversal of " + reverses if reverses else "Accrual · professional fees · to reverse next month"))
        return money(r, usd)

    rows.append(accrual("HK", "2026-06", "2026-06-30", "JE-HK-202606-90003", 420000.0, "HK-CHG-01", "Change and projects"))
    key.append({"id": "F3", "agent": "cost_anomaly", "type": "unreversed_accrual", "market": "HK", "period": "2026-06",
                "journal_id": "JE-HK-202606-90003"})
    rows.append(accrual("HK", "2026-04", "2026-04-30", "JE-HK-202604-90010", 310000.0, "HK-CHG-01", "Change and projects"))
    rows.append(accrual("HK", "2026-05", "2026-05-01", "JE-HK-202605-90011", -310000.0, "HK-CHG-01", "Change and projects", "JE-HK-202604-90010"))
    rows.append(accrual("SG", "2026-08", "2026-08-31", "JE-SG-202608-90012", 150000.0, "SG-MKT-01", "Marketing"))
    rows.append(accrual("SG", "2026-09", "2026-09-01", "JE-SG-202609-90013", -150000.0, "SG-MKT-01", "Marketing", "JE-SG-202608-90012"))
    decoys = [{"type": "reversed_accrual", "journal_id": "JE-HK-202604-90010"},
              {"type": "reversed_accrual", "journal_id": "JE-SG-202608-90012"}]
    del tmpl

    # F4 outsize one-off: one UK Oct advertising journal at ~6x the typical line
    adv = find(market="UK", account="65010")
    typical = sorted(float(r["amount_usd"]) for r in adv)[len(adv) // 2]
    base = find(market="UK", period="2026-10", account="65010")[0]
    big = money(journal(base, journal_id="JE-UK-202610-90004", line=1, accounting_date="2026-10-24",
                        description="Advertising · Marketing · Oct 2026 · brand campaign launch"), round(typical * 6, 2))
    rows.append(big)
    key.append({"id": "F4", "agent": "cost_anomaly", "type": "outsize_journal", "market": "UK", "period": "2026-10",
                "journal_id": big["journal_id"]})
    key.append({"id": "F4-driver", "agent": "cost_driver", "type": "largest_driver", "market": "UK",
                "from_period": "2026-09", "to_period": "2026-10", "journal_id": big["journal_id"]})

    # F5 recharge spike: SG Sep group functions recharge up ~40%
    for r in find(market="SG", period="2026-09", account="68030"):
        money(r, round(float(r["amount_usd"]) * 1.40, 2))
    key.append({"id": "F5", "agent": "cost_anomaly", "type": "recharge_spike", "market": "SG", "period": "2026-09",
                "account": "68030"})

    # Decoy: one UK supplier invoice legitimately split across two cost centres (same amount, different cost centres)
    src = max(find(market="UK", period="2026-05", account="64010"), key=lambda r: float(r["amount_usd"]))
    half = round(float(src["amount_usd"]) / 2, 2)
    money(src, half)
    split = money(journal(src, journal_id=src["journal_id"], line=int(src["line"]) + 100, cost_centre="UK-CHG-01",
                          cost_centre_name="Change and projects"), half)
    rows.append(split)
    decoys.append({"type": "split_invoice", "journal_id": src["journal_id"]})
    return rows, key, decoys


def plant_saracen(ifrs, finrep, primary):
    key = []

    def stmt(mk, period, code, delta, ytd_from=None):
        """Moves one line of the IFRS primary statements (income statement month and YTD, or a balance)."""
        for r in primary:
            if r["market"] == mk and r["line_code"] == code and (r["period"] == period or (ytd_from and r["period"] >= ytd_from)):
                if r["period"] == period and r["amount_periodic"] != "":
                    r["amount_periodic"] = f"{float(r['amount_periodic']) + delta:.4f}"
                r["amount_ytd"] = f"{float(r['amount_ytd']) + delta:.4f}"

    def shift(mk, code, start_period, delta):
        for r in ifrs:
            if r["market"] == mk and r["line_code"] == code and r["period"] >= start_period:
                if r["period"] == start_period:
                    r["amount_periodic"] = f"{float(r['amount_periodic']) + delta:.4f}"
                r["amount_ytd"] = f"{float(r['amount_ytd']) + delta:.4f}"

    # F6: HK Aug, $2.0m of insurance service result booked under net fee income (totals unchanged)
    shift("HK", "IFRS_INS", "2026-08", -2.0)
    shift("HK", "IFRS_FEE", "2026-08", +2.0)
    key.append({"id": "F6", "agent": "reconciliation", "type": "mapping", "market": "HK", "period": "2026-08",
                "lines": ["IFRS_INS", "IFRS_FEE"]})
    # The primary statements are produced from the same Saracen ledger, so F6 and F7 flow into them too
    for code, delta in (("IS_INS_REV", -2.0), ("IS_INS", -2.0), ("IS_FEE_INC", +2.0), ("IS_FEE", +2.0)):
        stmt("HK", "2026-08", code, delta, ytd_from="2026-08")
    # F7: UK Oct, a $1.2m ECL charge in Saracen with no TM1 equivalent
    for code in ("IFRS_ECL", "IFRS_PBT"):
        shift("UK", code, "2026-10", -1.2)
    key.append({"id": "F7", "agent": "reconciliation", "type": "unexplained", "market": "UK", "period": "2026-10",
                "line": "IFRS_ECL", "amount": -1.2, "expected_action": "route_to_checker"})
    for code in ("IS_ECL", "IS_PBT", "IS_PAT", "IS_PAT_OWN", "BS_LOANC", "BS_TA", "BS_RE", "BS_TE", "BS_TLE"):
        stmt("UK", "2026-10", code, -1.2)
    # F11: UK Sep balance sheet, other liabilities overstated by $25m: the line no longer adds to total liabilities
    stmt("UK", "2026-09", "BS_OTHL", 25.0)
    key.append({"id": "F11", "agent": "reconciliation", "type": "statement_break", "market": "UK", "period": "2026-09",
                "statement": "Balance sheet", "expected_action": "route_to_checker"})
    # F8: UK Q2 F 05.01 households' other term loans overstated by $50m (sector total unchanged)
    # F10: SG Q3 F 18.00 households' Stage 2 loans understated by $120m (F 04.04.1 unchanged)
    for mk, ref, tmpl, row, col, delta in (("UK", "2026-06-30", "F 05.01", "Other term loans", "Households", 50.0),
                                          ("SG", "2026-09-30", "F 18.00", "Loans and advances · Households", "Performing · of which Stage 2", -120.0)):
        hit = [r for r in finrep if (r["market"], r["reference_date"], r["template"], r["row_label"], r["column_label"]) == (mk, ref, tmpl, row, col)]
        assert len(hit) == 1, (mk, ref, row, col)
        hit[0]["amount"] = f"{float(hit[0]['amount']) + delta:.4f}"
    key.append({"id": "F8", "agent": "finrep", "type": "validation_break", "market": "UK", "reference_date": "2026-06-30",
                "template": "F 05.01"})
    key.append({"id": "F10", "agent": "finrep", "type": "validation_break", "market": "SG", "reference_date": "2026-09-30",
                "template": "F 18.00"})
    # Expected explained differences (from the notable items register)
    expl = [{"agent": "reconciliation", "type": "notable", "market": m, "period": p}
            for m, p in (("SG", "2026-03"), ("UK", "2026-06"), ("HK", "2026-09"))]
    return ifrs, finrep, primary, key, expl


def plant_products(bfa, hmi):
    # F9: BFA UK Aug credit card interest income $0.6m short of TM1 (a feed gap: products no longer sum to the MR line)
    for r in bfa:
        if (r["market"], r["period"], r["version"], r["product_code"], r["mr_line"]) == ("UK", "2026-08", "Actual", "CRD", "NII_RETAIL"):
            r["amount_usd_m"] = f"{float(r['amount_usd_m']) - 0.6:.4f}"
    key = [{"id": "F9", "agent": "product", "type": "unallocated", "market": "UK", "period": "2026-08",
            "line": "NII_RETAIL", "amount": 0.6, "expected_action": "route_to_checker"}]
    # Decoy: a product-to-product transfer inside one MR line in HMI; TM1 still ties
    for r in hmi:
        if (r["market"], r["period"], r["version"], r["mr_line"]) == ("HK", "2026-07", "Actual", "NII_RETAIL"):
            if r["product_code"] == "MTG":
                r["amount_usd_m"] = f"{float(r['amount_usd_m']) - 0.3:.4f}"
            elif r["product_code"] == "CASA":
                r["amount_usd_m"] = f"{float(r['amount_usd_m']) + 0.3:.4f}"
    return bfa, hmi, key, [{"type": "product_transfer", "market": "HK", "period": "2026-07"}]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for f in CLEAN.glob("*.csv"):
        shutil.copy(f, OUT / f.name)
    fusion, k1, decoys = plant_fusion(read("fusion_cost_detail.csv"))
    ifrs, finrep, primary, k2, expl = plant_saracen(read("saracen_ifrs.csv"), read("saracen_finrep.csv"), read("saracen_ifrs_primary.csv"))
    bfa, hmi, k3, d3 = plant_products(read("bfa_product_pl.csv"), read("hmi_product_pl.csv"))
    decoys += d3
    write("bfa_product_pl.csv", bfa)
    write("hmi_product_pl.csv", hmi)
    write("fusion_cost_detail.csv", fusion)
    write("saracen_ifrs.csv", ifrs)
    write("saracen_finrep.csv", finrep)
    write("saracen_ifrs_primary.csv", primary)
    (OUT / "reconciliation.csv").unlink()  # the clean tie-out no longer describes this data
    KEY.write_text(json.dumps({"faults": k1 + k2 + k3, "expected_explained": expl, "decoys": decoys}, indent=2))
    print(f"Planted {len(k1) + len(k2) + len(k3)} faults and {len(decoys)} decoys into {OUT}")


if __name__ == "__main__":
    main()
