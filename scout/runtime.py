import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.types import Command

from .demo import DEMO_DATE, DemoJobs, DemoModel
from .graph import build_graph
from .jobs import Adzuna
from .models import MarketBrief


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
    def __init__(self, graph, request: str):
        self.graph = graph
        self.config = {"configurable": {"thread_id": str(uuid4())}}
        self.result = graph.invoke({"request": request.strip()[:2000]}, self.config)

    @property
    def questions(self) -> list[str]:
        pending = self.result.get("__interrupt__", ())
        return pending[0].value["questions"] if pending else []

    @property
    def brief(self) -> MarketBrief:
        return self.result["brief"]

    def resume(self, answer: str) -> None:
        if not self.questions:
            raise ValueError("This run has no pending clarification.")
        self.result = self.graph.invoke(Command(resume=answer), self.config)
