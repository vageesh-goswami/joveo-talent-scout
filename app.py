"""HTTP interface to the scout graph. Start with python -m uvicorn app:app."""

import os
import secrets
from pathlib import Path
from typing import Literal
from uuid import UUID

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadData, URLSafeTimedSerializer
from pydantic import BaseModel, Field

from scout.models import Intake, MarketBrief, Plan, QuestionAnswer
from scout.report import markdown
from scout.runtime import Run, create_graph


ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
Mode = Literal["demo", "live"]
signer = URLSafeTimedSerializer(os.getenv("SCOUT_SESSION_SECRET") or secrets.token_hex(32), salt="scout-run-v1")
app = FastAPI(title="Talent Market Scout", docs_url=None, redoc_url=None)
app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")


class RequestForm(BaseModel):
    request: str = Field(min_length=1, max_length=2000)
    mode: Mode = "demo"


class PausedRun(BaseModel):
    thread: UUID
    mode: Mode
    request: str
    as_of: str
    intake: Intake
    clarification: list[QuestionAnswer]
    plan: Plan | None
    warnings: list[str]


class AnswerForm(BaseModel):
    token: str = Field(max_length=50000)
    answer: str = Field(min_length=1, max_length=2000)


class ApprovalForm(BaseModel):
    token: str = Field(max_length=50000)
    plan: Plan


def graph_for(mode: Mode):
    try:
        return create_graph(mode == "demo")
    except ValueError:
        raise HTTPException(503, "Live research is unavailable until the server credentials are configured.") from None


def present(run: Run, mode: Mode) -> dict:
    plan = run.proposed_plan
    if not run.questions and not plan:
        return {"stage": "brief", "brief": run.brief.model_dump(), "markdown": markdown(run.brief)}
    state = run.result
    snapshot = PausedRun(
        thread=run.config["configurable"]["thread_id"], mode=mode,
        request=state["request"], as_of=state["as_of"], intake=state["intake"],
        clarification=state.get("clarification", []), plan=plan, warnings=state.get("warnings", []),
    )
    return {"stage": "plan" if plan else "clarify", "token": signer.dumps(snapshot.model_dump(mode="json")),
            "questions": run.questions, "plan": plan.model_dump() if plan else None}


def restore(token: str, expected: str):
    try:
        snapshot = PausedRun.model_validate(signer.loads(token, max_age=24 * 3600))
    except (BadData, ValueError):
        raise HTTPException(409, "This review session has expired. Start a new brief.") from None
    if bool(snapshot.plan) != (expected == "plan"):
        raise HTTPException(409, "This action belongs to a different review step.")
    state = {"request": snapshot.request, "as_of": snapshot.as_of, "intake": snapshot.intake,
             "clarification": snapshot.clarification, "warnings": snapshot.warnings}
    if snapshot.plan:
        state.update(plan=snapshot.plan, broadenings=0)
    run = Run(graph_for(snapshot.mode), snapshot.request, restored=state, thread_id=str(snapshot.thread))
    return run, snapshot.mode


@app.get("/")
def home():
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/api/status")
def status():
    return {"live": all(os.getenv(k) for k in ("OPENAI_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"))}


@app.get("/api/samples/{name}")
def sample(name: Literal["clear", "ambiguous"]):
    brief = MarketBrief.model_validate_json((ROOT / "samples" / "live" / name / "brief.json").read_bytes())
    return {"stage": "brief", "brief": brief.model_dump(), "markdown": markdown(brief)}


@app.post("/api/runs")
def start(form: RequestForm):
    if not form.request.strip():
        raise HTTPException(422, "Enter a hiring request.")
    return present(Run(graph_for(form.mode), form.request), form.mode)


@app.post("/api/answers")
def answer(form: AnswerForm):
    if not form.answer.strip():
        raise HTTPException(422, "Enter an answer to continue.")
    run, mode = restore(form.token, "clarify")
    run.resume(form.answer)
    return present(run, mode)


@app.post("/api/approvals")
def approve(form: ApprovalForm):
    run, mode = restore(form.token, "plan")
    if form.plan.country != run.proposed_plan.country:
        raise HTTPException(422, "Start a new request to change the country.")
    run.approve(form.plan.model_dump())
    return present(run, mode)
