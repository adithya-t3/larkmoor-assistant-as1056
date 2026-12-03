# Turn document rules into reference tables before answering

Combined questions, such as which promotions broke the trade promotion policy, which products sit above their category's list price ceiling, what rebate Northline has earned, or how much revenue came from products containing peanuts, need rules and facts that live only in the documents. We turn those rules into small reference tables ahead of time. Every row records the document and page it came from. Genie then joins them to the sales tables, so the same question gets the same arithmetic every time. We chose this because a fixed, testable calculation with a source on every row is what lets the commercial team trust a combined answer. Asking the model to read the policy and do the arithmetic at answer time would give results that vary between runs and can't be checked.

## Considered Options

- **Reason at answer time.** The chatbot retrieves the policy page, gets the figures from Genie, and compares them itself. It's the least work to build, but the result for 134 promotions depends on the model getting every comparison right, every time.
- **Reference tables (chosen).** It's more work in the pipeline, but the rules can be checked in tests and the chatbot keeps the required two tools: document search and Genie.

## Consequences

- If a policy document changes, its reference table has to change too. Each row's document and page makes it clear which rows to recheck.
- When a combined answer is given, it cites both the reference table row and the original document page.
