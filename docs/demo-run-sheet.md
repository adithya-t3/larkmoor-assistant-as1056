# Demo video run-sheet

The brief asks for 8 to 12 minutes covering seven things: the architecture, a live run from question to answer (one question needing both documents and tables), the dashboard, an MCP tool called from Claude Code, a GitLab pipeline deploying, one moment where you corrected or overrode the AI, and what you would build next. This sheet plans **11 minutes** in eight parts, with the screen to show, what to say, and the answer to expect.

## Before recording

Do these the same day, so nothing waits or asks for a sign-in on camera.

| # | Do | Why |
|---|---|---|
| 1 | Open the chat page and ask one question, then the dashboard, Genie space and MLflow experiment, in tabs of one browser window | Apps and the SQL warehouse start cold: the first question can take a minute. Signed-in tabs don't ask for SSO on camera |
| 2 | Run `claude` in the repo folder, accept the folder trust prompt and approve the `larkmoor` MCP server, then check `/mcp` shows it connected with 2 tools | The approval prompts happen once; get them out of the way |
| 3 | Push a small change to `main` (for example a line in the plan log) shortly before recording, and note how long it takes | Deploy, pipeline run, app start and the 34-question evaluation take a while. On camera you show it running or just finished, not wait for it |
| 4 | Ask the four chatbot questions below once and check the answers | gpt-4.1-nano varies between runs. If an answer is off, ask it again before recording rather than on camera |
| 5 | Close other tabs, set the browser zoom to 125%, turn off notifications | Readable text in the recording |

## Links

| What | Where |
|---|---|
| Chat page | `https://chat-as1056-7405606500222207.7.azure.databricksapps.com` |
| MCP server | `https://mcp-as1056-7405606500222207.7.azure.databricksapps.com/mcp` |
| Dashboard | Workspace > Dashboards > the Larkmoor dashboard (ID `01f1f56ff39a1b25a70ed961a07826b3`) |
| Genie space | Workspace > Genie (space ID `01f1f22b4fb21428a548f5be16817c50`) |
| Evaluation runs | Workspace > Experiments > `larkmoor-eval-as1056` (experiment `2099940607582332`) |
| Chatbot traces | Workspace > Experiments > `larkmoor-chat-as1056` |
| Pipelines | `https://gitlab.sigmoid.com/data-engineering/ai-native-workshop/adithya-t/-/pipelines` |
| Deck | `docs/kickoff-deck/kickoff-deck.pptx` |

## The run

| Time | Part | Screen | Say |
|---|---|---|---|
| 0:00 to 0:45 | **1. The problem** | Deck slides 2 and 3 | Larkmoor is a $40.9M business whose commercial team answers questions by hand. Some answers are in ten documents, some in the sales data, and the hardest need both: a rule from a policy, applied to the figures. |
| 0:45 to 2:15 | **2. The architecture** | Deck slide 7, then slide 5 | One Databricks workspace, one bundle. A Lakeflow pipeline loads the five tables, builds gold tables, and turns the documents' rules into reference tables, each row citing its page. It parses the ten PDFs, the scanned one included, into an AI Search index. Two tools sit in our MCP server app: document search and Genie. The chatbot uses the same MCP server as Claude Code does, and runs gpt-4.1-nano, as the organisers require. The answer's Sources line is built in code from the tool results, not written by the model. |
| 2:15 to 5:00 | **3. Question to answer** | Chat page, then the trace in MLflow | Ask the four questions below, in order. On the combined one, open its trace in `larkmoor-chat-as1056` and show the two steps: the tool call to Genie and the rows that came back from `gold_promotion_compliance`. |
| 5:00 to 6:15 | **4. The dashboard** | Dashboard | Show the four counters and the quarterly bars. Set **Region = North**: net revenue $23.77M, $776.67K on promotion, 45 promotions, 3 breaches. Say these match SQL on the gold tables, and that the breach count comes from the same compliance table the chatbot uses. |
| 6:15 to 7:30 | **5. MCP from Claude Code** | Terminal, `claude` in the repo | Run `/mcp` to show `larkmoor` connected with 2 tools. Ask: *"Using the larkmoor tools, what was total net revenue in Q2 FY2026?"* Claude calls `ask_genie`, and the answer is US$11,562,551.25 from `gold_sales`. Say the token is fetched fresh on each connection, so none is stored. |
| 7:30 to 8:45 | **6. Pipeline deploying** | GitLab pipelines, then MLflow evaluation run | Open the pipeline from your pre-recording push. Walk the stages: tests on every push; validate, deploy and evaluate on `main`. Nothing reaches the workspace another way. Then open the newest run in `larkmoor-eval-as1056`: 13 of 13 brief questions right, 32 of 34 overall. The job fails if any brief question is wrong. |
| 8:45 to 9:45 | **7. Correcting the AI** | `docs/project-plan.md`, 9 Dec entries | See below. |
| 9:45 to 10:45 | **8. What next** | Deck slide 11, then slide 12 | See below. |
| 10:45 to 11:00 | Close | Deck slide 12 | Every answer names its source, or says it does not know. |

### Part 3: the four questions

| Kind | Ask | Expect | Sources line |
|---|---|---|---|
| Document | Within how many hours must stores be told about a Class I recall? | 4 hours | 08 Returns and recall procedure, page 1 (the scanned PDF) |
| Table | What was Larkmoor's total net revenue in Q2 FY2026? | US$11,562,551.25 | table `gold_sales` (or `gold_revenue_quarterly`) |
| **Both** | Which promotions that started in Q2 FY2026 broke the trade promotion policy, and which rule did each break? | PR-2026-022, Brookfizz Ginger Ale, North: 25% off against a 20% Beverages maximum. PR-2026-028, Oat and Raisin Bars, South: 42 days against a 28-day maximum. Plus the note that the 6-week request rule can't be checked from the data | table `gold_promotion_compliance`, and the trade promotion policy page |
| Decline | Which competitor sells the most kettle chips in the West region? | It says it doesn't have that information | Sources: none |

Say while each answers: the combined answer is the same every run, because the rule was turned into a table in the pipeline, not left to the model (ADR 0001).

### Part 7: correcting the AI

Pick one. The first is the strongest on camera.

1. **The streaming table (9 Dec).** To stop the pipeline re-parsing every PDF, Claude moved parsing to a streaming table. The CI logs you pasted showed the pipeline's retry had stored three failed parses, and a streaming table never re-reads a file: the recall procedure dropped out of search, 70 chunks instead of 79. It was reverted to a materialized view that retries each PDF inside the query, plus a check that fails the update if any document has no chunks. Show the plan-log entry and commit `7845d40`.
2. **The model (10 Dec).** Claude advised keeping a Databricks-hosted Claude. The organisers required gpt-4.1-nano, so you overrode it, then the build adapted: temperature 0, the Sources line built in code, tables returned as plain rows.
3. **The MCP server (8 Dec).** Claude planned the chatbot's tools inside the chatbot app. You required a Databricks MCP server app instead, so the chatbot and Claude Code share one set of tools.

### Part 8: what next

1. **Per-user access.** Today every user sees all data. Run the MCP tools on behalf of the user, so Unity Catalog row filters apply, for example a region's team seeing its region.
2. **A larger model, chosen by evaluation.** The evaluation runs on every deploy, so a larger model can be compared on score and cost per question before switching. The two misses left are nano reading a ranked table.
3. **Dev, test and prod.** Bundle targets per environment, with the evaluation gating promotion to prod.
4. **Policy updates.** When a policy document changes, parse it and open a merge request that updates its reference table, for a person to approve.

## Checklist against the brief

| Brief asks for | Part |
|---|---|
| The architecture | 2 |
| A live run from question to answer, with one question needing documents and tables | 3 |
| The dashboard | 4 |
| An MCP tool called from Claude Code | 5 |
| A GitLab pipeline deploying | 6 |
| One moment where you corrected or overrode the AI | 7 |
| What you would build next | 8 |
| 8 to 12 minutes | 11 minutes planned |
