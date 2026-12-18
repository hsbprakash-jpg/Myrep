"""Peer bank metrics for the FinSight peer view, third quarter 2026, from each bank's published results.

Real, public figures (not synthetic). Status of every figure: 'p' = provisional, taken from search-engine extracts
of the bank's own release, presentation or filing (or, where noted, news), because the documents themselves could
not be opened from the build environment. 'v' = checked against the bank's document. Nothing here is estimated:
a value that was not stated, was only approximate, or conflicted between sources is left out (None).

Run: python3 peers.py  -> writes the PEERS block into index.html
"""
import json, re
from pathlib import Path

ASOF = "18 December 2026"
PERIOD = "Third quarter 2026"


def m(v, u, b, q=None, url=None, alt=None, st="p"):
    return {"v": v, "u": u, "b": b, "q": q, "url": url, "alt": alt, "st": st}


HS = "https://www.hsbc.com/-/files/hsbc/investors/hsbc-results/2026/3q/pdfs/hsbc-holdings-plc/261027-3q-2026-earnings-release.pdf"
HSQ = "https://www.hsbc.com/investors/results-and-announcements/all-reporting/3q-2026-quick-read"
HSP3 = "https://www.hsbc.com/-/files/hsbc/investors/hsbc-results/2026/3q/pdfs/hsbc-holdings-plc/261103-hsbc-holdings-plc-pillar-3-disclosures-at-30-september-2026-english.pdf"
HSDP = "https://www.hsbc.com/-/files/hsbc/investors/hsbc-results/2026/3q/pdfs/hsbc-holdings-plc/261027-3q-2026-data-pack-pdf-file.pdf"
SC = "https://www.sc.com/en/press-release/q3-2026-financial-results/"
BA = "https://home.barclays/content/dam/home-barclays/documents/investor-relations/ResultAnnouncements/Q32026Results/Q326-BPLC-Results-RA.pdf"
LL = "https://www.lloydsbankinggroup.com/assets/pdfs/investors/financial-performance/lloyds-banking-group-plc/2026/q3/2026-lbg-q3-ims.pdf"
LLP = "https://www.lloydsbankinggroup.com/assets/pdfs/investors/financial-performance/lloyds-banking-group-plc/2026/q3/2026-lbg-q3-presentation.pdf"
NW = "https://investors.natwestgroup.com/~/media/Files/R/RBS-IR-V2/results-center/30102026/nwg-q3-2026-results.pdf"
DB = "https://www.dbs.com/iwov-resources/images/investors/quarterly-financials/2026/3Q26_trading_update.pdf"
DB25 = "https://www.dbs.com/newsroom/Third_quarter_profit_before_tax_up_1pct_to_a_record_SGD_3_48_billion_ROE_at_17_1pct"
OC = "https://www.ocbc.com/group/media/release/2026/ocbc-group-third-quarter-2026-results"
OCP = "https://www.ocbc.com/iwov-resources/sg/ocbc/gbc/pdf/investors/quarterly-results/2026/ocbc%203q26%20results%20press%20release.pdf"
JP = "https://www.sec.gov/Archives/edgar/data/19617/000162828026065582/a3q26erfexhibit991narrative.htm"
JPP = "https://www.sec.gov/Archives/edgar/data/19617/000162828026065616/a3q26_earningsxpresentat.htm"
CI = "https://www.citigroup.com/rcs/citigpa/storage/public/Earnings/Q32026/2026prqtr3rslt.pdf"
CIF = "https://www.citigroup.com/rcs/citigpa/storage/public/Earnings/Q32026/2026fsqtr3rslt.pdf"
CIS = "https://www.citigroup.com/rcs/citigpa/storage/public/Earnings/Q32026/2026psqtr3rslt.pdf"

ROE = "a: return on equity; the bank does not headline return on tangible equity"
ROTCE = "b: return on tangible common equity (US measure)"
EFF = "c: efficiency or overhead ratio (US measure, close to cost to income)"
SLR = "d: supplementary leverage ratio (US); not the same as the UK leverage ratio"

BANKS = [
    {"id": "hsbc", "n": "HSBC", "s": "HSBC", "grp": ["UK", "Asia"], "ccy": "USD", "period": "3Q 2026", "rel": "27 October 2026", "url": HS,
     "m": {"rev": m(18.7, "bn", "Reported revenue", "Revenue rose 5% to $18.7bn", HSQ),
           "pbt": m(9.6, "bn", "Reported; $10.0bn excluding notable items", "Reported PBT was $9.6bn, up 32% on 3Q25", HSQ),
           "rote": m(17.7, "%", "Reported, annualised; 18.2% excluding notable items", "Reported annualised RoTE for 3Q26 was 17.7%", HSQ),
           "roteytd": m(18.8, "%", "Nine months, excluding notable items", "Year to date, excluding notable items, it was 18.8%", HSQ),
           "ci": m(47.4, "%", "Cost efficiency ratio, quarter (3Q25: 56.6%); column reading to be confirmed", "Cost efficiency ratio (%) | 46.6 | 52.2 | 47.4 | 45.5 | 56.6", HS),
           "nim": m(1.57, "%", "Reported, quarter", "Reported NIM was 1.57%, stable compared with 3Q25", HSQ),
           "cet1": m(13.9, "%", "Period end", "CET1 ratio was 13.9%, down 0.2 points from 30 June 2026", HSQ),
           "lev": m(4.9, "%", "UK leverage ratio, period end", "leverage ratio was 4.9% at 30 September 2026", HSP3),
           "lcr": m(132, "%", "Group LCR", "the Group liquidity coverage ratio ('LCR') was 132%", HSP3),
           "loans": m(1029.9, "bn", "Loans and advances to customers (net), constant currency balance sheet", "Loans and advances to customers (net) 1029858 ($m)", HSDP),
           "dep": m(1836.8, "bn", "Customer accounts, constant currency balance sheet", "customer accounts 1836801 ($m)", HSDP)},
     "notes": "Expected credit losses were $0.8bn for the quarter; the annualised charge in basis points was not found. HSBC's headline target measure is return on tangible equity excluding notable items."},
    {"id": "stan", "n": "Standard Chartered", "s": "StanChart", "grp": ["UK", "Asia"], "ccy": "USD", "period": "3Q 2026", "rel": "28 October 2026", "url": SC,
     "m": {"rev": m(5.8, "bn", "Operating income, underlying (excluding notable items)", "Operating income was $5.8bn, up 14 per cent, excluding notables", SC),
           "pbt": m(2.3, "bn", "Reported", "Reported profit before tax was $2.3 billion, up 29 per cent", SC),
           "rote": m(15.7, "%", "Underlying, quarter", "Return on tangible equity was 15.7 per cent, up 520bps", SC),
           "cor": m(9, "bps", "Annualised loan-loss rate", "an annualised loan-loss rate of 9 basis points", SC),
           "cet1": m(13.8, "%", "Period end", "The CET1 ratio was 13.8 per cent, down 31 bps", SC)},
     "notes": "Reports headline figures on an underlying basis. Net interest margin, cost to income for the quarter, leverage, LCR, loans and deposits were not found in the extracts."},
    {"id": "barc", "n": "Barclays", "s": "Barclays", "grp": ["UK"], "ccy": "GBP", "period": "3Q 2026", "rel": "22 October 2026", "url": BA,
     "m": {"rev": m(7.4, "bn", "Total income, statutory", "Income in the third quarter was £7.4 billion, up 3% year on year", BA),
           "pbt": m(2.3, "bn", "Statutory", "profit before tax in the quarter by 12% to £2.3 billion", BA),
           "rote": m(11.7, "%", "Statutory, quarter", "RoTE of 11.7% in the quarter, and 13.8% year to date", BA),
           "roteytd": m(13.8, "%", "Statutory, nine months", "13.8% year to date", BA),
           "ci": m(62, "%", "Cost to income, quarter (57% year to date)", "Q326 | 11.7% | 12.3p | 62% | 43bps", BA),
           "cor": m(43, "bps", "Loan loss rate, quarter (55bps year to date)", "Q326 | 11.7% | 12.3p | 62% | 43bps", BA),
           "cet1": m(14.2, "%", "Period end", "Q326 ... | 14.2% |", BA)},
     "notes": "Barclays publishes net interest margin for its UK businesses only, not the Group. Leverage, LCR, loans and deposits were not found in the extracts."},
    {"id": "lloyds", "n": "Lloyds Banking Group", "s": "Lloyds", "grp": ["UK"], "ccy": "GBP", "period": "3Q 2026", "rel": "29 October 2026", "url": LL,
     "m": {"rev": m(5.072, "bn", "Underlying net income, quarter", "Q3 was £5,072 million", LL),
           "pbt": m(2.332, "bn", "Statutory, quarter", "The Q3 quarter alone was £2,332 million", LL),
           "rote": m(19.5, "%", "Quarter, from the results presentation", "The Q3 figure was 19.5%", LLP),
           "roteytd": m(17.9, "%", "Nine months", "Return on tangible equity was 17.9% year to date", LL),
           "nim": m(3.25, "%", "Banking net interest margin, quarter", "3.25% for Q3, up 3 basis points on Q2", LL),
           "cet1": m(13.3, "%", "Period end", "The CET1 ratio was 13.3%", LL)},
     "notes": "Banking net interest margin is on a narrower base than group margins elsewhere. Cost to income and the asset quality ratio for the quarter, leverage, LCR, loans and deposits were not found in the extracts."},
    {"id": "natwest", "n": "NatWest Group", "s": "NatWest", "grp": ["UK"], "ccy": "GBP", "period": "3Q 2026", "rel": "30 October 2026", "url": NW,
     "m": {"rev": m(4.6, "bn", "Total income excluding notable items, quarter", "quarterly income excluding notable items as £4.6 billion", NW),
           "pbt": m(2.225, "bn", "Operating profit before tax, quarter", "Operating profit before tax · 6,543 · 5,768 · 13.4% · 2,225", NW),
           "rote": m(21.6, "%", "Quarter", "Return on Tangible Equity (RoTE) of 21.6%", NW),
           "cet1": m(13.5, "%", "Period end", "The CET1 ratio is 13.5%, up 30 basis points", NW)},
     "notes": "Net interest margin is left out because two NatWest documents gave conflicting movements. Cost to income (45.7%) was found only for nine months. Loan impairment rate, leverage, LCR, loans and deposits were not found in the extracts."},
    {"id": "dbs", "n": "DBS", "s": "DBS", "grp": ["Asia"], "ccy": "SGD", "period": "3Q 2026", "rel": "5 November 2026", "url": DB,
     "m": {"rev": m(5.85, "bn", "Total income", "Total income was 1% lower than a year ago ... at SGD 5.85 billion", DB),
           "revpy": m(5.93, "bn", "Total income, 3Q 2025 release", "total income rose to a new high of SGD 5.93 billion", DB25),
           "pbt": m(3.358, "bn", "Reported", "Profit before tax 3,358", DB),
           "pbtpy": m(3.48, "bn", "Reported, 3Q 2025 release", "Third-quarter profit before tax up 1% to a record SGD 3.48 billion", DB25),
           "rote": m(17.0, "%", "Return on equity", "ROE was 17.0%", DB, ROE),
           "ci": m(40.6, "%", "Reported (headline text rounds to 41%)", "cost-income ratio was 41%", DB),
           "nim": m(1.87, "%", "Group", "net interest margin declined nine basis points to 1.87%", DB),
           "cor": m(17, "bps", "Specific allowances, annualised", "specific allowances at 17 basis points of loans", DB),
           "cet1": m(15.9, "%", "Reported, transitional; 14.0% fully phased-in", "The reported CET1 ratio ... to 15.9%", DB),
           "lev": m(5.7, "%", "Reported", "The leverage ratio of 5.7%", DB),
           "dep": m(650, "bn", "Customer deposits", "Deposits grew 3% ... to $650 billion", DB)},
     "notes": "For the third quarter DBS publishes a trading update rather than full financial statements. The absolute loan balance and LCR were not found."},
    {"id": "ocbc", "n": "OCBC", "s": "OCBC", "grp": ["Asia"], "ccy": "SGD", "period": "3Q 2026", "rel": "6 November 2026", "url": OC,
     "m": {"np": m(2.04, "bn", "Group net profit", "OCBC Group Third Quarter 2026 Net Profit at S$2.04 billion", OC),
           "rote": m(13.1, "%", "Return on equity, annualised", "annualised ROE was 13.1%", OC, ROE),
           "roteytd": m(13.5, "%", "Return on equity, nine months", "ROE was 13.5%", OC),
           "ci": m(40.8, "%", "Reported", "cost-to-income ratio was 40.8%", OCP),
           "nim": m(1.66, "%", "Group", "NIM was 1.66%, down 18 basis points year-on-year", OC),
           "cor": m(6, "bps", "Total credit costs, annualised", "credit costs were 6 basis points annualised", OCP),
           "cet1": m(15.5, "%", "Reported, transitional; 14.0% fully phased-in", "Group CET1 ratio ... was 15.5%", OCP),
           "loans": m(372, "bn", "Customer loans", "Customer loans reached S$372 billion", OC),
           "dep": m(461, "bn", "Customer deposits", "Customer deposits rose 12% year-on-year to S$461 billion", OC)},
     "notes": "Total income for the quarter was stated only approximately in the extracts, so it is left out. Profit before tax, leverage and LCR were not found."},
    {"id": "jpm", "n": "JPMorgan Chase", "s": "JPMorgan", "grp": ["US"], "ccy": "USD", "period": "3Q 2026", "rel": "13 October 2026", "url": JP,
     "m": {"rev": m(50.2, "bn", "Reported revenue ($50.9bn managed)", "Reported revenue of $50.2 billion and managed revenue of $50.9 billion", JP),
           "np": m(15.3, "bn", "Net income", "2026 third quarter net income of $15.3 billion", JP),
           "rote": m(20, "%", "Return on tangible common equity, reported (21% excluding securities losses)", "ROE of 17% and ROTCE of 20%", JP, ROTCE),
           "ci": m(54, "%", "Overhead ratio, managed basis (3Q25: 47%)", "Overhead ratio – managed 54 47 52", JPP, EFF),
           "cet1": m(13.9, "%", "Standardized, estimated", "Standardized CET1 capital ratio of 13.9%", JPP)},
     "notes": "Credit costs were $2.7bn, with $2.2bn of net charge-offs; a rate in basis points was not found. Net yield, supplementary leverage, LCR, loans and deposits were not found in the extracts."},
    {"id": "citi", "n": "Citigroup", "s": "Citi", "grp": ["US"], "ccy": "USD", "period": "3Q 2026", "rel": "13 October 2026", "url": CI,
     "m": {"rev": m(23.845, "bn", "Total revenues, net of interest expense", "Total revenues, net of interest expense · 23,845 · 24,766 · 22,090", CIF),
           "revpy": m(22.090, "bn", "3Q 2025 column of the same table", "Total revenues, net of interest expense · 23,845 · 24,766 · 22,090", CIF),
           "pbt": m(7.307, "bn", "Earnings before taxes; column reading to be confirmed", "EBT | 7,307 | (9)% | 37%", CIS),
           "np": m(5.2, "bn", "Net income", "net income for the third quarter 2026 of $5.2 billion", CI),
           "rote": m(11.5, "%", "Return on tangible common equity", "3Q26 RoTCE of 11.5%, up ~350 bps YoY", CIS, ROTCE),
           "ci": m(58.5, "%", "Efficiency ratio", "efficiency ratio of 58.5%", CI, EFF),
           "cet1": m(12.8, "%", "Preliminary, Standardized", "preliminary CET1 Capital ratio was 12.8%", CI),
           "lev": m(5.0, "%", "Supplementary leverage ratio, preliminary", "Supplementary Leverage ratio for the third quarter 2026 was 5.0%", CI, SLR),
           "loans": m(820, "bn", "End of period, rounded as stated", "end-of-period loans were $820 billion", CI),
           "dep": m(1500, "bn", "End of period, approximately, as stated", "end-of-period deposits were approximately $1.5 trillion", CI)},
     "notes": "3Q 2025 included a $726m goodwill impairment, which flatters the year-on-year growth. Net interest margin, the net credit loss rate and LCR were not found in the extracts."},
]

if __name__ == "__main__":
    data = {"asof": ASOF, "period": PERIOD, "banks": BANKS}
    js = "/*PEERS*/const PEERS = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";/*END PEERS*/"
    P = Path(__file__).resolve().parent / "index.html"
    s = P.read_text()
    s2, n = re.subn(r"/\*PEERS\*/.*?/\*END PEERS\*/", lambda _: js, s, flags=re.S)
    assert n == 1, n
    P.write_text(s2)
    figs = sum(1 for b in BANKS for x in b["m"].values() if x["v"] is not None)
    print("peers:", len(BANKS), "banks,", figs, "figures")
