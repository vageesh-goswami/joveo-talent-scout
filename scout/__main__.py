import argparse
import json
from pathlib import Path

from .report import markdown
from .runtime import Run, create_graph


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a talent market brief.")
    parser.add_argument("request", help='For example, "Data Analyst, Bangalore"')
    parser.add_argument("--demo", action="store_true", help="Use the two supported synthetic demo cases")
    parser.add_argument("--out", type=Path, default=Path("output"), help="Directory for brief.md and brief.json")
    args = parser.parse_args()
    if not args.request.strip():
        parser.error("Enter a role and location.")
    try:
        run = Run(create_graph(args.demo), args.request)
    except ValueError as error:
        parser.error(str(error))
    try:
        while run.questions:
            print("\nThe agent needs more detail:")
            for question in run.questions:
                print(f"- {question}")
            run.resume(input("Your answer: "))
        while run.proposed_plan:
            print("\nProposed search plan")
            print(run.proposed_plan.model_dump_json(indent=2))
            answer = input("Type approve, or enter a JSON object with your edits: ").strip()
            if not answer:
                continue
            try:
                edits = {} if answer.casefold() == "approve" else json.loads(answer)
                if not isinstance(edits, dict):
                    raise ValueError("Enter an object containing the fields to edit.")
                run.approve(edits)
            except ValueError as error:
                print(f"Review the plan: {error}")
    except (EOFError, KeyboardInterrupt):
        parser.exit(1, "\nRun ended before research was complete.\n")
    brief = run.brief
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "brief.json").write_text(brief.model_dump_json(indent=2) + "\n", encoding="utf-8")
    readable = markdown(brief)
    (args.out / "brief.md").write_text(readable, encoding="utf-8")
    print(readable)
    print(f"Saved brief.json and brief.md to {args.out}")


if __name__ == "__main__":
    main()
