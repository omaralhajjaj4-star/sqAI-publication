import os

import streamlit as st

# Graph diagram lives in the repo-level docs folder.
_GRAPH_IMAGE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "docs", "graph.png")

STAGES = [
    ("Supervisor", "Reads your message and decides whether it's a data "
                   "question, small talk, or too vague to answer yet."),
    ("Schema selector", "Picks the handful of tables your question actually "
                        "needs, plus any bridge tables required to join them."),
    ("SQL writer", "Writes the query against those tables and explains its "
                   "reasoning."),
    ("Executor", "Checks the query plan before running anything, then runs "
                 "it. A bad query goes back to the writer to be fixed."),
    ("Analyst", "Computes real statistics over the returned rows and writes "
                "the plain-language answer you see in the chat."),
    ("Dashboard", "Plans three charts, writes the Plotly code, and runs it in "
                  "a sandbox — only when you ask for visuals."),
]

st.title("🧠 sqAI")
st.subheader("Ask your database questions in plain English.")

st.markdown(
    "Type a business question the way you'd say it out loud. sqAI works out "
    "which tables it needs, writes and validates the SQL, runs it, and comes "
    "back with the answer, the rows behind it, and — if you want them — charts."
)

st.page_link("views/chat.py", label="**Start asking questions →**", icon="💬")

st.divider()

st.header("What you can do")

export, dashboards, followups = st.columns(3)

with export:
    st.markdown("#### ⬇️  Export your data")
    st.markdown(
        "Every result comes with **CSV** and **Excel** download buttons. "
        "They give you the complete result set, not just the rows visible "
        "on screen, with the numbers and dates already formatted so the "
        "file opens cleanly in Excel."
    )

with dashboards:
    st.markdown("#### 📊  Interactive dashboards")
    st.markdown(
        "Turn on **Generate dashboard** before you ask — or just say "
        "*\"chart this\"* — and you get three Plotly charts built from your "
        "results. Hover for values, drag to zoom, click the legend to filter. "
        "**Regenerate** gives you a different take on the same data without "
        "re-running the query."
    )

with followups:
    st.markdown("#### 💬  Ask follow-ups")
    st.markdown(
        "The conversation is remembered, so you can refine a question instead "
        "of restating it. When a request is ambiguous sqAI asks you a "
        "clarifying question first rather than guessing at what you meant."
    )

st.divider()

st.header("How it works")
st.markdown(
    "Your question passes through a chain of specialised agents. The chat "
    "shows you each one as it finishes."
)

steps, diagram = st.columns([3, 2])

with steps:
    for i, (name, description) in enumerate(STAGES, start=1):
        st.markdown(f"**{i}. {name}** — {description}")

with diagram:
    if os.path.exists(_GRAPH_IMAGE):
        st.image(_GRAPH_IMAGE, caption="The agent pipeline", use_container_width=True)

st.divider()

st.header("Getting good answers")
st.markdown(
    """
- **Be specific about the scope.** Naming the time range, region, or segment
  you care about gets you a sharper query than *"show me sales"*.
- **Say "chart" or "dashboard"** when you want visuals, or use the toggle.
- **Open the Details panel** under any answer to see the exact SQL that ran,
  which tables it used, and why it was written that way.
- **Answer the clarifying question** when you get one — it goes straight back
  into the original request rather than starting over.
"""
)

st.caption(
    "Queries are read-only and are checked against the database's query plan "
    "before they run."
)
