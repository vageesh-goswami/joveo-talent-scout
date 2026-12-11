# Talent Market Scout

[Open the research desk](https://joveo-talent-scout.vercel.app)

Talent Market Scout turns a hiring request into a brief about job demand, advertised pay and commonly requested skills. It can ask for missing details, then continue the same run after the user replies. The output includes hiring recommendations, evidence IDs, source links and a search audit.

## Quick start

Use Python 3.12 or 3.13. Run the commands from this project directory.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m scout "Data Analyst, Bangalore" --demo
python -m scout "Engineer, Texas" --demo --out output/ambiguous
```

In the second run, answer **Mechanical Engineer, Austin, Texas, USA.** Each run saves `brief.md` and `brief.json`. Offline mode supports these two scenarios with synthetic listings and scripted model responses. It uses the same graph, tool invocation, checkpoint and reporting code as live mode. See the generated [clear sample](samples/clear/brief.md) and [clarification sample](samples/ambiguous/brief.md).

To open the custom research desk, run `python -m uvicorn app:app --port 8518`, then open `http://localhost:8518`. Choose an offline demo or live research, describe the role and location, and review the proposed plan. Approve it to fetch postings. The brief library includes two historical live examples and up to six briefs saved in the current browser. Each brief has JSON and Markdown exports.

The FastAPI service serves HTML, CSS and JavaScript directly. On Vercel, set `SCOUT_SESSION_SECRET` to a random secret shared by all instances. Paused requests carry a signed, 24-hour snapshot so a different instance can resume the same LangGraph thread. API credentials stay on the server. In the CLI, type `approve` to accept a plan or enter a JSON object with edited fields.

The production site is deployed from the linked Vercel CLI project. Run `vercel deploy --prod` after updating the application.

## Live data

Copy `.env.example` to `.env`. Fill in an OpenAI API key, an Adzuna app ID and an Adzuna app key. `OPENAI_MODEL` defaults to `gpt-4.1-mini`. Use a model that supports tool calling and structured outputs. The local environment file is ignored by Git.

For the NVIDIA-hosted configuration, set `OPENAI_API_BASE=https://integrate.api.nvidia.com/v1`, set `OPENAI_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b`, and put your NVIDIA API key in `OPENAI_API_KEY`. Both configurations use the same Adzuna credentials.

```powershell
Copy-Item .env.example .env
python -m scout "Data Analyst, Bangalore" --out output/live-clear
python -m scout "Engineer, Texas" --out output/live-ambiguous
```

The live path sends the hiring request and retrieved snippets to the configured model provider. Adzuna details are documented in its [search reference](https://developer.adzuna.com/docs/search) and [terms of service](https://developer.adzuna.com/docs/terms_of_service). Check the source terms before publishing listing data or using the app commercially.

## Workflow

```mermaid
flowchart TD
    A[Intake] -->|Needs details| B[Pause for clarification]
    B -->|Resume on same thread| A
    A -->|Clear request| C[Plan]
    A -->|Still unclear after two answers| G[Build brief]
    C --> P[Pause for plan approval or edits]
    P -->|Approved| D[Fetch with search_jobs tool]
    D --> E[Send parallel batches of 25 and merge results]
    E -->|Below 25 relevant ads and retry available| F[Broaden search]
    F --> D
    E -->|Enough evidence, retry cap, or provider stop| G
```

The first search defaults to a 30-day window. Up to two broadenings expand it to 60 and 90 days and admit more equivalent titles. Each pass defaults to a target of 60 newly collected ads and allows up to six pages of at most 50 ads. Relevance is evaluated before the graph decides whether to broaden. LangGraph dispatches batches with `Send` and merges results by posting ID before deciding whether to broaden. A run allows three concurrent operations. Structured responses that fail parsing or Pydantic validation get one retry. Dates, pay statistics and aggregate counts are computed in Python from the evaluated records.

Confidence uses the number of observations behind each finding and coverage where applicable. **High** requires 25 observations and at least 50% coverage. **Medium** requires 10 and at least 20%. Other findings are **Low**. Demand counts the relevant sample. Compensation uses comparable pay rows divided by relevant ads. The skill insight uses the leading skill’s count and share.

## Known limitations

- Counts describe the collected Adzuna sample, which may include reposts and agency ads. Overlapping provider totals are retained in the query log for context.
- Adzuna descriptions are snippets. The model may miss role details or skills, especially remote arrangements. Every reported skill must occur in the underlying snippet or title.
- Pay excludes predicted amounts, ambiguous pay periods and other currencies. Hourly pay uses 2,080 hours per year. Single amounts are treated as point observations. Unlabeled provider amounts of at least 1,000 are treated as annual when the snippet gives no conflicting period. The comparison may miss legitimate ranges or retain some misclassified amounts.
- The hiring outlook is a heuristic about posting activity. It has no applicant supply, time-to-fill or applicant conversion data. Competitive is the default when the evidence is inconclusive.
- The CLI uses an in-memory checkpointer. The web app restores signed checkpoints between HTTP requests. Browser storage holds paused requests and downloaded research may contain hiring details.
- Two live examples use NVIDIA Nemotron and Adzuna. The [Bengaluru analyst brief](samples/live/clear/brief.md) proceeded directly to search. The [Austin engineering brief](samples/live/ambiguous/brief.md) resumed after one clarification. Their JSON exports contain the query logs and listing IDs. Both runs excluded listings that lacked a valid model classification.

See the [architecture write-up](WRITEUP.md) and [walkthrough script](DEMO.md).

## Verification

Install `pytest` into the environment, then run `python -m pytest -q`. The tests use synthetic or mocked data and require zero API keys.
