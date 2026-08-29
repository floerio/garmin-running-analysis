# F03 — SQL Browser page

## Status
Not implemented.

## Dependencies
- F01 (Multi-page navigation) — this page is registered via `st.navigation()` in `app.py`.
- F15 (Shared UI utilities module) — uses `ui_utils.load_sql_history()`, `ui_utils.save_sql_history()`, `ui_utils.add_to_sql_history()`, `ui_utils.sql_history_label()`.

## What this feature does

A dedicated page where the user can type and run arbitrary DuckDB SQL directly against `data.parquet`. The data table is always registered as `data`. Features:

- SQL editor (`st.text_area`)
- Run and Clear buttons
- Row × column count displayed on success
- Full result in a `st.dataframe`
- CSV download of the query result
- SQL history: persisted to `sql_history.json`, shown in sidebar with prev/next navigation and a clear button
- Schema viewer in the sidebar (same as the chat page sidebar)

## Implementation

Create `pages/sql_browser.py`:

```python
import streamlit as st
from src import core
from src import ui_utils

st.title(":material/manage_search: SQL Browser")
st.caption("Run SQL directly against `data.parquet`. The table is registered as `data`.")

# ── Session state defaults ────────────────────────────────────────────────────
st.session_state.setdefault("sql_browser_query", "SELECT * FROM data LIMIT 100")
st.session_state.setdefault("sql_history", ui_utils.load_sql_history())

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    sql_history = st.session_state.sql_history
    with st.expander(f":material/history: SQL history ({len(sql_history)})", expanded=True):
        if not sql_history:
            st.caption("No queries yet.")
        else:
            if st.button(":material/delete_sweep: Clear history", width="stretch", key="clear_sql_history"):
                ui_utils.save_sql_history([])
                st.session_state.sql_history = []
                st.rerun()
            with st.container(height=300):
                for i, q in enumerate(sql_history):
                    if st.button(ui_utils.sql_history_label(q), key=f"sqlh_{i}", width="stretch"):
                        st.session_state["_sql_browser_pending"] = q
                        st.rerun()

    st.markdown("---")
    st.markdown("### :material/table: Schema")
    schema_df = st.session_state.get("schema_df")
    if schema_df is not None:
        st.dataframe(
            schema_df,
            hide_index=True,
            column_config={
                "Column": st.column_config.TextColumn("Column", width="medium"),
                "Type":   st.column_config.TextColumn("Type",   width="small"),
            },
        )

# Inject sidebar selection into the widget before it renders
if st.session_state.get("_sql_browser_pending"):
    st.session_state["sql_browser_query"] = st.session_state.pop("_sql_browser_pending")

# ── SQL editor ────────────────────────────────────────────────────────────────
sql = st.text_area(
    "SQL query",
    height=150,
    placeholder="SELECT * FROM data LIMIT 100",
    label_visibility="collapsed",
    key="sql_browser_query",
)

col1, col2 = st.columns([1, 6])
with col1:
    run = st.button(":material/play_arrow: Run", type="primary", width="stretch")
with col2:
    if st.button(":material/close: Clear", width="stretch"):
        st.session_state["sql_browser_query"] = ""
        st.rerun()

# ── Execute & display ─────────────────────────────────────────────────────────
if run and sql.strip():
    try:
        with st.spinner("Running query..."):
            df = core.run_query(sql.strip())

        ui_utils.add_to_sql_history(sql.strip())

        row_count = len(df)
        col_count = len(df.columns)
        st.success(f"{row_count:,} row{'s' if row_count != 1 else ''} × {col_count} column{'s' if col_count != 1 else ''}")

        st.dataframe(df, hide_index=True)

        csv_bytes = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label=":material/download: Download as CSV",
            data=csv_bytes,
            file_name="query_result.csv",
            mime="text/csv",
        )

    except Exception as e:
        st.error(f"**Query error:** {e}")
```

## SQL history helpers (part of F15 — `src/ui_utils.py`)

The SQL browser depends on these functions in `src/ui_utils.py`:

```python
SQL_HISTORY_FILE = "sql_history.json"
SQL_HISTORY_MAX = 50
_SQL_LABEL_MAX_CHARS = 80

def load_sql_history() -> list[str]:
    if not os.path.exists(SQL_HISTORY_FILE):
        return []
    try:
        with open(SQL_HISTORY_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return []

def save_sql_history(queries: list[str]) -> None:
    try:
        with open(SQL_HISTORY_FILE, "w") as f:
            json.dump(queries, f, indent=2)
    except Exception:
        pass

def add_to_sql_history(sql: str) -> None:
    """Deduplicates, most recent first, max 50."""
    queries = load_sql_history()
    queries = [q for q in queries if q != sql]
    queries.insert(0, sql)
    queries = queries[:SQL_HISTORY_MAX]
    save_sql_history(queries)
    st.session_state.sql_history = queries

def sql_history_label(sql: str) -> str:
    """Single-line display label, truncated to 80 chars."""
    single = " ".join(sql.split())
    if len(single) <= _SQL_LABEL_MAX_CHARS:
        return single
    return single[:_SQL_LABEL_MAX_CHARS].rstrip() + " …"
```

## Notes
- `core.run_query(sql)` already exists in `src/core.py` and works without changes.
- `schema_df` is set into `st.session_state` by `app.py` at startup (see F01).
- The `_sql_browser_pending` pattern is used to inject a history-selected query into the `st.text_area` widget before it renders, without overriding the user's live edits on subsequent reruns.
