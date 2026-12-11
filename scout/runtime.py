import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.types import Command

from .demo import DEMO_DATE, DemoJobs, DemoModel
from .graph import build_graph
from .jobs import Adzuna
from .models import MarketBrief, Plan


def create_graph(demo: bool):
    if demo:
        return build_graph(DemoModel(), DemoJobs(), mode="demo", today=DEMO_DATE)
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    required = ("OPENAI_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY")
    missing = [name for name in required if not os.getenv(name, "").strip()]
    if missing:
        raise ValueError(f"Set {', '.join(missing)} in .env or your environment.")
    model = ChatOpenAI(model=os.getenv("OPENAI_MODEL") or "gpt-4.1-mini", timeout=40, max_retries=0)
    return build_graph(model, Adzuna(os.environ["ADZUNA_APP_ID"], os.environ["ADZUNA_APP_KEY"]))


class Run:
    def __init__(self, graph, request: str, *, restored: dict | None = None, thread_id: str | None = None):
        self.graph = graph
        self.config = {"configurable": {"thread_id": thread_id or str(uuid4())}, "max_concurrency": 3, "recursion_limit": 50}
        if restored is None:
            self.result = graph.invoke({"request": request.strip()[:2000]}, self.config)
        else:
            # Restore the completed node before the interrupt, even on a fresh server instance.
            graph.update_state(self.config, restored, as_node="plan" if restored.get("plan") else "intake")
            self.result = graph.invoke(None, self.config)

    @property
    def questions(self) -> list[str]:
        pending = self.result.get("__interrupt__", ())
        return pending[0].value.get("questions", []) if pending else []

    @property
    def proposed_plan(self) -> Plan | None:
        pending = self.result.get("__interrupt__", ())
        if pending and pending[0].value.get("kind") == "plan":
            return Plan.model_validate(pending[0].value["plan"])
        return None

    def approve(self, edits: dict | None = None) -> None:
        proposed = self.proposed_plan
        if proposed is None:
            raise ValueError("There is no search plan awaiting approval.")
        approved = Plan.model_validate({**proposed.model_dump(), **(edits or {})})
        if approved.country != proposed.country:
            raise ValueError("Start a new request to change the country.")
        self.result = self.graph.invoke(Command(resume=approved.model_dump()), self.config)

    @property
    def brief(self) -> MarketBrief:
        return self.result["brief"]

    def resume(self, answer: str) -> None:
        if not self.questions:
            raise ValueError("This run has no pending clarification.")
        self.result = self.graph.invoke(Command(resume=answer), self.config)
