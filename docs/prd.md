# Product requirements: Larkmoor sales assistant

| | |
|---|---|
| Product | A chat assistant, an MCP server and a dashboard for Larkmoor Foods' commercial team |
| Owner | Adithya T (participant `as1056`) |
| Status | Built and deployed in the workshop workspace; this document records what it does and how it is judged |
| Last updated | 11 December 2026 |

Terms such as *net revenue*, *breach*, *qualifying volume* and *declined question* are defined in [`GLOSSARY.md`](../GLOSSARY.md).

## 1. The problem

Larkmoor's commercial team spends hours answering the same questions by hand. Some answers are in company documents: the trade promotion policy, pricing guidelines, a distribution agreement, product specifications. Others are in the sales data. The hardest need both, such as whether a promotion broke the policy, or what rebate a distributor has earned. Today a person finds the rule in a PDF, pulls the figures from the data, and does the comparison themselves. The result is slow, and two people can reach different answers.

## 2. Users

| User | What they need |
|---|---|
| **Commercial team** (category managers, sales, commercial finance) | Fast answers in plain English to everyday questions, with a source they can check before acting on the answer |
| **Analysts** | The same answers from inside Claude, where they already work, so they can combine them with their own analysis |
| **Leadership** | A view of net revenue and promotions they can open without asking anyone |
| **Platform team** | A product they can take over: tested, documented, and released only through CI/CD |

## 3. The questions they ask

Three kinds, plus questions the product must decline. The examples are from the brief; the evaluation set (`evaluation/questions.yml`) has 34 in all.

| Kind | Example | Where the answer is |
|---|---|---|
| Document | What is the maximum discount the trade promotion policy allows on a Snacks promotion? | One page of one document |
| Table | What was Larkmoor's total net revenue in Q2 FY2026? | The sales data |
| Combined | Which promotions that started in Q2 FY2026 broke the trade promotion policy, and which rule did each break? | A rule from a document, applied to the sales data |
| Decline | Which competitor sells the most kettle chips in the West region? | Nowhere: the product must say it doesn't know |

## 4. Scope

### In scope

1. **Chat assistant.** Answers document, table and combined questions in plain English, on a chat page and an API (`POST /responses`).
   - Every answer ends with a Sources line: the document and page, or the table.
   - When neither the documents nor the data hold the answer, it says so and cites nothing.
   - When only part of a question can be answered, it answers that part and names the rest.
   - Rules the data can't check are stated, not guessed: the 6-week request rule (no request dates), and approval for prices above a ceiling (no approvals register).
2. **MCP server.** Two tools, `search_documents` and `ask_genie`, usable from Claude Code. The chat assistant uses the same server, so both give the same answers.
3. **Dashboard.** Net revenue by quarter, region and category; promotion activity and breaches; filters for financial year, region, category, channel and policy check.
4. **Data.** The five source tables loaded as they are; gold tables for questions and the dashboard; the ten PDFs parsed, including the scanned one, and indexed for search.
5. **Delivery.** One Databricks workspace, deployed only by GitLab CI, with tests on every push and an evaluation on every deploy.

### Out of scope

| Out of scope | Why |
|---|---|
| Forecasts, targets met or missed in future periods, or any machine learning model | Not asked for; the data ends in September 2026 |
| Competitor, market share, cost or margin figures | Not in the documents or the data. Such questions are declined |
| Data cleaning or complex data engineering | The data is clean: every row reconciles, and every document figure matches the data (`docs/findings-documents-and-data.md`) |
| Writing back: approving promotions, changing prices | Read-only product |
| Per-user data permissions | Everyone who can use the apps sees all the data, as the brief requires. The SAD describes the change needed for production |
| More than one environment, and a polished visual design | Not required by the brief |

## 5. Requirements

### What it must do

| # | Requirement | How it's met |
|---|---|---|
| R1 | Answer from the documents and cite the document and page | AI Search over `doc_chunks`; every chunk starts with "document, page N, section" |
| R2 | Answer from the data and cite the table | Genie over the gold tables; the tool returns the SQL and the tables it read |
| R3 | Answer combined questions consistently | Policy rules are reference tables joined to the data in the pipeline (ADR 0001), so the same question gets the same arithmetic every time |
| R4 | Say so when it doesn't know | Answer rules, and a Sources line of "none" when no tool result supports the answer |
| R5 | Never call something a breach that the data can't show | The 6-week rule is "Cannot check", and prices above a ceiling are "approval unknown", in the tables themselves |
| R6 | Same tools in Claude | The chatbot calls the MCP server; nothing is duplicated |
| R7 | Dashboard with at least one filter | Five filters across two datasets |

### How well it must do it

| # | Requirement | Target |
|---|---|---|
| N1 | Correctness on the brief's 13 questions | 13 of 13 on every deploy, or CI fails |
| N2 | Correctness on the wider evaluation set | 90% or more of 34, reported on every deploy |
| N3 | Time to answer | Document questions within 20 s; table and combined questions within 60 s |
| N4 | Several users at once | Correct answers with 4 or more questions in flight |
| N5 | Access | Only people granted CAN USE on the apps; no secrets in Git |
| N6 | Releases | Only through GitLab CI; nothing deployed by hand |

## 6. How success is measured

Every deploy from `main` runs the evaluation set against the deployed chatbot and logs the scores to MLflow (experiment `larkmoor-eval-as1056`). Each answer gets two checks: are the expected facts there, and does the Sources line cite what it should (or "none" for a decline)?

| Measure | Target | Latest run (11 Dec, commit `cd2764a`) |
|---|---|---|
| Brief questions correct | 13 / 13 | 13 / 13 |
| All questions correct | 90% | 32 / 34 (94%) |
| Table questions | 90% | 100% |
| Combined questions | 90% | 100% |
| Document questions | 90% | 92% (11 / 12) |
| Correct declines | 100% | 75% (3 / 4) |
| Answer time | N3 | 10–50 s with 4 questions at once (measured 11 Dec) |

The two misses in the latest run are logged with their causes in `docs/project-plan.md`: one answer read the wrong row of a table, and one decline added related figures it didn't need.

In use, the measures that would matter to Larkmoor are the hours the commercial team no longer spends on these questions, and how often an answer is wrong when someone checks its source. The second can be tracked from the traces the chatbot already records.

## 7. Assumptions and constraints

- **Model.** The organisers require gpt-4.1-nano from the workshop's Azure AI Foundry, reached through a Databricks external model endpoint. It's small and fast but reads tables less reliably than larger models, so the product does in code what the model was getting wrong: the Sources line is built from the tool results, and the 6-week caveat is added whenever the compliance table is used.
- **Data range.** The sales data covers the weeks of 6 January 2025 to 28 September 2026. Questions outside that range are declined.
- **Documents are static.** If a policy changes, its reference table has to be updated too (ADR 0001).
- **Shared workspace.** Everything lives in the schema `ai_workshop.as1056`. The catalog, the SQL warehouse and the reviewer group are managed by the workshop admins.

## 8. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| The model misreads a table or picks the wrong tool | A wrong answer with a correct-looking source | Evaluation on every deploy; sources built in code so a reader can check them; rules turned into tables (ADR 0001) |
| A policy document changes | Combined answers use the old rule | Every reference row cites its page, so the rows to recheck are known |
| Reviewer access depends on grants outside the bundle | Reviewers can't use Genie directly | The dashboard runs with embedded credentials; the chatbot and MCP server use their own service principals |
| PDF parsing fails on a page | A document is missing from search | Three parse attempts in the pipeline, and a check table that fails the update if any document has no chunks |
