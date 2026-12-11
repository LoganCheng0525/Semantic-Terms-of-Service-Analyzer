"""Streamlit interface: pick a company, see its changes sorted by risk.

Run with:  streamlit run app.py
"""
import pandas as pd
import streamlit as st

from analyzer import llm
from analyzer.loader import list_companies
from analyzer.pipeline import analyze

st.set_page_config(page_title="ToS Change Analyzer", layout="wide")
st.title("Terms of Service Change Analyzer")

companies = list_companies()
if not companies:
    st.error("No data found. Add data/<company>/old.txt and new.txt.")
    st.stop()

with st.sidebar:
    company = st.selectbox("Company", companies)
    removed_t = st.slider("Below this similarity = removed/added", 0.0, 1.0, 0.6, 0.05)
    unchanged_t = st.slider("Above this similarity = unchanged", 0.0, 1.0, 0.95, 0.01)
    show_unchanged = st.checkbox("Show unchanged clauses", value=False)
    model = st.text_input(
        "LLM model (provider/model)",
        value=llm.MODEL,
        help="Any LiteLLM model, e.g. gemini/gemini-3.8-flash, openai/gpt-5, ollama/llama3. "
        "Set the matching key (GEMINI_API_KEY, OPENAI_API_KEY, ...) before starting the app. "
        "If a free tier's daily limit runs out, another model has its own limit.",
    ).strip()
    llm.MODEL = model
    missing = llm.missing_keys(model)
    use_llm = st.checkbox("Use LLM risk tags", value=not missing)
    if use_llm and missing:
        st.warning(f"Set {' or '.join(missing)} and restart the app to use {model}. LLM step is off.")
        use_llm = False


@st.cache_data(show_spinner="Analyzing...")
def run(company, use_llm, removed_t, unchanged_t, show_unchanged, model):
    """Cached so moving between widgets does not re-run the pipeline; `model` is part of the cache key."""
    llm.MODEL = model
    return analyze(company, use_llm, removed_t, unchanged_t, include_unchanged=show_unchanged)


changes, llm_note = run(company, use_llm, removed_t, unchanged_t, show_unchanged, model)
if llm_note:
    st.warning(llm_note)
    if st.button("Retry untagged clauses"):
        run.clear()  # results with untagged rows are cached by Streamlit; clear so the LLM step runs again
        st.rerun()

counts = pd.Series([c.kind for c in changes]).value_counts().to_dict() if changes else {}
cols = st.columns(4)
for col, kind in zip(cols, ["changed", "added", "removed", "unchanged"]):
    col.metric(kind.capitalize(), counts.get(kind, 0))

rows = [
    {
        "Risk": c.risk or "-",
        "Type": c.kind,
        "Section": (c.new or c.old).section or "",
        "Summary": c.summary or "",
        "Old clause": c.old.text if c.old else "",
        "New clause": c.new.text if c.new else "",
        "Similarity": round(c.similarity, 2),
    }
    for c in changes
]
st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

st.subheader("Side by side")
for c in changes:
    label = f"[{c.risk or '-'}] {c.kind}: {c.summary or (c.new or c.old).text[:90]}"
    with st.expander(label):
        left, right = st.columns(2)
        left.markdown("**Old**")
        left.write(c.old.text if c.old else "_(not in old version)_")
        right.markdown("**New**")
        right.write(c.new.text if c.new else "_(removed in new version)_")
        st.caption(f"Similarity {c.similarity:.2f} · {c.old.id if c.old else '-'} → {c.new.id if c.new else '-'}")
