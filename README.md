# Larkmoor sales assistant

A chat assistant, MCP server and dashboard that answer Larkmoor Foods' commercial
questions from its company documents and sales data. Everything runs on Databricks
and is deployed only by the GitLab pipeline.

> Status (11 Dec): the data pipeline, reference tables, document search index, Genie Agent, MCP
> server app and chatbot app are deployed by CI, and the chatbot passes CI's document, table and
> decline checks. The AI/BI dashboard is live, and the evaluation set is scored in MLflow after every deploy.

## What's in the repo

| Path | What it is |
|---|---|
| `databricks.yml` | Bundle definition: variables and the single `workshop` target |
| `resources/schema.yml` | The participant schema, created by the bundle |
| `resources/larkmoor_pipeline.pipeline.yml` | Lakeflow pipeline that loads the CSVs, builds the gold tables and parses the PDFs |
| `resources/doc_search.yml` | AI Search endpoint `larkmoor-as1056` and the index `doc_chunks_index` over the documents |
| `resources/larkmoor_genie.yml` | Genie Agent over the gold tables, on the Serverless Starter Warehouse. The deploy service principal needs Databricks SQL access and CAN USE on that warehouse. |
| `src/pipeline/transformations/` | Pipeline SQL: `01_load_tables.sql` (5 source tables, failing on null key columns), `02_gold_sales.sql`, `03_gold_aggregates.sql`, `04_checks.sql` (row counts must match the brief), `05_reference.sql` and `06_policy_checks.sql` (rules from the documents), `07_documents.sql` (PDF parsing and chunking) |
| `resources/apps.yml` | The two apps, `mcp-as1056` and `chat-as1056`, and the MLflow experiment for chatbot traces |
| `src/apps/mcp_server/` | MCP server app: `search_documents` (AI Search over the documents) and `ask_genie` (the Genie Agents API), each result citing its source |
| `src/apps/chat/` | Chatbot app, from Databricks' `agent-openai-agents-sdk` template: MLflow ResponsesAgent on the MLflow agent server, gpt-4.1-nano from the workshop's Azure AI Foundry through a Databricks external model endpoint (`resources/chat_model.yml`), tools from the MCP server. Its instructions are `agent_server/instructions.py` plus `agent_server/answer_rules.md` |
| `scripts/smoke_test_apps.py` | Run by CI after each deploy: asks the chatbot a document, a table and a decline question |
| `resources/dashboard.yml` | AI/BI dashboard, published with the deploy service principal's credentials and shared with reviewers (CAN RUN) |
| `src/dashboard/` | The dashboard: `build_dashboard.py` (two datasets, five filters, 15 widgets) writes `larkmoor.lvdash.json`. It shows net revenue by quarter, region and category, and promotion activity with the policy breaches |
| `src/genie/` | The Genie Agent definition: `build_space.py` (tables, instructions, 8 example SQLs, 8 benchmarks) writes `larkmoor.geniespace.json` |
| `evaluation/` | The evaluation set: `questions.yml` (the brief's 13 questions and 21 more, with checked answers), `scoring.py` (facts and sources checks) and `run_eval.py`, which CI runs after each deploy. It scores the deployed chatbot in MLflow (experiment `larkmoor-eval-as1056`, readable by reviewers) and fails if a brief question is wrong |
| `docs/` | `prd.md` (product requirements), `sad.md` (solution architecture), `project-plan.md` (plan and log of changes), `adr/` (architecture decisions), `findings-documents-and-data.md` (every document figure checked against the data), `methodology-as1056.xlsx` (time log, AI tool usage and decision log), `kickoff-deck/kickoff-deck.pptx` (kickoff deck for Larkmoor's leadership, built by `kickoff-deck/build.py` with the deck skill), `demo-run-sheet.md` (plan for the demo video) |
| `tests/` | Unit tests run in CI (no workspace needed) |
| `.gitlab-ci.yml` | CI: tests on every push; validate, deploy and evaluate on `main` |

## Where it lives

| Item | Value |
|---|---|
| Code and CI | `https://gitlab.sigmoid.com/data-engineering/ai-native-workshop/adithya-t`, the project the workshop organisers created (the brief calls it `larkmoor-assistant-as1056`) |
| Workspace | `https://adb-7405606500222207.7.azuredatabricks.net` |
| Catalog | `ai_workshop`. The brief says `ai_native_workshop`, but the workshop workspace calls it `ai_workshop`. |
| Schema | `ai_workshop.as1056`, owned by the deploy service principal and managed by the bundle (`resources/schema.yml`). It was created by hand once, and the first CI deploy adopts it with `bundle deployment bind`. If you're setting up from scratch, skip the hand step: the bundle creates the schema itself. |
| Source data | The volume `ai_workshop.as1056.larkmoor_data`: `tables/` holds the five CSVs and `pdfs/` the ten documents. The bundle doesn't manage it, and nothing writes to it. **Don't run `bundle destroy`**: it drops the schema, and the data volume with it. |

## Tables built in `ai_workshop.as1056`

| Table | Grain | Used for |
|---|---|---|
| `products`, `stores`, `distributors`, `promotions`, `sales` | as in the CSVs | source data, loaded as-is |
| `gold_sales` | store × product × week, enriched | Genie: revenue and units questions |
| `gold_revenue_quarterly` | quarter × region × category × channel | dashboard |
| `gold_promotions` | one row per promotion, with duration, spacing and actual sales | promotion policy questions |
| `gold_distributor_quarterly` | distributor × quarter | input to rebates |
| `ref_promotion_limits`, `ref_price_ceilings`, `ref_price_endings`, `ref_rebate_tiers`, `ref_product_specs` | as in `src/pipeline/reference/*.csv` | policy rules and product facts from the documents, each row citing document and page |
| `gold_promotion_compliance` | promotion × policy rule | "which promotions broke the policy" (result = Breach) |
| `gold_product_pricing` | product | list price vs category ceiling, and allowed price endings |
| `gold_rebate_quarterly` | distributor × quarter | volume rebate earned (Northline only has an agreement) |
| `gold_product_allergens`, `gold_product_specs` | product (× allergen) | allergens, shelf life, storage |
| `check_source_row_counts` | one row | fails the pipeline if source row counts differ from the brief |
| `ref_documents` | document | the ten PDFs and the titles answers cite them by |
| `doc_parsed`, `doc_elements` | PDF, parsed element | `ai_parse_document` output, including scanned document 08 |
| `doc_chunks` | section within a page, or one table | source of the AI Search index; each chunk starts with "document title, page N, section" |

The index `doc_chunks_index` (on endpoint `larkmoor-as1056`) embeds `chunk_text` with `databricks-gte-large-en` and is synced by CI after every pipeline run. On a fresh setup, CI deploys twice: the index can only be created once the pipeline has built `doc_chunks`.

Policy rules live in `src/pipeline/reference/` as CSVs, each row citing its document and page. To change a rule, edit the CSV and push. `docs/adr/0001-document-rules-as-reference-tables.md` explains why. The chatbot's answer rules are in `src/apps/chat/agent_server/answer_rules.md`.

Calendar rule: a week counts in the month, quarter and year of its `week_start`
(Monday). The financial year is the calendar year.

## The apps

| App | What it does | How to call it |
|---|---|---|
| `chat-as1056` | Answers questions from the documents and the sales data, citing its sources | Its chat page, or `POST https://<chat-app-url>/responses` with `{"input": [{"role": "user", "content": "..."}]}` and a Databricks OAuth token |
| `mcp-as1056` | MCP server with `search_documents` and `ask_genie` | MCP over streamable HTTP at `https://<mcp-app-url>/mcp`, e.g. from Claude Code |

The chatbot calls the MCP server for both tools, so the chatbot and Claude Code use the same tools. The tools run as the MCP app's own service principal, so they answer anyone who can use the apps. `ai-native-reviewers` has CAN USE on both.

### Use the MCP server from Claude Code

The repo's `.mcp.json` registers the server as `larkmoor`. It holds no token: Claude Code runs `scripts/mcp_headers.sh` on each connection, which gets a fresh OAuth token from the Databricks CLI.

1. Log the Databricks CLI in to the workshop workspace once: `databricks auth login --host https://adb-7405606500222207.7.azuredatabricks.net --profile larkmoor`. To use another profile, set `LARKMOOR_DATABRICKS_PROFILE`.
2. Run `claude` in the repo folder. Accept the folder trust prompt and approve the `larkmoor` MCP server.
3. Check it with `/mcp`: `larkmoor` should be connected with 2 tools.
4. Ask, for example: "How quickly must stores be notified of a Class I recall?" (calls `search_documents`), or "What was total net revenue in Q2 FY2026?" (calls `ask_genie`).

The token is yours, so the Apps gateway lets you through only if you have CAN USE on `mcp-as1056`.

## Set up (first time)

1. Install the Databricks CLI (v1.28+) and log in to the workshop workspace:
   ```bash
   databricks auth login --host https://<workshop-workspace-url> --profile workshop
   ```
2. Install the test dependencies and run the tests:
   ```bash
   python3 -m venv .venv && .venv/bin/pip install pytest pyyaml
   .venv/bin/python -m pytest
   ```
3. Check that the bundle is valid (this deploys nothing):
   ```bash
   databricks bundle validate -p workshop
   ```

## Deploy

Deployment happens **only** through GitLab CI. Do not run `databricks bundle deploy` by hand.

1. In GitLab, go to **Settings > CI/CD > Variables** and add these as masked variables:
   - `DATABRICKS_HOST`: the workshop workspace URL
   - `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` (service principal from CloudOps), or `DATABRICKS_TOKEN`

   The deploy service principal is `sp-ai-workspace-deploy`. Its client ID also appears in `databricks.yml` (`deployer_sp`), where it's given CAN_MANAGE on everything the bundle creates. The client ID isn't secret, but the client secret is: it only ever goes in a masked GitLab CI/CD variable, never in the repo, and the test suite fails if one is committed.
2. Push to `main`. The pipeline runs `pytest`, `databricks bundle validate`, `databricks bundle deploy`,
   runs the Lakeflow pipeline, syncs the search index, starts both apps and runs the smoke test.

Merge requests run the tests and the validation step but do not deploy.
