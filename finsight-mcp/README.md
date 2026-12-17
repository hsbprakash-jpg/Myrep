# FinSight MCP server and goal runner

This turns FinSight's sources into tools an AI agent can plan with. It uses the Model Context Protocol (MCP), the
open standard for connecting agents to tools and data. You give the agent a goal ("close October for Global CIB"). It
then decides which systems to read, checks that the numbers tie, digs into what doesn't, records findings and drafts
commentary. A person approves the result before anything leaves FinSight.

All data is synthetic pilot data (`../finsight-app/data.json`, the same file the app reads).

## Files

| File | What it is |
|---|---|
| `server.py` | The MCP server: 17 read-only source tools (including MVOI, MICA and the IFRS to FINREP lineage) and 4 workspace tools |
| `finsight_data.py` | Data access, scopes and the TM1 → IFRS mapping table |
| `goal_runner.py` | An MCP client that works a goal through the server with a rule-based planner |

## Tools

**Read-only (TM1, Saracen, Fusion, HMI, BFA)**

- `describe_structure`
- `tm1_results`
- `tm1_variance_drivers`
- `mvoi` (management view of operating income by business line, with product detail)
- `mica_hierarchy` (the mi_mica account dimension: path, children, and what each leaf maps to)
- `reconcile_tm1_to_ifrs`
- `ifrs_statement`
- `ifrs_segment_note`
- `finrep_template`
- `finrep_validation`
- `ifrs_finrep_lineage`: each IFRS line traced to its FINREP cells, with scope differences and breaks
- `fusion_costs`
- `fusion_journals`
- `cost_drivers`
- `notable_items`
- `product_pl`
- `agent_findings`

**Workspace only.** These write to FinSight's own workspace, never to a source system:

- `raise_finding`
- `draft_commentary`
- `request_review`
- `list_workspace`

## Scopes

Management reporting uses operating segments and their markets:

- **Global IWPB:** `SG`, `MY`
- **Global CIB:** `CIB_HK`, `CIB_SG`, `CIB_UK`
- **UK:** `UK`
- **Hong Kong:** `HK`
- **Corporate Centre:** `CC`
- **`GROUP`:** the sum of the five segments

IFRS and FINREP use legal entities (`HKB`, `SGB`, `MYB`, `UKRB`, `UKNB`, `GHC`) or consolidation levels (`GROUP`,
`ASIA`, `UKH`).

## Guardrails (they live in the server, whoever drives it)

- **Read-only sources.** No tool can change TM1, Saracen, Fusion, HMI or BFA.
- **Maker-checker.** The agent can draft and request review, but it has no tool to approve.
- **Audit trail.** Every call, with its arguments and a summary of the result, is appended to
  `workspace/audit.jsonl`.
- **Readable errors.** Bad scopes and months come back as errors the agent reads and corrects, not crashes.

## Run it

```bash
pip install -r requirements.txt

python goal_runner.py "Close October for Global CIB"
python goal_runner.py "Close September for the Group"
python goal_runner.py "Why is the UK ahead of target in October?"
```

The runner starts the server, discovers its tools and works the goal step by step. Each run is saved to
`workspace/runs/` as Markdown.

To connect another MCP-compatible agent or assistant, register the server in that tool's MCP settings:

```json
{"mcpServers": {"finsight": {"command": "python", "args": ["/path/to/finsight-mcp/server.py"]}}}
```

To serve it over HTTP instead, run `python server.py --http 8800`. It is then at `http://localhost:8800/mcp`.

## Planner and model

The goal runner's planner is rule-based. It reads each tool result and picks the next step, so it runs where no AI
model is approved:

- a break leads to a drill-down;
- a tie moves on;
- a notable item explains a break;
- anything unexplained of $0.5m or more is escalated.

An approved model can drive the same server and tools instead, and the guardrails stay the same because they live in
the server. The pilot's planted-fault scoring (`../finsight-agents/evaluate.py`) is the test any planner or model
change must pass.
