# Walkthrough script

Plan for about two and a half minutes. Keep the web app, `scout/graph.py` and a sample JSON brief open.

**0:00–0:25 · Show the problem and a clear request.** Open the app in Offline demo mode and research **Data Analyst, Bangalore**. Review and approve the search plan. Point out the demand count, annual pay band and top skills. Explain that the sample illustrates the run with synthetic ads. Live mode uses the configured model provider and Adzuna.

**0:25–0:55 · Show the pause.** Start a new search for **Engineer, Texas**. Point out the specialty and metro questions. Enter **Mechanical Engineer, Austin, Texas, USA.** The same run resumes at plan review. Edit a search title, approve the plan and inspect the thinner sample. Show the answer in Run notes and the two broadenings.

**0:55–1:30 · Walk through the graph.** Open `scout/graph.py`. Point to the typed state and the two conditional edges. Explain how `interrupt()`, the checkpointer and `Command(resume=...)` preserve the same run. Show that the search plan keeps the geography fixed and only widens the time window and accepted title variants.

**1:30–2:05 · Show data and repeatability.** Open the `search_jobs` tool and the parallel batch dispatcher. Show a posting ID under an insight in the JSON and find the same ID in the evidence. Explain that the model classifies ads and identifies candidate skills. Python verifies skill text, handles duplicate ads and computes salary percentiles before Pydantic validates the brief.

**2:05–2:30 · Explain limitations.** Show the lower confidence for the thin Austin sample. Explain that salaries require comparable disclosures and that the outlook estimates employer competition from ads. Close with what you would validate first using a labeled set of real postings.
