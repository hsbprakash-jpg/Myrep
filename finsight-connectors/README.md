# FinSight connectors: HMI and BFA

HMI and BFA hold product-level P&L, below the TM1 MR lines. FinSight connects to each over its API,
pulls product P&L, and turns it into one canonical layout that the tools and agents read.

| Source | Holds (pilot assumption) | Auth | Paging | Amounts |
|---|---|---|---|---|
| HMI | Product P&L, Hong Kong | OAuth client credentials (form) | page number, 500 rows | US dollars |
| BFA | Product P&L, Singapore and UK | Client credentials (JSON) | cursor, 250 rows | US dollars in millions |

The API shapes are **assumptions to confirm with the HMI and BFA owners**, written down in `openapi.yaml`.
When the real APIs differ, only the adapter class in `connector.py` and the paths in `sources.json` change.

## Files

- `connector.py`: one adapter per source, sharing token caching, retries with backoff (429, 5xx, network),
  re-login on an expired token, and validation (no missing fields, no duplicate rows) before data is used.
  Read-only: it only calls GET on data endpoints.
- `sources.json`: base URLs, paths, which markets each source covers, and the names of the credential variables.
- `mock_server.py`: stand-in HMI and BFA APIs serving the synthetic data, with different shapes on purpose.
- `openapi.yaml`: the assumed contract for both APIs.
- `test_connector.py`: starts the mock, pulls through both connectors, and checks the pull equals the source data,
  bad credentials are refused, a rate-limited call is retried, and the Product agent gets the same answer via the API as via files.

## Run it

```bash
python3 test_connector.py                      # end-to-end test against the mock

python3 mock_server.py &                       # mock APIs on http://127.0.0.1:8800
export FINSIGHT_HMI_CLIENT_ID=finsight-pilot FINSIGHT_HMI_CLIENT_SECRET=pilot-secret
export FINSIGHT_BFA_CLIENT_ID=finsight-pilot FINSIGHT_BFA_CLIENT_SECRET=pilot-secret
python3 connector.py health
python3 connector.py sync --out ./synced       # canonical CSVs for both sources
```

The agents read through the API when given its base URL: `tools.Data("faulted", product_api="http://127.0.0.1:8800")`.

## Going live

1. Confirm each API's paths, fields, paging and rate limits with the system owner; update `sources.json` and the adapter.
2. Ask for a read-only service account per source, scoped to product P&L for IWPB.
3. Keep the secrets in the bank's secrets manager and inject them as the environment variables above; never in files.
4. Point `base_url` at the real hosts and run `connector.py health`, then a one-month `sync` and the product tie-out.
