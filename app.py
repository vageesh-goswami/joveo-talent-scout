import streamlit as st

from scout.demo import AMBIGUOUS_REQUEST, CLEAR_REQUEST, DEMO_ANSWER
from scout.report import markdown
from scout.runtime import Run, create_graph


st.set_page_config(page_title="Talent Market Scout", page_icon=":material/travel_explore:", layout="centered")
st.title("Talent Market Scout")
st.caption("Research job demand, salary and skills for a role and location.")

if "run" not in st.session_state:
    demo = st.radio("Data source", ["Offline demo", "Live Adzuna"], horizontal=True) == "Offline demo"
    with st.form("start"):
        if demo:
            request = st.selectbox("Hiring request", [CLEAR_REQUEST, AMBIGUOUS_REQUEST])
        else:
            request = st.text_area("Hiring request", placeholder="Senior Data Analyst, Bengaluru, hybrid", max_chars=2000)
        start = st.form_submit_button("Research market", type="primary")
    if start and request.strip():
        try:
            with st.spinner("Researching the market...", show_time=True):
                st.session_state.run = Run(create_graph(demo), request)
                st.session_state.demo = demo
        except ValueError as error:
            st.error(str(error))
        else:
            st.rerun()
    elif start:
        st.error("Enter a role and location.")
    st.stop()

run = st.session_state.run
if st.button("Start a new search"):
    del st.session_state.run
    st.rerun()
if run.questions:
    st.subheader("A few details before searching")
    for number, question in enumerate(run.questions, 1):
        st.write(f"{number}. {question}")
    if st.session_state.demo:
        st.caption(f"Example answer: {DEMO_ANSWER}")
    with st.form("clarify", clear_on_submit=True):
        answer = st.text_area("Your answer", max_chars=2000)
        submit = st.form_submit_button("Resume search", type="primary")
    if submit and answer.strip():
        with st.spinner("Resuming the same run...", show_time=True):
            run.resume(answer)
        st.rerun()
    elif submit:
        st.error("Enter an answer to continue.")
else:
    brief = run.brief
    readable = markdown(brief)
    st.markdown(readable)
    left, right = st.columns(2)
    left.download_button("Download Markdown", readable, "brief.md", "text/markdown")
    right.download_button("Download JSON", brief.model_dump_json(indent=2), "brief.json", "application/json")
