"""Agentic Financial Risk Assistant: Streamlit application entry point."""

import sys
import threading
from pathlib import Path

# Ensure the project root is on sys.path regardless of how streamlit is invoked.
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd

from app.components.sidebar import render_sidebar
from app.components.risk_summary import render_risk_summary
from app.components.charts import (
    price_chart,
    returns_chart,
    rolling_volatility_chart,
    drawdown_chart,
    var_chart,
)
from src.data.loaders import load_csv
from src.data.validators import validate
from src.data.sample_data import load_sample, get_label
from src.agent.langchain_agent import api_key_available, run_agent, warm_up
from src.agent.prompts import FALLBACK_MESSAGE

st.set_page_config(
    page_title="Financial Risk Assistant",
    page_icon="📊",
    layout="wide",
)

# Bump the base font size site-wide so body text, captions, and widget labels
# all scale together instead of just the headings.
st.markdown(
    """
    <style>
    html, body, [class*="st-"], .stMarkdown, .stCaption, .stTextInput label,
    .stExpander, p, li, span {
        font-size: 1.15rem !important;
        line-height: 1.6 !important;
    }
    /* Let the select box grow with the larger text instead of clipping it. */
    .stSelectbox [data-baseweb="select"] > div {
        height: auto !important;
    }
    .stSelectbox [data-baseweb="select"] > div * {
        overflow: visible;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner=False)
def start_agent_warm_up() -> threading.Thread:
    """Load the agent in the background, once per server process."""
    thread = threading.Thread(target=warm_up, name="agent-warm-up", daemon=True)
    thread.start()
    return thread


# ── Header ────────────────────────────────────────────────────────────────────
st.title("📊 Agentic Financial Risk Assistant")
st.markdown(
    "Built by **Reza Azad Gholami** &middot; "
    "[GitHub repository](https://github.com/eigenreza/agentic-financial-risk-assistant)"
)
st.markdown(
    "> Uncertainty-aware financial risk analysis using controlled Python tools. "
    "Not investment advice."
)

with st.expander("What is this and how do I use it?", expanded=True):
    st.markdown(
        """
This is a small risk analysis assistant: a language model picks the right analysis, and
tested Python tools do the maths. It comes with five synthetic datasets, dated 2018 to 2024:
an energy stock, a crude oil price, an FX rate, an equity index, and a volatility index.

The prices are simulated and do not describe any real company or market. They come from a
GARCH(1,1) model with Student-t shocks and fixed random seeds. That gives them calm and
turbulent periods (volatility clustering) and more extreme days than a normal distribution
would produce, so you can see historical and parametric Value at Risk disagree. To analyse
real prices, upload a CSV with a date column and a price column.

Pick a dataset from the sidebar and the dashboard fills in straight away with the price
chart, daily returns, rolling volatility, drawdown, and Value at Risk. From there you can
ask the agent questions in plain English. The model is not allowed to calculate: numbers come
from tested Python functions (the same ones backing the charts), and explanations of
methodology draw on the project's own documentation rather than only on the model's memory.

A few things worth trying:

- *What is the annualised volatility of this asset?*
- *What was the maximum drawdown and when did it happen?*
- *What is the 95% Value at Risk?*
- *Can you walk me through the math behind annualised volatility, with the formula?*
- *Should I buy this stock?* (the assistant will politely refuse: investment advice is out
  of scope and gets blocked before the model is even called)

The fourth question is a good one to try if you're curious about the mechanics. Ask the
agent to show its work and it will lay out the actual formula, something like

$$\\sigma_{\\text{annual}} = \\sigma_{\\text{daily}} \\times \\sqrt{252}$$

where $\\sigma_{\\text{daily}}$ is the standard deviation of daily log returns and 252 is
the standard count of trading days in a year. Every answer also comes labelled with which
tool was called, which documents were retrieved, and which policy tier the question fell
into, so you can see exactly where the answer came from.

Go ahead and give it a try.
        """
    )

st.markdown("---")

# ── Sidebar ───────────────────────────────────────────────────────────────────
selections = render_sidebar()

# ── Load data ─────────────────────────────────────────────────────────────────
df: pd.DataFrame | None = None
dataset_label = ""
source_note = ""

if selections["source"] == "upload":
    if selections["uploaded_file"] is not None:
        try:
            df = load_csv(
                selections["uploaded_file"],
                date_col=selections["date_col"],
                price_col=selections["price_col"],
            )
            dataset_label = selections["uploaded_file"].name
            source_note = "User-uploaded CSV"
        except Exception as e:
            st.error(f"Could not load file: {e}")
    else:
        st.info("Upload a CSV file in the sidebar to begin.")
else:
    sample_name = selections["sample_name"]
    if sample_name:
        try:
            df = load_sample(sample_name)
            dataset_label = get_label(sample_name)
            source_note = (
                "Synthetic sample data (GARCH(1,1) with Student-t shocks, "
                "fixed seed): see data/README.md"
            )
        except Exception as e:
            st.error(f"Could not load sample: {e}")

# ── Validate ──────────────────────────────────────────────────────────────────
if df is not None:
    errors = validate(df, date_col=selections["date_col"], price_col=selections["price_col"])
    if errors:
        st.error("Data validation failed:\n" + "\n".join(f"- {e}" for e in errors))
        df = None

# ── Main content ──────────────────────────────────────────────────────────────
if df is not None:
    date_col = selections["date_col"]
    price_col = selections["price_col"]
    confidence = selections["confidence"]
    window = selections["rolling_window"]
    analyses = selections["analyses"]

    # Date-indexed prices let the tools report when things happened.
    prices = df.set_index(date_col)[price_col]

    # Risk summary
    render_risk_summary(
        df,
        dataset_label=dataset_label,
        source_note=source_note,
        date_col=date_col,
        price_col=price_col,
        confidence=confidence,
    )

    st.markdown("---")

    # Charts
    chart_map = {
        "Price series": lambda: price_chart(df, date_col, price_col, title=dataset_label),
        "Daily returns": lambda: returns_chart(df, date_col, price_col),
        "Rolling volatility": lambda: rolling_volatility_chart(df, date_col, price_col, window),
        "Drawdown": lambda: drawdown_chart(df, date_col, price_col),
        "VaR chart": lambda: var_chart(df, date_col, price_col, confidence),
    }
    selected_charts = [name for name in chart_map if name in analyses]
    for i in range(0, len(selected_charts), 2):
        cols = st.columns(2)
        for j, col in enumerate(cols):
            if i + j < len(selected_charts):
                name = selected_charts[i + j]
                with col:
                    st.plotly_chart(chart_map[name](), use_container_width=True)

    st.markdown("---")

    # Raw data preview
    with st.expander("Raw data preview"):
        st.dataframe(df.head(50), use_container_width=True)
        st.caption(f"{len(df):,} rows total: showing first 50")

    st.markdown("---")

    # ── Agent panel ───────────────────────────────────────────────────────────
    st.subheader("Ask the Risk Agent")

    if not api_key_available():
        st.warning(FALLBACK_MESSAGE)
    else:
        st.caption(
            "You are asking an AI system: a language model writes the answers and uses "
            "controlled Python tools for every number. It will not provide investment "
            "advice or make price predictions."
        )

        question = st.text_input(
            "Ask a question about this dataset",
            placeholder="e.g. What is the annualised volatility? What was the maximum drawdown?",
        )

        if st.button("Run agent", disabled=not question):
            with st.spinner("Agent running..."):
                response = run_agent(
                    question=question,
                    prices=prices,
                    dataset_label=dataset_label,
                    confidence=confidence,
                    rolling_window=window,
                )

            st.markdown("#### Answer")
            st.markdown(response["answer"])

            col1, col2, col3 = st.columns(3)
            with col1:
                st.markdown("**Basis of answer**")
                st.info(response["basis"])
            with col2:
                st.markdown("**Tools called**")
                st.info(", ".join(response["tool_calls"]) if response["tool_calls"] else "None")
            with col3:
                st.markdown("**Documents retrieved**")
                st.info(", ".join(response.get("rag_sources", [])) or "None")

            col4, col5, col6 = st.columns(3)
            with col4:
                st.markdown("**Risk category**")
                st.info(response.get("risk_category", "n/a"))
            with col5:
                st.markdown("**Policy tier**")
                st.info(response.get("policy_tier", "n/a"))
            with col6:
                st.markdown("**Human review required**")
                flag = response.get("human_review_required", False)
                if flag:
                    st.warning("Yes")
                else:
                    st.info("No")

            if response.get("rag_chunks"):
                with st.expander("Retrieved document excerpts"):
                    source_labels = {
                        "data_readme":      "Data Source Documentation",
                        "risk_methodology": "Risk Methodology",
                        "responsible_ai":   "Responsible AI Policy",
                        "mcp_architecture": "MCP Architecture",
                        "eu_ai_act_mapping":"EU AI Act Mapping",
                    }
                    for chunk in response["rag_chunks"]:
                        label = source_labels.get(chunk["source"], chunk["source"])
                        st.caption(f"**{label}** (score: {chunk['score']:.2f})")
                        excerpt = chunk["text"][:400]
                        st.text(excerpt + ("..." if len(chunk["text"]) > 400 else ""))

            if response.get("error"):
                st.error(f"Agent error: {response['error']}")

# ── Footer ────────────────────────────────────────────────────────────────────
st.markdown("---")
st.caption(
    "**Disclaimer:** This tool is for technical risk-analysis demonstration only. "
    "It does not provide investment advice. Results describe the selected price "
    "series and rely on statistical models with inherent limitations."
)

# The page is complete at this point, so loading the agent does not delay it.
if api_key_available():
    start_agent_warm_up()
