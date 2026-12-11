# Solution architecture: Larkmoor sales assistant

| | |
|---|---|
| Scope | The chat assistant, MCP server, dashboard, data pipeline and delivery pipeline described in [`prd.md`](prd.md) |
| Owner | Adithya T (participant `as1056`) |
| Last updated | 11 December 2026 |

Decisions where real options were weighed are in [`adr/`](adr/). Names of tables, apps and files match the repo; the README says where each lives.

## 1. Overview

Everything runs in one Azure Databricks workspace, in the Unity Catalog schema `ai_workshop.as1056`, and is defined in one Declarative Automation Bundle that only GitLab CI deploys.

```mermaid
flowchart LR
  subgraph Sources["Data pack (volume larkmoor_data)"]
    CSV["5 CSVs"]
    PDF["10 PDFs"]
  end
  subgraph Pipeline["Lakeflow pipeline (serverless)"]
    Load["Load tables"] --> Gold["Gold tables + policy checks"]
    Ref["Reference CSVs<br/>(rules from documents)"] --> Gold
    Parse["ai_parse_document"] --> Chunks["doc_chunks"]
  end
  CSV --> Load
  PDF --> Parse
  Chunks --> Index["AI Search index<br/>doc_chunks_index"]
  Gold --> Genie["Genie Agent"]
  Gold --> Dash["AI/BI dashboard"]
  subgraph MCP["App: mcp-as1056"]
    T1["search_documents"]
    T2["ask_genie"]
  end
  Index --> T1
  Genie --> T2
  subgraph Chat["App: chat-as1056"]
    Agent["Agent (MLflow ResponsesAgent)"]
    Src["Sources line built in code"]
  end
  Agent -- MCP --> MCP
  Agent --> LLM["External model endpoint<br/>gpt-4.1-nano (Azure AI Foundry)"]
  Users["Commercial team"] --> Chat
  Analysts["Analysts in Claude Code"] -- MCP --> MCP
  Leaders["Leadership"] --> Dash
```

## 2. Components

| Component | What it is | Defined in |
|---|---|---|
| Source data | Five CSVs and ten PDFs in the volume `ai_workshop.as1056.larkmoor_data`. Read-only; not managed by the bundle | — |
| Data pipeline | Serverless Lakeflow pipeline of SQL materialized views: loads the CSVs, builds the gold tables and policy checks, parses and chunks the PDFs. Fails the update on null keys, wrong row counts, parse errors or a document with no chunks | `resources/larkmoor_pipeline.pipeline.yml`, `src/pipeline/` |
| Reference tables | The documents' rules as small CSVs, every row citing its document and page (ADR 0001) | `src/pipeline/reference/` |
| Search index | AI Search endpoint `larkmoor-as1056` (standard) with a Delta Sync index on `doc_chunks`, embedded by the Databricks-hosted `databricks-gte-large-en` | `resources/doc_search.yml` |
| Genie Agent | A Genie space over the 9 gold tables, with instructions, 8 example queries and 8 benchmarks, on the shared Serverless Starter Warehouse | `resources/larkmoor_genie.yml`, `src/genie/` |
| MCP server | Databricks App `mcp-as1056` (MCP Python SDK, streamable HTTP, stateless). Tools: `search_documents` (hybrid search) and `ask_genie` (Genie Conversation API; falls back to document search when Genie can't answer from the tables) | `src/apps/mcp_server/` |
| Chat assistant | Databricks App `chat-as1056`, from the `agent-openai-agents-sdk` template: an MLflow ResponsesAgent on the MLflow agent server, with the template's chat page. Its tools come from the MCP server. It builds each answer's Sources line from the tool results | `src/apps/chat/` |
| Model | External model endpoint `larkmoor-chat-model-as1056`, serving gpt-4.1-nano from the workshop's Azure AI Foundry. Temperature 0 | `resources/chat_model.yml` |
| Dashboard | AI/BI dashboard on `gold_revenue_quarterly`, `gold_promotions` and `gold_promotion_compliance`, published with embedded credentials | `resources/dashboard.yml`, `src/dashboard/` |
| Tracing and evaluation | MLflow experiments: `larkmoor-chat-as1056` (a trace per question, with every tool call) and `larkmoor-eval-as1056` (a scored evaluation run per deploy) | `resources/apps.yml`, `evaluation/` |
| Delivery | GitLab CI: test, validate, deploy, evaluate | `.gitlab-ci.yml` |

## 3. Data flow

### Building the data (every deploy)

1. CI deploys the bundle, then runs the pipeline (`scripts/run_pipeline.sh`, which waits out and retries a failed update).
2. The pipeline loads the five CSVs as they are, then builds `gold_sales` (one row per store, product and week, with the calendar rule applied once) and the aggregates from it.
3. The reference CSVs become `ref_*` tables. The policy-check tables join them to the data: `gold_promotion_compliance` (one row per promotion and rule: Breach, Pass or Cannot check), `gold_product_pricing`, `gold_rebate_quarterly`, `gold_product_allergens`, `gold_product_specs`.
4. `ai_parse_document` parses each PDF, including the scanned one, with up to three attempts per file. Elements become chunks of one section within a page, or one table, each starting with "document title, page N, section".
5. CI syncs the search index from `doc_chunks`.

### Answering a question

```mermaid
sequenceDiagram
  participant U as User
  participant C as chat-as1056
  participant M as gpt-4.1-nano
  participant S as mcp-as1056
  participant I as AI Search
  participant G as Genie
  U->>C: question
  C->>M: question + instructions + tool list
  M->>C: call search_documents and/or ask_genie
  C->>S: MCP tool call (chatbot's service principal)
  S->>I: hybrid search (app's service principal)
  S->>G: Genie question (app's service principal)
  S-->>C: results, each with its source
  C->>M: tool results
  M-->>C: answer text
  C->>C: build the Sources line from the tool results, add required caveats
  C-->>U: answer + Sources line (streamed)
```

The model writes the answer; the code writes the Sources line. Tables are cited when Genie returned rows from them; document pages are cited when they contain a figure the answer repeats; with neither, the line reads "Sources: none". This keeps citations exact even when the model is not.

### From Claude Code

An analyst's Claude Code connects to `mcp-as1056` with their own Databricks OAuth token (`scripts/mcp_headers.sh` gets a fresh one per connection). They get the same two tools and the same results as the chatbot.

## 4. Security

### Identities

| Identity | Can do | Cannot do |
|---|---|---|
| Deploy service principal (`sp-ai-workspace-deploy`) | Deploy the bundle; owns the schema and what the bundle creates | — (it is the admin identity of this product; its secret is only in masked GitLab variables) |
| MCP app's service principal | Read the schema, use the search endpoint, run the Genie space on the warehouse | Write anything |
| Chatbot app's service principal | Query the model endpoint, call the MCP app, write traces | Read the data directly: it only reaches data through the MCP tools |
| `ai-native-reviewers` | Use both apps, run the Genie space and dashboard, read the schema and evaluation runs | Change anything |
| Developer (`adithya.t@…`) | Manage what the bundle creates, to debug | Deploy: releases go through CI only |

### Controls

- **Authentication.** The Databricks Apps gateway authenticates every request with Entra ID single sign-on. Between apps, the chatbot calls the MCP server with its service principal's token on `/api/mcp`, the path where the gateway accepts app tokens.
- **Authorisation.** Unity Catalog grants on the schema; permissions on each app, endpoint, space and experiment are set in the bundle, so a deploy restores them if someone changes them by hand.
- **Secrets.** The Foundry API key is in the Databricks secret scope `larkmoor-as1056`. The model endpoint reads it at runtime; besides the developer, only the deploy service principal has READ on the scope, so it can create the endpoint. The CI credentials are masked GitLab variables. Nothing secret is in Git, and a test fails if one is committed.
- **Data exposure.** Every user sees all the data, as the brief requires: the tools run as the MCP app, not the user. The data is fictional sales and policy data, with no personal data.
- **Prompts and model.** The model sees questions, instructions and tool results only; it has no tools that write. Its endpoint can be queried by the chatbot's service principal and by the bundle's managers (the deploy service principal and the developer), nobody else.
- **Change control.** Nothing is deployed by hand. Every change passes unit tests, `bundle validate`, a post-deploy smoke test and the evaluation before it counts as done.

## 5. Reliability and operations

| Concern | How it's handled |
|---|---|
| Bad data | Pipeline expectations fail the update on null keys, wrong row counts, parse errors, or a document with no chunks |
| Flaky parsing | Up to three `ai_parse_document` attempts per PDF in one query; CI waits out the pipeline's own retry before deciding |
| A broken deploy | The smoke test asks a document, a table and a decline question; the evaluation fails CI if any brief question is wrong |
| Several users at once | MCP tools run their blocking calls on worker threads (13 questions at once were answered in 10–50 s) |
| Diagnosing a wrong answer | Every question is an MLflow trace with each tool call, its arguments and output |
| Model quality drift | The evaluation runs on every deploy and its history stays in MLflow |

## 6. Cost

Costs are in Databricks Units (DBUs) from Azure Databricks' serverless rates; multiply by the workspace's price per DBU for each SKU (Azure pricing calculator, for the region and plan). The model is billed by Azure AI Foundry per token.

| Item | Rate | Runs | DBUs a month (730 h) |
|---|---|---|---|
| AI Search standard endpoint, 1 unit | 4 DBU/h | Always on, even when idle | 2,920 |
| Two Databricks Apps, Medium (2 vCPU, 6 GB) | 0.5 DBU/h each | Always on | 730 |
| Serverless SQL warehouse (Genie, dashboard) | Per DBU while running | Starts on demand, stops when idle; shared with other workshop users | Usage-based |
| Lakeflow pipeline, serverless | Per DBU while running | Once per deploy, a few minutes | Small |
| Embeddings | Per token | 79 chunks, once per change | Negligible |
| gpt-4.1-nano (Foundry) | Per token | Per question, a few thousand tokens | Small |

The search endpoint is the largest fixed cost, sized for about 2 million vectors while the index holds 79. At production scale it is worth sharing one endpoint across indexes, or using a storage-optimised endpoint. The apps run all the time; for a team used in working hours they could be stopped at night.

Sources: [Azure Databricks serverless pricing](https://learn.microsoft.com/en-us/azure/databricks/resources/pricing), [Databricks Apps compute size](https://learn.microsoft.com/azure/databricks/dev-tools/databricks-apps/compute-size), [AI Search cost management](https://learn.microsoft.com/en-us/azure/databricks/vector-search/vector-search-cost-management).

## 7. Known limits

- **The model.** gpt-4.1-nano sometimes picks the wrong tool or misreads a table (latest evaluation: 32 of 34). The design limits the damage (rules as tables, sources built in code, a tool fallback), and the evaluation measures what's left. A larger model is the single biggest improvement available.
- **One environment.** There is no dev or test workspace; CI deploys straight to the workshop workspace.
- **Static documents.** The ten PDFs are a fixed set; a changed policy needs its reference table updated by hand (ADR 0001).
- **Everyone sees everything.** See Security.

## 8. At production scale on Azure

Larkmoor runs on Azure, and the design already uses Azure Databricks, so the same architecture carries over. What changes is around it.

| Area | Workshop | Production |
|---|---|---|
| Environments | One workspace, one bundle target | Dev, test and prod workspaces as bundle targets; CI deploys to test on merge and to prod on a tag, with the evaluation gating promotion |
| Data in | A volume of CSVs and PDFs | Lakeflow Connect or scheduled jobs from the ERP and sales systems into ADLS Gen2; documents synced from SharePoint; the pipeline scheduled, not run on deploy |
| Documents | Ten static PDFs, rules extracted once | New and changed documents parsed incrementally; a reviewed step (pull request) to update reference tables when a policy changes |
| Identity | Shared reviewer group, all data visible | Entra ID groups synced by SCIM; the MCP tools run on behalf of the user, so Unity Catalog row filters and column masks apply (for example, a region's team sees its region) |
| Network | Public workspace endpoints | Private Link for the workspace and Foundry, IP access lists, and Key Vault-backed secret scopes |
| Model | gpt-4.1-nano by external endpoint | A larger model, chosen by evaluation score and cost per question, behind Mosaic AI Gateway for rate limits, usage tracking and fallback; provisioned throughput if volume justifies it |
| Scale | Medium apps, one search unit | Large app compute or several app instances behind the gateway; search units sized to the index; a dedicated SQL warehouse with auto-stop |
| Monitoring | MLflow traces and evaluation | Traces sampled into production monitoring with scheduled quality checks; alerts on errors and latency from Azure Monitor and system tables; a cost budget per resource tag |
| Continuity | Rebuildable from Git | The same, plus Delta time travel and a documented restore; source data is recoverable from the systems of record |

The same design runs on AWS or Google Cloud with the platform's equivalents: Databricks on that cloud, the model through the external model endpoint from Amazon Bedrock or Vertex AI, object storage in S3 or Cloud Storage, and IAM Identity Center or Cloud Identity in place of Entra ID. Only the bundle's variables and the identity setup change; the pipeline, apps and tools don't.
