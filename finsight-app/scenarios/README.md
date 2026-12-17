# FinSight scenario files

Load these in **Stress scenarios → Load scenario file**. Everything runs inside FinSight, with no AI model and no internet.

CSV: one row per shock, with the columns `market,shock,value`. `market` is `HK`, `SG`, `UK` or `ALL`.

JSON: `{"name": "...", "description": "...", "source": "...", "markets": {"UK": {"unemp": 4.1}}, "all": {"eq": 30}}`

| shock | meaning | range |
|---|---|---|
| `rate` | policy rate change, bp | −400 to 400 |
| `unemp` (or `unemployment`) | unemployment rise, percentage points | 0 to 8 |
| `hpi` (or `house_prices`) | house price fall, % | 0 to 60 |
| `eq` (or `equity`) | equity market fall, % | 0 to 70 |
| `act` (or `activity`, `gdp`) | card and transaction activity, % | −20 to 10 |
| `cost` (or `cost_inflation`) | cost inflation, % | 0 to 10 |
| `fx` (or `usd`) | US dollar strength vs local currency, % (HKD is pegged) | 0 to 30 |

Use **Download this scenario** in the app to get any stored benchmark as a JSON file you can edit.
