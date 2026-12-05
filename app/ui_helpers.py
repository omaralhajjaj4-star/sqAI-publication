# Rendering and export helpers for the Streamlit app.
import datetime as dt
from decimal import Decimal
from io import BytesIO

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

_FIGURE_KEYS = ("data", "layout", "frames")
_PASSTHROUGH = (str, bool, int, float)
_SHEET_NAME = "results"


def _coerce_value(value):
    """Make one cell safe for Arrow and Excel."""
    if value is None or isinstance(value, _PASSTHROUGH):
        return value
    # Arrow cannot serialize Decimal.
    if isinstance(value, Decimal):
        return float(value)
    # Excel cannot write timezone-aware datetimes.
    if isinstance(value, dt.datetime):
        return value.replace(tzinfo=None) if value.tzinfo else value
    if isinstance(value, (dt.date, dt.time)):
        return value
    # Convert unsupported values to displayable strings.
    return str(value)


def coerce_for_display(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of df that st.dataframe and Excel both accept."""
    out = df.copy()
    for col in out.columns:
        series = out[col]
        if isinstance(series.dtype, pd.DatetimeTZDtype):
            out[col] = series.dt.tz_localize(None)
        # Only object columns hold the raw Decimal/datetime objects.
        elif series.dtype == object:
            out[col] = series.map(_coerce_value)
    # Restore numeric types after converting Decimal values.
    return out.infer_objects()


@st.cache_data(show_spinner=False, max_entries=16)
def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


@st.cache_data(show_spinner=False, max_entries=16)
def to_excel_bytes(df: pd.DataFrame) -> bytes:
    """Write df to a single-sheet .xlsx with a frozen header row."""
    buffer = BytesIO()
    with pd.ExcelWriter(
        buffer,
        engine="xlsxwriter",
        datetime_format="yyyy-mm-dd hh:mm:ss",
        date_format="yyyy-mm-dd",
    ) as writer:
        df.to_excel(writer, sheet_name=_SHEET_NAME, index=False)
        sheet = writer.sheets[_SHEET_NAME]
        sheet.freeze_panes(1, 0)
        # Limit widths so long text does not hide other columns.
        for idx, col in enumerate(df.columns):
            widest = int(df[col].astype(str).str.len().max()) if len(df) else 0
            sheet.set_column(idx, idx, min(max(widest, len(str(col))) + 2, 60))
    return buffer.getvalue()


def render_download_buttons(df: pd.DataFrame, key_prefix: str) -> None:
    """Offer the full result set as CSV or Excel."""
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    left, right, _ = st.columns([1, 1, 4])
    with left:
        st.download_button(
            "⬇  CSV",
            data=to_csv_bytes(df),
            file_name=f"sqai_results_{stamp}.csv",
            mime="text/csv",
            key=f"{key_prefix}_csv",
            use_container_width=True,
        )
    with right:
        st.download_button(
            "⬇  Excel",
            data=to_excel_bytes(df),
            file_name=f"sqai_results_{stamp}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key=f"{key_prefix}_excel",
            use_container_width=True,
        )


def render_figures(figures: list[dict] | None, key_prefix: str) -> None:
    """Rebuild the sandbox's figure dicts into interactive charts.

    The dashboard agent already ran the generated code in its
    subprocess, so nothing is executed here — we only rehydrate.
    """
    for i, spec in enumerate(figures or []):
        figure = go.Figure(**{k: v for k, v in spec.items() if k in _FIGURE_KEYS})
        st.plotly_chart(figure, use_container_width=True, key=f"{key_prefix}_fig{i}")


def render_details(turn: dict) -> None:
    """Show the SQL and pipeline internals behind one answer."""
    eda = turn.get("eda") or {}
    # Skip details when no pipeline output exists.
    if not eda and not any(
        turn.get(k)
        for k in ("sql", "reasoning", "tables", "sql_error", "chart_error")
    ):
        return

    with st.expander("Details"):
        if turn.get("sql"):
            st.caption("Generated SQL")
            st.code(turn["sql"], language="sql")
        if turn.get("reasoning"):
            st.caption("Why this query")
            st.write(turn["reasoning"])
        if turn.get("tables"):
            st.caption("Tables used")
            st.write(", ".join(turn["tables"]))
        if turn.get("retry_count"):
            st.caption(f"SQL retries: {turn['retry_count']}")
        if turn.get("sql_error"):
            st.caption("Last SQL error")
            st.code(turn["sql_error"])
        if turn.get("unanswerable"):
            st.caption("The schema could not answer this question.")

        if eda.get("column_descriptions"):
            st.caption("Columns")
            for name, description in eda["column_descriptions"].items():
                st.markdown(f"- **{name}** — {description}")
        if eda.get("notable_patterns"):
            st.caption("Notable patterns")
            for pattern in eda["notable_patterns"]:
                st.markdown(f"- {pattern}")
        if eda.get("suggested_visualizations"):
            st.caption("Suggested visualizations")
            for suggestion in eda["suggested_visualizations"]:
                st.markdown(f"- {suggestion}")

        if turn.get("chart_error"):
            st.caption("Chart error")
            st.code(turn["chart_error"])
            if turn.get("chart_code"):
                st.caption("Chart code that failed")
                st.code(turn["chart_code"], language="python")
