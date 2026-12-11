import streamlit as st
from pydantic import ValidationError

from scout.demo import AMBIGUOUS_REQUEST, CLEAR_REQUEST, DEMO_ANSWER
from scout.report import markdown
from scout.runtime import Run, create_graph


st.set_page_config(page_title="Talent Market Scout", page_icon=":material/travel_explore:", layout="centered")
st.title("Talent Market Scout")
st.caption("Research job demand, salary and skills for a role and location.")

def start_run(demo: bool):
    request = st.session_state.hiring_request.strip()
    if not request:
        st.session_state.error = "Enter a role and location."
        return
    try:
        with st.spinner("Preparing your request...", show_time=True):
            st.session_state.run = Run(create_graph(demo), request)
            st.session_state.demo = demo
    except ValueError as error:
        st.session_state.error = str(error)


def clarify_run():
    answer = st.session_state.clarification_answer.strip()
    if not answer:
        st.session_state.error = "Enter an answer to continue."
        return
    with st.spinner("Preparing your search plan...", show_time=True):
        st.session_state.run.resume(answer)


def approve_run():
    fields = st.session_state
    edits = {
        "titles": [line.strip() for line in fields.plan_titles.splitlines() if line.strip()],
        "location": fields.plan_location, "days": fields.plan_days,
        "target": fields.plan_target, "minimum": fields.plan_minimum,
    }
    try:
        with st.spinner("Fetching and analyzing job postings...", show_time=True):
            fields.run.approve(edits)
    except ValidationError as error:
        fields.error = " ".join(item["msg"] for item in error.errors(include_input=False))


if error := st.session_state.pop("error", None):
    st.error(error)
if "run" not in st.session_state:
    demo = st.radio("Data source", ["Offline demo", "Live Adzuna"], horizontal=True) == "Offline demo"
    with st.form("start"):
        if demo:
            st.selectbox("Hiring request", [CLEAR_REQUEST, AMBIGUOUS_REQUEST], key="hiring_request")
        else:
            st.text_area("Hiring request", placeholder="Senior Data Analyst, Bengaluru, hybrid", max_chars=2000, key="hiring_request")
        st.form_submit_button("Prepare search plan", type="primary", on_click=start_run, args=(demo,))
    st.stop()

run = st.session_state.run
st.button("Start a new search", on_click=lambda: st.session_state.pop("run", None))
if run.questions:
    st.subheader("A few details before searching")
    for number, question in enumerate(run.questions, 1):
        st.write(f"{number}. {question}")
    if st.session_state.demo:
        st.caption(f"Example answer: {DEMO_ANSWER}")
    with st.form("clarify"):
        st.text_area("Your answer", max_chars=2000, key="clarification_answer")
        st.form_submit_button("Resume search", type="primary", on_click=clarify_run)
elif plan := run.proposed_plan:
    st.subheader("Review search plan")
    st.caption(f"Review the search for {run.result['intake'].role} in {plan.country.upper()}. Fetching starts after approval.")
    with st.form("plan_review"):
        st.text_area("Search titles, one per line", value="\n".join(plan.titles), max_chars=1004, key="plan_titles")
        st.text_input("City or region", value=plan.location, max_chars=150, key="plan_location")
        window, target, minimum = st.columns(3)
        window.number_input("Initial window (days)", 1, 30, plan.days, key="plan_days")
        target.number_input("Target ads per pass", 1, 300, plan.target, key="plan_target")
        minimum.number_input("Minimum relevant ads", 1, 300, plan.minimum, key="plan_minimum")
        st.caption("A thin sample can trigger two wider searches, at 60 and 90 days.")
        st.form_submit_button("Approve and fetch postings", type="primary", on_click=approve_run)
else:
    brief = run.brief
    readable = markdown(brief)
    st.markdown(readable)
    left, right = st.columns(2)
    left.download_button("Download Markdown", readable, "brief.md", "text/markdown")
    right.download_button("Download JSON", brief.model_dump_json(indent=2), "brief.json", "application/json")
