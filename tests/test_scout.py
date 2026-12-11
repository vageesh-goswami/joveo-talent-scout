from datetime import timedelta
import json
from threading import Barrier

import httpx
import pytest
from fastapi.testclient import TestClient
from app import app

from scout.demo import AMBIGUOUS_REQUEST, CLEAR_REQUEST, DEMO_ANSWER, DEMO_DATE, DemoJobs, DemoModel
from scout.graph import build_graph
from scout.jobs import Adzuna, posting_from_ad
from scout.models import Batch, Classification, Intake, Posting, SearchPage
from scout.report import salary_midpoint
from scout.runtime import Run, create_graph


def test_redirect_link_omits_account_identifiers():
    ad = {"redirect_url": "https://www.adzuna.in/land/ad/123?ref=a%2Bb&utm_source=account&app_key=secret"}
    assert posting_from_ad(ad, "in").url == "https://www.adzuna.in/land/ad/123?ref=a%2Bb"


def test_clear_and_ambiguous_threads():
    graph = create_graph(demo=True)
    paused = Run(graph, AMBIGUOUS_REQUEST)
    thread_id = paused.config["configurable"]["thread_id"]
    assert len(paused.questions) == 2
    assert not paused.result.get("searches")
    clear = Run(graph, CLEAR_REQUEST)
    assert clear.config != paused.config
    assert not clear.questions
    assert clear.proposed_plan and not clear.result.get("searches")
    clear.approve()
    assert clear.brief.run_notes.relevant_postings == 32
    paused.resume(DEMO_ANSWER)
    assert not paused.questions
    assert paused.proposed_plan and not paused.result.get("searches")
    paused.approve()
    assert paused.config["configurable"]["thread_id"] == thread_id
    assert paused.brief.run_notes.clarification[0].answer == DEMO_ANSWER
    assert paused.brief.run_notes.broadenings == 2
    assert paused.brief.run_notes.relevant_postings == 8
    assert paused.brief.run_notes.status == "limited"
    assert {item.days for item in paused.brief.run_notes.searches} == {30, 60, 90}
    assert all(item.location == "Austin, Texas" for item in paused.brief.run_notes.searches)


def test_two_vague_answers_finish_without_search():
    run = Run(create_graph(demo=True), AMBIGUOUS_REQUEST)
    run.resume("Anything")
    assert run.questions
    run.resume("Not sure")
    assert not run.questions
    assert run.brief.run_notes.status == "needs_clarification"
    assert len(run.brief.run_notes.clarification) == 2
    assert run.brief.run_notes.searches == []


def test_more_than_200_postings_are_batched_and_auditable():
    batch_sizes = []

    class TrackingModel(DemoModel):
        def with_structured_output(self, schema, **kwargs):
            return TrackingModel(schema)

        def invoke(self, messages):
            if self.schema is Batch:
                postings = json.loads(messages[-1][1])["postings"]
                batch_sizes.append(len(postings))
                return Batch(postings=[
                    Classification(id=item["id"], relevant=True, skills=["Postgres", "PostgreSQL", "Imagined skill"])
                    for item in postings
                ])
            return super().invoke(messages)

    class ManyJobs(DemoJobs):
        def search(self, country, title, location, days, page):
            if title != "Data Analyst":
                return SearchPage(provider_count=0)
            return SearchPage(postings=[
                Posting(id=f"{days}-{page}-{i}", title=title, location=location, currency="INR",
                        description=f"Unique opening {page}-{i} uses Postgres and PostgreSQL.",
                        created=(DEMO_DATE - timedelta(days=1)).isoformat())
                for i in range(50)
            ], provider_count=100)

    run = Run(build_graph(TrackingModel(), ManyJobs(), mode="demo", today=DEMO_DATE), CLEAR_REQUEST)
    run.approve()
    assert run.brief.run_notes.relevant_postings == 100
    assert max(batch_sizes) == 25

    # Three larger search passes with few relevant ads force more than 200 unique records
    # through the analysis stage without changing the graph's production budgets.
    class ThinModel(TrackingModel):
        def with_structured_output(self, schema, **kwargs):
            return ThinModel(schema)

        def invoke(self, messages):
            result = super().invoke(messages)
            if self.schema is Batch:
                for item in result.postings:
                    item.relevant = item.id.endswith("-0")
            return result

    batch_sizes.clear()
    run = Run(build_graph(ThinModel(), ManyJobs(), mode="demo", today=DEMO_DATE), CLEAR_REQUEST)
    run.approve()
    assert sum(batch_sizes) == 300
    assert max(batch_sizes) == 25
    assert run.brief.run_notes.broadenings == 2
    assert run.brief.top_skills[0].name == "PostgreSQL"
    assert run.brief.top_skills[0].count == 6
    assert run.brief.recommendations.salary_band is None
    evidence_ids = {item.id for item in run.brief.evidence}
    assert all(set(insight.evidence_ids) <= evidence_ids for insight in run.brief.insights)


def test_http_failures_and_partial_payload(monkeypatch):
    provider = Adzuna("test-id", "test-key")
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: httpx.Response(429))
    run = Run(build_graph(DemoModel(), provider, today=DEMO_DATE), CLEAR_REQUEST)
    run.approve()
    brief = run.brief
    assert len(brief.run_notes.searches) == 1
    assert brief.run_notes.status == "limited"
    assert "rate limit" in brief.run_notes.searches[0].warning

    def timeout(*args, **kwargs):
        raise httpx.ReadTimeout("test-key")

    monkeypatch.setattr(httpx, "get", timeout)
    run = Run(build_graph(DemoModel(), provider, today=DEMO_DATE), CLEAR_REQUEST)
    run.approve()
    brief = run.brief
    assert "test-key" not in brief.model_dump_json()
    assert brief.run_notes.broadenings == 2
    assert "timed out" in brief.run_notes.searches[0].warning

    response = httpx.Response(200, json={"count": 2, "results": [
        None, {"id": "123", "title": "Data Analyst", "location": {"display_name": "Bengaluru"}}
    ]})
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: response)
    page = provider.search("in", "Data Analyst", "Bengaluru", 30, 1)
    assert len(page.postings) == 1
    assert "malformed" in page.warning


@pytest.mark.parametrize(("description", "low", "high", "predicted", "currency", "expected"), [
    ("Pay is $25 to $35 per hour", 25, 35, "0", "USD", 62_400),
    ("Pay is $25 to $35 per hour", 52_000, 72_800, "0", "USD", None),
    ("Pay range $70,000 to $90,000 per year", 70_000, 90_000, "0", "USD", 80_000),
    ("Pay range $70,000 to $90,000 per year", 70_000, 90_000, "1", "USD", None),
    ("Pay range $70,000 to $90,000 per year", 70_000, 90_000, "0", "GBP", None),
    ("", None, None, "0", "USD", None),
])
def test_salary(description, low, high, predicted, currency, expected):
    ad = {"id": "1", "title": "Role", "description": description, "salary_min": low,
          "salary_max": high, "salary_is_predicted": predicted, "salary_currency": currency}
    assert salary_midpoint(posting_from_ad(ad, "us"), "USD") == expected


def test_website_restores_both_pauses_and_exports_the_brief():
    client = TestClient(app)
    assert client.get("/").status_code == 200
    assert client.get("/assets/site.js").status_code == 200
    first = client.post("/api/runs", json={"request": AMBIGUOUS_REQUEST, "mode": "demo"}).json()
    assert first["stage"] == "clarify"
    assert client.post("/api/answers", json={"token": "invalid", "answer": DEMO_ANSWER}).status_code == 409
    second = client.post("/api/answers", json={"token": first["token"], "answer": DEMO_ANSWER}).json()
    assert second["stage"] == "plan"
    plan = {**second["plan"], "location": "Austin", "minimum": 3}
    result = client.post("/api/approvals", json={"token": second["token"], "plan": plan}).json()
    assert result["stage"] == "brief"
    assert result["brief"]["run_notes"]["plan"]["location"] == "Austin"
    assert result["brief"]["run_notes"]["relevant_postings"] == 4
    assert "Mechanical Engineer" in result["markdown"]
    assert client.get("/api/samples/clear").json()["brief"]["run_notes"]["mode"] == "live"


def test_approval_validation_retry_and_concurrent_batches():
    barrier = Barrier(2, timeout=10)
    intake_calls = []

    class FlakyModel(DemoModel):
        def with_structured_output(self, schema, **kwargs):
            return FlakyModel(schema)

        def invoke(self, messages):
            if self.schema is Intake:
                intake_calls.append(1)
                if len(intake_calls) == 1:
                    return "malformed"
            if self.schema is Batch:
                barrier.wait()
            return super().invoke(messages)

    run = Run(build_graph(FlakyModel(), DemoJobs(), mode="demo", today=DEMO_DATE), CLEAR_REQUEST)
    assert len(intake_calls) == 2
    with pytest.raises(ValueError):
        run.approve({"titles": []})
    assert run.proposed_plan and not run.result.get("searches")
    run.approve({"titles": ["Data Analyst"], "target": 50})
    assert not barrier.broken
    assert run.brief.run_notes.relevant_postings == 32
    assert all(item.title == "Data Analyst" for item in run.brief.run_notes.searches)
