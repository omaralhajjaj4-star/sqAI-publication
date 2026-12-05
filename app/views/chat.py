import streamlit as st

from app.pipeline import (
    ensure_session,
    new_conversation,
    regenerate_dashboard,
    run_turn,
)
from app.ui_helpers import (
    coerce_for_display,
    render_details,
    render_download_buttons,
    render_figures,
)

ensure_session()


def render_sidebar() -> None:
    with st.sidebar:
        if st.button("＋  New conversation", use_container_width=True):
            new_conversation()
            st.rerun()

        answered = [t for t in st.session_state.turns if t.get("df") is not None]
        if answered:
            last = answered[-1]
            st.divider()
            st.caption("Last result")
            st.markdown(
                f"**{len(last['df']):,}** rows × "
                f"**{len(last['df'].columns)}** columns"
            )
            if last.get("tables"):
                st.markdown("From " + ", ".join(f"`{t}`" for t in last["tables"]))

        st.divider()
        st.caption(
            "The **Details** panel under each answer holds the generated SQL, "
            "the tables it used, and the statistics behind the summary."
        )


def render_turn(index: int, turn: dict) -> None:
    """Draw one message, plus its table, downloads and charts."""
    if turn["role"] == "user":
        with st.chat_message("user"):
            st.markdown(turn["text"])
        return

    # Refresh widget keys after regenerating charts.
    key = f"turn{index}_v{turn.get('version', 0)}"
    df = turn.get("df")
    has_rows = df is not None and not df.empty

    with st.chat_message("assistant"):
        if turn.get("route") == "needs_clarification":
            st.info(turn["text"])
        else:
            st.markdown(turn["text"])

        if has_rows:
            display = coerce_for_display(df)
            st.dataframe(display, use_container_width=True, hide_index=True)
            st.caption(f"{len(df):,} rows × {len(df.columns)} columns")
            render_download_buttons(display, key_prefix=key)
        elif df is not None:
            st.caption("The query ran but returned no rows.")

        if turn.get("figures"):
            render_figures(turn["figures"], key_prefix=key)
        elif turn.get("chart_error") and has_rows:
            st.warning(
                "I couldn't build the dashboard for this result — the error is "
                "in **Details**."
            )

        if has_rows:
            label = "🔄  Regenerate dashboard" if turn.get("figures") else "📊  Build a dashboard"
            if st.button(label, key=f"{key}_regen"):
                with st.spinner("Planning and building the charts…"):
                    updated = regenerate_dashboard(turn)
                updated["version"] = turn.get("version", 0) + 1
                st.session_state.turns[index] = updated
                st.rerun()

        if turn.get("error"):
            with st.expander("Error detail"):
                st.code(turn["error"])
        else:
            render_details(turn)


def handle_submit(prompt: str) -> None:
    st.session_state.turns.append({"role": "user", "text": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.status("Working on it…", expanded=True) as status:
            def on_stage(label: str) -> None:
                status.write(label)
                status.update(label=label)

            turn = run_turn(
                prompt,
                want_dashboard=st.session_state.get("want_dashboard", False),
                on_stage=on_stage,
            )
            status.update(label="Done", state="complete", expanded=False)

    st.session_state.turns.append(turn)
    st.rerun()


render_sidebar()

st.title("💬  Chat")

if not st.session_state.turns:
    st.markdown(
        "Ask a question about your data below. Try something like "
        "*\"how many distinct customers hold a credit card in each city?\"*"
    )

for i, turn in enumerate(st.session_state.turns):
    render_turn(i, turn)

st.toggle(
    "📊  Generate dashboard",
    key="want_dashboard",
    help="Build three interactive charts from the results of your next question.",
)

prompt = st.chat_input("Ask a question about your data…")
if prompt:
    handle_submit(prompt)
