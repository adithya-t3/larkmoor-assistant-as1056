# Project plan

Delivery date: **Tuesday 15 December 2026**. Planning started on 30 November, which leaves about two working weeks, half of the brief's four.

## Build order

The end-to-end skeleton comes first. Every later piece goes out through the same GitLab pipeline, so deploying through CI must work before anything else is built on it.

| Dates | Milestone | Done when |
|---|---|---|
| 3–4 Dec | **Skeleton** | The repo is on GitLab, CI variables are set, and a push to `main` deploys the bundle and runs the pipeline in the workshop workspace. |
| 5 Dec | **Data pipeline** | The five tables and the gold tables load from the shared volume. Row counts match the brief: sales 165,984, products 40, stores 60, promotions 134, distributors 6. |
| 6–7 Dec | **Document index and Genie** | All ten PDFs are parsed, including scanned document 08. Chunks keep the title and page, and the search index is built. The Genie Agent has table and column descriptions and example queries. |
| 8–9 Dec | **Chatbot** | The agent app answers the brief's document, table and decline examples, and every answer cites its sources. |
| 9–10 Dec | **Reference tables** | The four policy-rule tables are extracted, checked against their pages and loaded (ADR 0001). The four combined questions are answered correctly. |
| 10–11 Dec | **MCP server and dashboard** | Both tools work from Claude Code. The dashboard shows net revenue by quarter, region and category, plus promotion activity and a filter. |
| 11–12 Dec | **Evaluation** | The evaluation set (the brief's 13 questions plus about 20 more) is scored in MLflow after every deploy from `main`. |
| 13–14 Dec | **Documents and video** | README, PRD, SAD, ADRs, kickoff deck, methodology workbook and demo video are done. |
| 15 Dec | **Submit** | Everything is shared with `ai-native-reviewers` and the submission form is sent. |

## If we fall behind

Cut in this order:

1. Polish on the dashboard
2. The evaluation questions beyond the brief's 13
3. Deck slides beyond the required 8

Never cut:

- Deploying only through CI
- Tests
- The README
- Answers that cite their sources
- Correct declines

## Decisions

- **Reference tables.** We extract four policy-rule tables:
  - Maximum promotion discount and mechanic rules by category (document 02)
  - List price ceilings by category (document 03)
  - Northline's rebate tiers (document 04)
  - Ingredients and allergens per product (document 07)

  More are added only if the evaluation set shows a gap.
- **How they're made.** Claude extracts each table once from the parsed pages, a person checks every row against its page, and the result is committed as a CSV with document and page columns. Every row corrected by hand is logged in the methodology workbook's Decision Log.
- **Discrepancies.** A document figure and a table figure count as a discrepancy only when they differ by more than the document's own rounding.
- **When the evaluation runs.** Unit tests block a merge. The evaluation runs against the deployed app after each deploy from `main`, and the pipeline fails if any of the brief's 13 questions or the decline example is wrong. The extra questions are reported but never fail the pipeline.
- **Who can see what.** Every user of the app sees all the data, as the brief requires. Access is limited to `ai-native-reviewers`, and the SAD describes per-user access as the change needed before a real takeover.
- **Workshop workspace only.** Nothing is built or deployed against a personal workspace, since it has none of the data and proves nothing.
- **Data checks on load.** The pipeline update fails if a key column is null or if any source table's row count differs from the brief.
- **Promotion compliance.** A `gold_promotion_compliance` table holds one row per promotion and policy rule, saying whether the rule passed or failed and citing its document and page. Genie answers "which promotions broke the policy" by selecting failed rows. The table is built once document 02's rules are extracted.
- **Reference CSVs.** These live in `src/pipeline/reference/`, are committed to git (the only CSVs that are), and are loaded from the bundle's own files.
- **Access.** Reviewers get access per resource at the level the brief asks for, not bundle-wide. The CI service principal gets CAN_MANAGE once CloudOps provides it.
- **Policy checks (round 4).**
  - Check three promotion rules: discount, duration, and one at a time. Mark the 6-week request rule "Cannot check".
  - Rebate tiers include their lower bound.
  - Prices above a ceiling are reported as "approval unknown", never as breaches.
  - Price endings are checked, and the price-ladder rule is skipped.
  - Discrepancies are handled by an agent instruction only (`src/apps/chat/agent_server/answer_rules.md`).
- **Reference tables status.** Claude drafted all five CSVs on 3 Dec, and a script checked the product specs against document 07's text. **Each row still needs checking by hand against its cited page.** Log every correction in the Decision Log.
- **Document index and Genie (round 5, 7 Dec).**
  - Our own AI Search endpoint, `larkmoor-as1056` (STANDARD). Decided 7 Dec: we keep it unless the organisers give a shared endpoint. Then the index moves there (one line in `resources/doc_search.yml`, plus removing our endpoint) and is rebuilt, which takes about 15 minutes.
  - Embeddings from `databricks-gte-large-en`, computed by Databricks.
  - One chunk per section within a page, each table a chunk of its own, and every chunk starting with "document title, page N, section".
  - A Delta Sync index on the `doc_chunks` materialized view, synced by CI after each pipeline run.
  - Genie over the 9 gold tables, with one text instruction, 8 example SQLs and the brief's T1-T4 and C1-C4 as benchmarks. Column descriptions come from the tables' own comments.
  - Genie runs on the existing Serverless Starter Warehouse, `7bbe2fca8b4e88bd`.
- **Chatbot and MCP server (round 6, 8 Dec).**
  - The chatbot is built from Databricks' `agent-openai-agents-sdk` template, as the brief requires: MLflow ResponsesAgent on the MLflow agent server.
  - It first ran on `databricks-claude-sonnet-5-5`. On 10 Dec it moved to gpt-4.1-nano (see the 10 Dec entry below).
  - The two tools live in our own MCP server app, `mcp-as1056`, and the chatbot calls them over MCP (option A). The chatbot and Claude Code use the same tools, and the MCP server moved ahead of the chatbot in the build order.
  - Tool results carry their source, and the instructions require a "Sources:" line on every answer.
  - No stored memory: the chat page sends the conversation with each message.
  - The MCP app's service principal holds the data access. The chatbot's only needs the model and CAN USE on the MCP app.
  - Tool calls are traced to an MLflow experiment.
  - CI asks the chatbot a document, a table and a decline question after every deploy. The full evaluation set comes later.
  - The chat page is the template's own. Design-system styling is an optional extra, done last if there's time.
- **MCP client.** The MCP server is built and demonstrated from Claude Code. The README lists connecting from the Claude desktop app as a possible next step.

## Waiting on others

- **Workshop admins:** `ai-native-reviewers` needs USE CATALOG on `ai_workshop` and CAN USE on warehouse `7bbe2fca8b4e88bd` to use Genie. Neither is ours to grant, and on 7 Dec the catalog only granted `sg-ai-workshop-users` (all privileges) and `account users` (browse).
- **Workshop organisers:** they may name a shared AI Search endpoint. Their 7 Dec reply was about the SQL warehouse: use the existing Serverless Starter Warehouse for Genie, not a dedicated one, to keep costs down. We already do.

## What changed along the way

- **30 Nov:** the delivery date was set to 15 December, not four weeks after the workshop.
- **3 Dec:** the workshop workspace has no `ai_native_workshop` catalog, so the bundle now targets `ai_workshop`. The `as1056` schema didn't exist, so the bundle now creates it on deploy rather than it being made by hand. The shared data volume isn't visible yet, and we've asked the workshop admins about it.
- **3 Dec:** the code lives in the workshop GitLab group, as the brief requires. That's where CI runs and where reviewers look. A GitHub repo (`adithya-t3/larkmoor-assistant-as1056`) is kept as a second remote, with no CI.
- **3 Dec:** `ai_workshop.as1056` was created by hand, not by the first CI deploy. This is the one manual step. Ownership then passed to the deploy service principal (`sp-ai-workspace-deploy`) so CI can manage it. The first CI deploy adopts it into the bundle with `databricks bundle deployment bind`; later deploys skip that step.
- **3 Dec:** the data pack is in `ai_workshop.as1056.larkmoor_data` (in our schema, not a shared volume). The CSV headers match the pipeline's column names, and the row counts match the brief. In every sales row, net revenue equals gross minus discount. FY2025 net revenue is $40,868,028.17, which agrees with the brief's "about $40.9 million". One Genie column comment was wrong: the online channel is called `E-commerce`, not `Online`.
- **3–4 Dec, first CI runs:**
  - The first run was blocked until the gitlab.com account was verified.
  - The next one failed with `invalid_client`. The service principal's secret tested fine locally, so the cause was the GitLab variable values.
  - CI is now pinned to `oauth-m2m`, so sign-in errors name their cause.
  - The first real deploy created the pipeline, then failed because `ai-native-reviewers` doesn't exist in the workspace. The reviewer grant on the pipeline was dropped, since the brief only asks for reviewer access on the apps, Genie and dashboard.
  - The developer now gets CAN_MANAGE, because otherwise only the service principal can see what CI creates.
- **4 Dec, milestones met:**
  - **Skeleton** and **Data pipeline** are done, and **Reference tables** are done early. The first full CI deploy (commit `47a182f`) bound the schema, deployed and ran the pipeline.
  - All 20 tables are built in `ai_workshop.as1056`, and the row-count checks pass.
  - Read-only queries on the deployed tables match all 12 checked answers in `docs/findings-documents-and-data.md`. These include document 05's audit (5 breaches in Q3 FY2026) and the four combined questions.
  - Next: the document index and the Genie Agent.
- **4 Dec, repo moved to the workshop GitLab group:**
  - The code now lives at `gitlab.sigmoid.com/data-engineering/ai-native-workshop/adithya-t`, as the brief asks. The organisers created that project.
  - The gitlab.com project is kept as the `gitlab-com` remote, with the first CI runs in its history.
  - Its CI/CD variables are set and a reviewers group has Reporter access.
  - The first pipelines waited for a runner. Untagged jobs run on the shared `vm-gitlab-runner` runner, so no `tags:` were needed. Pipeline 7476 deployed successfully.
- **7 Dec, document index built, Genie defined:**
  - The pipeline parses all ten PDFs with `ai_parse_document`, including scanned document 08. A read-only dry run on the warehouse gave about 80 chunks, each citing its document and page.
  - The search endpoint and index are in `resources/doc_search.yml`. CI creates the index once `doc_chunks` exists, then syncs it after every pipeline run.
  - The Genie definition is in `src/genie/`. All 8 benchmark queries return the expected answers from `docs/findings-documents-and-data.md` when run on the deployed tables.
  - The workspace admins gave the deploy service principal Databricks SQL access and CAN USE on the warehouse, so Genie deploys with everything else. Reviewer access waits for `ai-native-reviewers`.
- **7 Dec, milestone met: Document index and Genie.**
  - CI deployed commit `4000da2` and passed, taking the fresh-setup path: deploy, run the pipeline, deploy again.
  - `doc_chunks_index` is online with 79 chunks. Test searches for the Class I recall time and the Beverages maximum discount found the right page and section (08 p1 "3. Recall classes", 02 p2 "3.1 Maximum discount").
  - Genie's benchmark evaluation scored 8 of 8 on the brief's T1–T4 and C1–C4.
  - Next: the chatbot app.
- **7 Dec, reviewers:** the organisers created `ai-native-reviewers` in the workspace. The bundle now grants it USE SCHEMA and SELECT on `ai_workshop.as1056` and CAN RUN on the Genie Agent. The apps and dashboard get their grants when they're built.
  - The first deploy of this stopped: the CLI wanted to recreate the search index because `columns_to_sync` is set in the bundle but the index API never returns it. Dropping the field (`doc_chunks` holds only the six columns we want) fixed it, checked with `bundle plan` against CI's own deployment state.
- **8 Dec, MCP server and chatbot built:**
  - Both apps ran locally against the workshop's model, index and Genie before any deploy. They answered the brief's recall question (4 hours, 08 p1), T1 ($11,562,551.25) and C1 (PR-2026-022 and PR-2026-028, with the 6-week rule marked as uncheckable), and declined X1. Every answer had a Sources line.
  - The MCP server uses the official MCP Python SDK rather than `fastmcp`. The chatbot's MCP client (`databricks-openai`) needs `mcp` below 2, and current `fastmcp` releases don't work with it.
- **8 Dec, first deploy of the apps (commit `6e28775`):**
  - Both apps started. The MCP server answers `/health` and lists its two tools.
  - The chatbot returned HTTP 500 on every question, and the CI smoke test failed. A local chatbot calling the deployed MCP server works, so the failure is in the chatbot's own connection to the MCP app, most likely its token being rejected. The template's error handling missed this kind of failure, so it never logged why. The chatbot now catches it, replies that its tools are unavailable, and logs the MCP server's `/health` status for its own credentials.
  - The MCP app's tools can't read the data yet (see Waiting on others).
  - `src/apps/chat/uv.lock` now pins the chatbot's dependencies. The app had been resolving them at every start.
- **9 Dec, MCP data access and the chatbot's MCP URL:**
  - The admins granted the MCP app's service principal USE CATALOG on `ai_workshop`. Called on the deployed MCP server, `search_documents` found the Class I recall table (08, page 1) and `ask_genie` answered Q3 FY2026 net revenue from `gold_sales`.
  - Commit `e5ec0f5` deployed: the chatbot now replies "tools unavailable" instead of a 500, and its log showed the real cause. `LARKMOOR_MCP_URL` reached the app empty (the probe asked for a bare `/health`), even though the bundle state holds the full URL from `${resources.apps.mcp_app.url}`. The bundle now passes the MCP app's name (`LARKMOOR_MCP_APP`) and the chatbot looks its URL up at runtime, logging it.
  - A CI run then failed in the pipeline: `ai_parse_document` returned a service-side error ("image decoding server is not configured") for `08-returns-and-recall-procedure.pdf`, which parsed cleanly minutes later. CI now retries a failed pipeline update once (commit `647916e`).
  - With the right URL, the chatbot's call got HTTP 302 to the Databricks login page. The Apps docs say another app's token is accepted only on `/api/` routes, and our server served `/mcp` and `/health`. The MCP server now also serves `/api/mcp` and `/api/health`, and the chatbot uses `/api/mcp`.
  - The next CI run hit the same parse error on another PDF (`10-packaging-and-sustainability-commitments.pdf`), and the CI retry was refused because the pipeline had already started its own retry. Two changes: PDFs are now parsed by a streaming table, `doc_parsed_files`, so each file is parsed once and kept (it replaces the materialized view `doc_parsed`, which re-parsed all ten every run); and CI runs the pipeline through `scripts/run_pipeline.sh`, which waits out the pipeline's own retry and tries up to 3 runs.
  - On `/api/mcp` the chatbot got HTTP 401 instead of the login redirect. The chatbot's service principal was missing from the MCP app's permissions: the bundle's permission list for the MCP app replaces the whole list on deploy, removing the CAN USE the chatbot's app resource grants. The MCP app's permissions now name the chatbot's service principal (CAN USE).
  - The streaming table was a mistake. The pipeline's own retry (`RETRY_ON_FAILURE`) completed with three PDFs stored as failed parses, 08 (the recall procedure) among them with no text, and a streaming table never re-reads a file: `doc_chunks` fell to 70 chunks from 9 documents. Reverted to the materialized view `doc_parsed`, which now tries `ai_parse_document` up to three times per PDF in the same query (all ten parsed on the first test), plus a check table, `check_documents_chunked`, that fails the update if any document has no chunks, so a bad run can't reach the search index.
  - Commit `7845d40` deployed: all ten documents back (79 chunks), and the chatbot answered the recall question ("within 4 hours", citing 08 page 1). Genie questions failed: the Genie space's bundle permission list had also replaced the CAN RUN the MCP app's resource grants. The Genie space's permissions now name the MCP app's service principal too.
  - Commit `3ac02dc`: CI passed end to end, smoke test included. The chatbot answers the recall question (4 hours, 08 page 1), Q2 FY2026 net revenue (US$11,562,551.25, `gold_sales`) and declines the competitor question. Lesson: a bundle `permissions` list replaces the resource's whole list on every deploy, so any grant an app resource makes on a bundle-managed resource must be listed there too.
- **9 Dec, MCP server from Claude Code:** the repo's `.mcp.json` registers `mcp-as1056` as `larkmoor`, with `scripts/mcp_headers.sh` as its `headersHelper`: Claude Code fetches a fresh Databricks OAuth token on each connection, so no token is stored. Claude Code sees the server; it needs a one-time folder trust and server approval in an interactive session before the demo.
- **10 Dec, chatbot model:** the brief asks for a Databricks-hosted Claude, but the workshop's Foundry portal only offers gpt-4.1-nano. Asked about it, the organisers replied: "We have to use nano only". So the chatbot moves to gpt-4.1-nano. It goes through a Databricks external model endpoint, `larkmoor-chat-model-as1056` (`resources/chat_model.yml`), which calls the organisers' Foundry v1 endpoint (OpenAI-compatible, `…services.ai.azure.com/openai/v1`) with the deployment name as the model, so the agent code, the app's own authorization (CAN QUERY via an app resource) and MLflow tracing stay as they were. The Foundry key is in the Databricks secret scope `larkmoor-as1056` (key `foundry-key`), which the deploy service principal can read. Risk: a much smaller model may cite, decline and combine sources less reliably than Sonnet; the smoke test and the brief's combined questions are re-checked after the switch.
  - First run on nano (commit `76d8185`): the smoke test passed, and all 12 of the brief's questions had the right facts, checked against the gold tables and document chunks; X1 was declined. The weak spot was the Sources line: D1 cited the Snacks plan instead of the trade promotion policy, several citations dropped the document number (the answer rules' own example lacked it), some Sources lines carried filler, and C1 left out the 6-week-rule caveat. Combined questions took 80 to 126 seconds. The instructions now give the exact Sources format with an example, and require the 6-week caveat on every breach answer.
  - The second run (commit `947cf3a`) was mixed: some citations improved, but D4 was wrongly declined, D1 gained an invented detail, and C1 still lacked the caveat. Answers varied run to run, so rewording alone wasn't converging. Two code changes: the agent runs at temperature 0, and the Sources line is built in code (`agent_server/sources.py`) from the tool results, with tables from Genie calls that returned rows, and document pages whose text holds a number the answer repeats (at most two pages). Nano no longer writes the line.
  - Third run (commit `c2203d2`): Sources lines came out clean, and D2, D3, T1, T3, C2 and X1 were exactly right, but three problems remained. Genie's table list included the query's own WITH names (`ranked_regions`); D1 said 30% and got page 2 cited only because the answer said "page 2"; D4 was declined again. Search did return the right pages for D1 and D4: nano misread the HTML tables in them. The MCP server now returns tables as plain rows ("Purchase driver: Taste; Share of shoppers: 71%") and leaves WITH names out, and page/section numbers no longer count when matching pages.
  - Fourth run (commit `ddc3459`): 11 of 13 right, with clean citations; D1 is now 25% from page 2. D4 was still declined: nano searched only "2026 consumer research", and the purchase-driver page ranked 7th of the 5 results asked for. Search now returns 8 results by default, and the tool description asks for the question's own key words. C1 missed the 6-week caveat for the fourth time, so the code now adds it to any answer that used `gold_promotion_compliance` without mentioning the rule.
  - 11 Dec, fifth run (commit `0ca3cc9`): C1 now carries the 6-week caveat, and D1, T2, T4, C2, C3 and C4 were right. But D2, D3, T1, T3 and X1 were declined and D4 returned HTTP 500: with 13 questions at once, the chatbot's MCP tool calls timed out after 120 s. The MCP SDK runs a plain `def` tool on the server's event loop, so each Genie call (15-30 s) blocked every other request. Asked one at a time, D3 and T1 were right in 5 s and 19 s. The tools are now async and run the SDK calls on worker threads.
  - Sixth and seventh runs (commit `af835f1`), 13 questions at once: answers came back in 10-50 s instead of 180+. The sixth run got 12 of 13 right; D4 now answers Taste, 71%. T1 was declined once after 132 s with no error in either app's log, and was right alone (18 s) and in the seventh run, which got all 13 right. T4 once cited two unrelated document pages: its pack sizes (300 g, 250 ml) matched numbers on those pages.
- **11 Dec, dashboard:** `resources/dashboard.yml` deploys an AI/BI dashboard built by `src/dashboard/build_dashboard.py`, the same way the Genie space is built. It has two datasets: revenue from `gold_revenue_quarterly`, and promotions from `gold_promotions` with breaches from `gold_promotion_compliance`. It shows four counters (net revenue, net revenue on promotion, promotions started, policy breaches), net revenue by quarter by category and by region, promotions by quarter and mechanic, promotion revenue by policy check, and a promotions table. Five filters: financial year, region and category on both datasets, channel on revenue, policy check on promotions. Quarters are labelled "FY2025 Q1" so they sort in time order. It runs with embedded credentials, so reviewers with CAN RUN see the data without grants on the catalog or warehouse. The dataset SQL was run on the warehouse before the first deploy: 7 quarters, $74,249,713.67 in total, 134 promotions, 8 breaches.
  - First deploy: the counters, filters and table were right, but the bar charts stacked all seven quarters into one bar: the x axis used an `ordinal` scale, which ignores text labels. With a `categorical` axis sorted in natural order (commit `671e810`) each chart shows FY2025 Q1 to FY2026 Q3. Checked in the browser with Region = North: net revenue $23.77M, on promotion $776.67K, 45 promotions, 3 breaches, all matching SQL on the gold tables.
- **11 Dec, evaluation set:** `evaluation/questions.yml` holds the brief's 13 questions and 21 more: 8 document, 6 table, 4 combined and 3 decline questions. Every expected answer was checked against the gold tables or its document page. `evaluation/run_eval.py` asks the deployed chatbot each one through `/responses`, four at a time, and scores it with `mlflow.genai.evaluate`. There are two code-based scorers (`evaluation/scoring.py`): the expected facts appear, and the Sources line cites the expected page or table, or says "none" for a decline. The run is logged to the bundle experiment `larkmoor-eval-as1056`, with metrics by question kind and a results table. CI runs it after each deploy from `main` and fails if a brief question is still wrong after one retry; the other 21 are reported only. A dropped connection is retried once, since it says nothing about the answer.
  - Dry run against the live chatbot before the first CI run: 29 of 34. Two failures were dropped connections from this machine (the app logged only successes), and one was a wrong expected answer (C5 named the right promotions by product, not ID). Two are real chatbot errors: D9 declined the net promoter score question, which is answered on 09 p2, and X3 answered "$0.00" for FY2023 instead of saying the data starts in January 2025.
  - First CI run (commit `eb2e277`, MLflow run `3f351840565448bea1836aa7d6fcfa13`): 32 of 34, all 13 brief questions right with none needing a retry. Tables and combined questions were all right; documents 11 of 12; declines 3 of 4. The two wrong are D9 and X3, the same errors as the dry run.
  - Causes, from the tool calls: for D9 nano asked Genie only, Genie said its tables have no survey data, and nano declined without searching the documents. For X3 Genie wrapped the empty FY2023 sum in `COALESCE(…, 0)` and returned US$0.00 as a result row. Fixes:
    - The `ask_genie` tool description sends survey results (purchase drivers, awareness, net promoter scores) to `search_documents`.
    - The answer rules say to try the other tool before declining.
    - The Genie instruction gives the data's range and forbids returning 0 for a period outside it.
    - Every Genie result now carries `data_covers`.
  - Next run (commit `059dbac`, MLflow run `8dd1c2d80bec49aab75af7c7e9d4e72e`): 30 of 34, and the job failed. X3 now declines ("the sales data only covers from FY2025 Q1 to FY2026 Q3"). D9 still went to Genie only: the description and rule didn't change nano's tool choice. C1 named the two breaching promotions by product instead of ID, which the expected answer didn't allow. C8 (said the wrong products) and X4 (gave figures instead of declining) were right in the previous run, so they vary between runs.
  - Fixes: `ask_genie` now runs a document search itself when Genie can't answer from the tables (it returns no SQL), and returns those results with the Genie answer, so the Sources line can cite the page. An expected fact can now be any of several names, so C1 accepts either the promotion ID or the product.
  - Next run (commit `cd2764a`, MLflow run `6e96c4cab472483791481d1bc9a92d3e`): 32 of 34, all 13 brief questions right, and the job passed. Tables and combined questions were all right. D9 now reaches the right page through the fallback (09 p2), but nano picked the wrong brand: Larkmoor Kitchen, 24, instead of Puffwick, 18, the lowest in the table. X4 says the documents don't give a market share, then adds Snacks figures from the documents, so it isn't a clean decline.
