# FinSight agents for Saracen, Fusion, HMI and BFA (pilot)

Five agents that extend FinSight to Saracen (external reporting), Fusion (granular cost) and HMI and BFA (product P&L),
built and tested on the synthetic data in `../finsight-synthetic-data`.

| Agent | Source | Owner | Release | What it does |
|---|---|---|---|---|
| Reconciliation | Saracen | External reporting lead | R6 | Ties TM1 to Saracen IFRS every month and classifies each difference as notable, mapping, timing or unexplained. Unexplained differences of $0.5m or more go to a person. Also checks the IFRS primary income statement and balance sheet (387 checks) and sends each statement break to a person. |
| FINREP | Saracen | Regulatory reporting lead | R6 | Runs 36 validation rules on each FINREP return across the main EBA disclosures: balance sheet (F 01), amortised cost by stage (F 04.04.1), loans by product (F 05.01), past due by stage (F 07.01), deposits (F 08.01), allowance movements (F 12.01), performing and non-performing (F 18.00), forborne (F 19.00), profit or loss (F 02.00), and the ties to IFRS. Groups breaks by entity and quarter, routes them to a person, and drafts commentary on asset quality movements. |
| Cost driver | Fusion | Cost controller | R4 | Explains a cost movement from the TM1 line down to cost centre, account, supplier and journal, separating planned phasing from movement beyond plan. |
| Cost anomaly | Fusion | Cost controller | R4 | Flags duplicate journals, miscoded cost centres, unreversed accruals, outsize journals and recharge spikes before numbers reach a pack. |
| Product | HMI, BFA | Product finance lead | R3, R5 | Checks that HMI (Hong Kong) and BFA (Singapore, UK) products sum to every TM1 MR line, routes gaps of $0.5m or more to a person, and names the products furthest behind Target. |

HMI and BFA are read through their APIs by the connectors in `../finsight-connectors`. Pass `product_api=` to `tools.Data`
to read through the API instead of files; `../finsight-connectors/test_connector.py` checks both give the same answer.

## How it is built

- **`tools.py`**: read-only tools and checks. These are narrow queries (Saracen lines for one entity and month,
  Fusion journals for one cost centre, and so on) plus the checks each agent relies on. Nothing writes data.
- **`agents.py`**: each agent is an AI model with a short brief and only the tools it needs. It finishes by calling
  `submit_findings` with structured findings. Routing to a person is a tool (`route_to_checker`) that waits for
  human approval, so maker-checker is enforced in code, not left to the prompt.
  The loop runs on your own infrastructure, so the data stays where it is; only tool results are sent to the model.
- **`ask.py`**: Ask FinSight. Type a question or an instruction; the AI model picks the tools it needs from the sources
  you allow (`--sources tm1,saracen,fusion,hmi,bfa`), runs them read-only, and answers with the figures and their
  source. It can also run any of the five pilot agents. With no question it opens a chat.
- **`faults.py`**: plants known faults, plus decoys that must not be flagged, into a copy of the data, and writes the answer key.
- **`evaluate.py`**: scores every agent against the answer key on the faulted data, and checks for false alarms on the clean data.

The mapping from TM1 to Saracen lines, the notable items register and the thresholds are reference data with
named owners. The agents use them; they don't change them.

## Run it

```bash
python3 ../finsight-synthetic-data/generate_products.py   # HMI and BFA product P&L (after generate.py)
python3 faults.py                       # build data/faulted and data/answer_key.json
python3 evaluate.py                     # score the agents' checks (no API call)

pip install anthropic
ant auth login   # or set ANTHROPIC_API_KEY
export FINSIGHT_MODEL=<approved model ID>
python3 agents.py reconciliation        # the model runs the agent on the faulted data; you approve each routing
python3 agents.py cost_driver --question "Why did UK opex move from September to October 2026?"
python3 evaluate.py --llm               # score the model-run agents (routings auto-approved)

python3 ask.py "Why did UK operating expenses rise in October?"
python3 ask.py "Show the Singapore balance sheet at September" --sources saracen
python3 ask.py "Run the FINREP agent and summarise the breaks"
python3 ask.py                          # chat with follow-up questions
```

The same Ask FinSight agent is in the FinSight app (Ask FinSight screen). There it runs on the viewer's own AI assistant
account, with the same tools working on the app's pilot data.

The agents use the model set in `FINSIGHT_MODEL` (the deployment's approved model) with adaptive thinking at high effort. If a request is declined by a safety
check, the API's server-side fallback reruns it on another model.

## Planted faults and results

| Fault | Agent | What was planted |
|---|---|---|
| F1 | Cost anomaly | UK, Aug 2026: a consultancy invoice posted twice |
| F2 | Cost anomaly | SG, Jul 2026: cloud hosting posted to the marketing cost centre |
| F3 | Cost anomaly | HK, Jun 2026: a professional-fees accrual with no July reversal |
| F4 | Cost anomaly, Cost driver | UK, Oct 2026: an advertising journal about 6 times the usual line |
| F5 | Cost anomaly | SG, Sep 2026: group functions recharge about 40% above run-rate |
| F6 | Reconciliation | HK, Aug 2026: $2.0m of insurance service result booked under net fee income |
| F7 | Reconciliation | UK, Oct 2026: a $1.2m ECL charge in Saracen with no TM1 equivalent |
| F8 | FINREP | UK, Q2 2026: F 05.01 households' other term loans overstated by $50m, so products no longer sum to the sector total |
| F10 | FINREP | SG, Q3 2026: F 18.00 households' Stage 2 loans understated by $120m, so F 18.00 no longer agrees with F 04.04.1 |
| F11 | Reconciliation | UK, Sep 2026: IFRS balance sheet other liabilities overstated by $25m, so the lines no longer add to total liabilities |
| F9 | Product | UK, Aug 2026: BFA is missing $0.6m of credit card interest income that TM1 has |
| Decoys | Cost anomaly, Product | Two accruals that do reverse; one invoice legitimately split across two cost centres; a product-to-product transfer in HMI that still ties |

Offline playbook results (`python3 evaluate.py`):

| Agent | Caught | Missed | Notable items explained | False alarms (faulted / clean) | Routed to a person correctly |
|---|---|---|---|---|---|
| Reconciliation | F6, F7, F11 | none | 3 of 3 | 0 / 0 | yes |
| FINREP | F8, F10 | none | n/a | 0 / 0 | yes |
| Cost driver | F4 (largest driver) | none | n/a | 0 / 0 | n/a |
| Cost anomaly | F1, F2, F3, F4, F5 | none | n/a | 0 / 0 | n/a |
| Product | F9 | none | n/a | 0 / 0 | yes |

The model-run version (`evaluate.py --llm`) has not been scored yet: it needs Anthropic API credentials, which
this build environment did not have.

## Limits to know

- **Synthetic data is easier than real data.** The faults are clean and the normal data is regular. Expect false
  alarms on real Fusion data, and tune the thresholds on real history before trusting them.
- **The outsize-journal threshold has little headroom.** The largest normal line in the clean data is 4.2 times
  the median for its cost centre and account; the planted fault is 6 times and the threshold is 5.
- **Thresholds are placeholders.** $0.5m for routing to a person, 5 times the median line, and 25% for a
  recharge spike all need confirming with the owners.
- **FINREP row references** are still to be confirmed with Regulatory Reporting, and the balance sheet ratios are illustrative.
