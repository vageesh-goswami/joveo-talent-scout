# Talent Market Scout architecture

## Graph and state

An explicit LangGraph `StateGraph` separates intake, clarification, planning, tool calling, classification, broadening and reporting. Conditional edges decide whether to pause and whether to broaden. The model interprets the request, suggests title variants, chooses allowed Adzuna tool calls and classifies ads. Python controls budgets, deduplicates ads and computes statistics. Pydantic validates model responses and defines the final brief before either export is rendered.

| State fields | Purpose |
| --- | --- |
| `request`, `as_of` | Original request and fixed date for recency calculations |
| `intake`, `clarification` | Normalized role, geography, preferences, open questions and recorded answers |
| `plan`, `broadenings` | Allowed search titles, geography, initial age window, sample goals and retry count |
| `searches`, `postings` | Query audit and unique ads across search passes |
| `classifications` | Relevance and verified skills by ID, retained across passes to avoid duplicate work |
| `stop_fetching`, `warnings` | Provider stop signal and degradation details for the reader |
| `brief` | Validated final data shared by the JSON and Markdown exports |

## Clarification and evidence

The clarification node calls `interrupt()` with one to three questions. An in-memory checkpointer preserves the state, and the UI or CLI resumes with `Command(resume=answer)` using the same thread ID. The node records the answer and returns to intake. After two unresolved answers, the graph returns a brief with unresolved questions and no search results.

Before the first fetch, a second interrupt presents the proposed plan. Approval can edit the titles, location, initial date window, target and evidence minimum. The graph validates the edits, then searches the approved geography. Thin searches can widen to 60 and 90 days. LangGraph’s `Send` API distributes new ads in batches of 25 across up to three concurrent workers. Their results merge by posting ID before the next routing decision. A malformed structured response gets one retry. The report records evidence IDs for insights, plus advertiser and skill counts, disclosed-pay coverage and annual salary quartiles. Confidence thresholds reflect the count and coverage behind an observation.

## Where it fails

A public job API provides partial coverage and description snippets. Two ads for one job can survive deduplication if their identifiers and text differ. Model relevance can miss a close title or a role constraint hidden beyond the snippet. The salary period is sometimes unclear. The report omits ambiguous nonannual amounts and documents how it handles unlabeled values. The hiring outlook is an estimate from advert activity. Rate limits and rejected credentials stop fetching and retain any results already gathered.

## What I would add next

I would evaluate relevance, skill extraction and salary normalization against a labeled sample of real ads. I would then add persistent checkpoints and an approved source of candidate supply or time-to-fill data to calibrate the hiring outlook.
