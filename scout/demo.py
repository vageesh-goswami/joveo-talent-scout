"""Deterministic, synthetic data and model responses for offline walkthroughs."""

import json
from datetime import date, timedelta

from langchain_core.messages import AIMessage

from .models import Batch, Classification, Intake, Posting, SearchPage, Titles


DEMO_DATE = date(2026, 12, 12)
CLEAR_REQUEST = "Data Analyst, Bangalore"
AMBIGUOUS_REQUEST = "Engineer, Texas"
DEMO_ANSWER = "Mechanical Engineer, Austin, Texas, USA."
DEMO_SKILLS = {
    "Data Analyst": ["SQL", "Excel", "Python", "Power BI", "Postgres", "PostgreSQL", "Tableau"],
    "Mechanical Engineer": ["AutoCAD", "SolidWorks", "GD&T", "FEA"],
}


class DemoModel:
    def __init__(self, schema=None):
        self.schema = schema

    def with_structured_output(self, schema, **kwargs):
        return DemoModel(schema)

    def bind_tools(self, tools, **kwargs):
        return DemoModel()

    def invoke(self, messages):
        payload = json.loads(messages[-1][1])
        if self.schema is Intake:
            if payload["request"].strip().casefold() == CLEAR_REQUEST.casefold():
                return Intake(role="Data Analyst", location="Bengaluru", country="in")
            if payload["request"].strip().casefold() == AMBIGUOUS_REQUEST.casefold():
                answers = " ".join(item["answer"].casefold() for item in payload["answers"])
                if "mechanical engineer" in answers and "austin" in answers:
                    return Intake(role="Mechanical Engineer", location="Austin, Texas", country="us")
                return Intake(role="Engineer", location="Texas", country="us", questions=[
                    "Which engineering specialty should I research?",
                    "Which Texas city or metro should I search, or should the search be statewide?",
                ])
            return Intake(questions=["Choose Data Analyst, Bangalore or Engineer, Texas in offline demo mode."])
        if self.schema is Titles:
            variants = {"Data Analyst": ["Reporting Analyst", "Analytics Analyst"],
                        "Mechanical Engineer": ["Mechanical Design Engineer", "Mechanical Systems Engineer"]}
            return Titles(variants=variants[payload["role"]])
        if self.schema is Batch:
            role = payload["intake"]["role"]
            return Batch(postings=[
                Classification(
                    id=item["id"], relevant=role.casefold() in item["title"].casefold(),
                    skills=[skill for skill in DEMO_SKILLS[role] if skill in item["description"]],
                ) for item in payload["postings"]
            ])
        title, page = payload["allowed"][0]
        return AIMessage(content="", tool_calls=[
            {"name": "search_jobs", "args": {"title": title, "page": page}, "id": f"demo-{title}-{page}"}
        ])


class DemoJobs:
    def search(self, country: str, title: str, location: str, days: int, page: int) -> SearchPage:
        role = "Data Analyst" if country == "in" else "Mechanical Engineer"
        count = 32 if country == "in" else 8
        locations = {"bengaluru", "bangalore"} if country == "in" else {"austin", "austin, texas"}
        if page > 1 or title.casefold() != role.casefold() or location.casefold() not in locations:
            return SearchPage(provider_count=0)
        skills = DEMO_SKILLS[role]
        postings = []
        for index in range(count):
            base = 650_000 + index * 18_000 if country == "in" else 70_000 + index * 3_000
            period = "hour" if country == "us" and index == 1 else "year"
            if period == "hour":
                base = 36
            selected = [skill for offset, skill in enumerate(skills) if offset == 0 or (index + offset) % 3 != 0]
            age = (index % 30 + 1) if country == "in" else [1, 8, 16, 29, 38, 55, 70, 84][index]
            if age > days:
                continue
            postings.append(Posting(
                id=f"demo-{country}-{index + 1:02}", title=role,
                employer=("Example Company A", "Example Company B", "Example Company C",
                          "Example Company D", "Example Company E")[index % 5],
                location=location, description=f"Example opening {index + 1}. Skills: {', '.join(selected)}.",
                created=(DEMO_DATE - timedelta(days=age)).isoformat(),
                salary_min=base if index % 5 != 0 else None,
                salary_max=(base * 1.15) if index % 5 != 0 else None,
                salary_predicted=index % 7 == 3, currency="INR" if country == "in" else "USD", period=period,
            ))
        return SearchPage(postings=postings, provider_count=len(postings))
