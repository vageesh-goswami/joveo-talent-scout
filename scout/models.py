from typing import Literal

from pydantic import BaseModel, Field


Currency = Literal["USD", "GBP", "EUR", "CAD", "AUD", "INR", "NZD", "SGD", "BRL", "MXN", "PLN", "ZAR", "CHF"]
COUNTRY_CURRENCY = {
    "us": "USD", "gb": "GBP", "at": "EUR", "be": "EUR", "de": "EUR",
    "es": "EUR", "fr": "EUR", "it": "EUR", "nl": "EUR", "ca": "CAD",
    "au": "AUD", "in": "INR", "nz": "NZD", "sg": "SGD", "br": "BRL",
    "mx": "MXN", "pl": "PLN", "za": "ZAR", "ch": "CHF",
}


class Intake(BaseModel):
    role: str = ""
    location: str = ""
    country: str = ""
    seniority: str = ""
    work_mode: str = ""
    currency: str = ""
    questions: list[str] = Field(default_factory=list, max_length=3)
    assumptions: list[str] = Field(default_factory=list, max_length=5)


class Titles(BaseModel):
    variants: list[str] = Field(max_length=4)


class Plan(BaseModel):
    titles: list[str]
    location: str
    country: str
    days: int = 30
    target: int = 60
    minimum: int = 25


class Posting(BaseModel):
    id: str
    title: str
    employer: str = ""
    location: str = ""
    description: str = ""
    url: str = ""
    created: str = ""
    salary_min: float | None = None
    salary_max: float | None = None
    salary_predicted: bool = True
    currency: str
    period: Literal["year", "month", "week", "hour", "unknown"] = "unknown"


class SearchPage(BaseModel):
    postings: list[Posting] = Field(default_factory=list)
    provider_count: int | None = None
    warning: str = ""
    stop_round: bool = False


class Classification(BaseModel):
    id: str
    relevant: bool
    skills: list[str] = Field(max_length=20)


class Batch(BaseModel):
    postings: list[Classification]


class QuestionAnswer(BaseModel):
    questions: list[str]
    answer: str


class SearchRecord(BaseModel):
    title: str
    location: str
    days: int
    page: int
    returned: int
    provider_count: int | None
    warning: str


class Insight(BaseModel):
    dimension: Literal["Demand", "Compensation", "Skills"]
    finding: str
    confidence: Literal["High", "Medium", "Low"]
    posting_count: int
    evidence_ids: list[str]


class Frequency(BaseModel):
    name: str
    count: int
    evidence_ids: list[str]


class Salary(BaseModel):
    currency: str
    period: Literal["year"] = "year"
    median: int
    p25: int
    p75: int


class Recommendations(BaseModel):
    job_title: str
    salary_band: Salary | None
    top_skills: list[str]


class Outlook(BaseModel):
    rating: Literal["Favourable", "Competitive", "Hard to fill"]
    reason: str


class Evidence(BaseModel):
    id: str
    title: str
    employer: str
    location: str
    posted: str
    url: str
    skills: list[str]
    discloses_pay: bool
    annual_salary_midpoint: float | None


class RunNotes(BaseModel):
    mode: Literal["live", "demo"]
    status: Literal["complete", "limited", "needs_clarification"]
    as_of: str
    clarification: list[QuestionAnswer]
    unresolved_questions: list[str]
    plan: Plan | None
    searches: list[SearchRecord]
    broadenings: int
    unique_postings_reviewed: int
    relevant_postings: int
    assumptions: list[str]


class MarketBrief(BaseModel):
    role: str
    location: str
    summary: str
    insights: list[Insight]
    recommendations: Recommendations
    outlook: Outlook
    run_notes: RunNotes
    top_employers: list[Frequency]
    top_skills: list[Frequency]
    recent_30_days: int
    date_known_count: int
    pay_disclosure_rate: float | None
    evidence: list[Evidence]
